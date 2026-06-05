"""Distill an extracted book (content.md) into an AI-ready knowledge document.

Below ``chunk_threshold`` chars it runs in a single pass (full cross-chapter
context). Above it, a map-reduce safeguard splits the book on heading boundaries,
summarizes each chunk (cached to disk so a failed reduce can be retried), then
synthesizes the final document. The map cache lives in ``contents/.partials`` and
is cleared on success.

Progress is reported through a ``reporter(**event)`` callback so the caller (the
worker) can render it; this module performs no terminal I/O of its own.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil

from books_extract import layout
from books_extract.errors import ExtractionFailed
from books_extract.prompts import load_prompt
from books_extract.providers import call_llm

# Genre-neutral targets for the intermediate map/merge steps, by preset. The final
# distill call enforces the real schema; these only steer what to KEEP per chunk.
CAPTURE_TARGETS = {
    "general": (
        "key ideas and arguments, important facts/dates/numbers, people and events, "
        "frameworks and step-by-step methods, notable verbatim quotes, and examples"
    ),
    "technical": (
        "concepts, formulas (in LaTeX, with every symbol defined), methods/algorithms "
        "(steps, parameters, pseudocode), key results/numbers, and assumptions/limitations"
    ),
}

MAP_PROMPT_TMPL = (
    "From this EXCERPT of a book, extract all of its substantive knowledge: {capture}. "
    "Be dense and strictly faithful to the text — do NOT invent anything, and mark anything "
    "ambiguous or inferred with [UNCERTAIN]. Preserve exact numbers, names, dates, and any "
    "formulas (formulas in LaTeX using $...$ or $$...$$, never \\( \\) or \\[ \\]). Output in "
    "markdown, no preamble, no schema headers. If this excerpt contains the book's title or "
    "copyright page, START your output with one line `BOOK METADATA: title=<...>; authors=<...>; "
    "year=<this edition's year>` copied verbatim from that page (do NOT use a different book "
    "mentioned in the preface/foreword/praise pages)."
)

MERGE_PROMPT_TMPL = (
    "You are consolidating several PARTIAL notes from the SAME book into one denser, deduplicated "
    "set of notes. Merge them faithfully: keep every distinct {capture}, preserve exact "
    "numbers/names/dates/formulas and any `BOOK METADATA:` line, and remove only duplication and "
    "redundant prose. Do NOT invent or infer beyond what the partials state; keep any [UNCERTAIN] "
    "marks. Output dense markdown, no preamble, no schema headers."
)

# Short, noun-phrase variant of CAPTURE_TARGETS used in the spine instruction.
CAPTURE_TERMS = {
    "general": "ideas, facts, people, and methods",
    "technical": "concepts, formulas, methods, and results",
}

# Per-chapter prompt for outline-driven mode: a spine-aware variant of MAP_PROMPT_TMPL.
# The model emits a compact <<SPINE>> block (the running index entry) followed by the
# dense chapter summary; the spine carries cross-chapter context to later chapters.
CHAPTER_PROMPT_TMPL = (
    "You are summarizing ONE CHAPTER of a book, in reading order. From THIS CHAPTER's text, "
    "extract all of its substantive knowledge: {capture}. Be dense and strictly faithful to THIS "
    "CHAPTER — do NOT invent anything, and mark anything ambiguous or inferred with [UNCERTAIN]. "
    "Preserve exact numbers, names, dates, and any formulas (LaTeX using $...$ or $$...$$, never "
    "\\( \\) or \\[ \\]).\n\n"
    "You are given a SPINE: a running index of what EARLIER chapters already covered. Use it ONLY "
    "to avoid re-explaining concepts already introduced and to cross-reference them by name (e.g. "
    "\"building on the trend framework from an earlier chapter\"). Do NOT summarize earlier chapters "
    "and do NOT copy spine content as if it belonged to this chapter — summarize ONLY the chapter "
    "text provided below.\n\n"
    "If this chapter contains the book's title or copyright page, START your output (before the "
    "<<SPINE>> block) with one line `BOOK METADATA: title=<...>; authors=<...>; year=<this edition's "
    "year>` copied verbatim from that page (do NOT use a different book named in the praise/preface).\n\n"
    "Output EXACTLY in this form, no preamble, no schema headers:\n"
    "<<SPINE>>\n"
    "- 4 to 8 terse bullets naming the NEW key {capture_terms} this chapter introduces (each a noun "
    "phrase or short clause; this becomes the index entry later chapters will see)\n"
    "<</SPINE>>\n\n"
    "<the dense chapter summary as markdown>"
)


_LANGUAGE_NAMES = {
    "pt-br": "Brazilian Portuguese",
    "pt": "Portuguese",
    "pt-pt": "European Portuguese",
    "es": "Spanish",
    "fr": "French",
    "de": "German",
    "it": "Italian",
    "ja": "Japanese",
    "zh": "Chinese",
    "zh-cn": "Simplified Chinese",
    "ru": "Russian",
}

_ENGLISH = {"", "en", "en-us", "en-gb", "english"}


def language_directive(language: str) -> str:
    """Return a prompt prefix that forces the OUTPUT language, or '' for English.

    Only the document *content* is translated. Section headings, YAML frontmatter
    keys, and kebab-case tags stay in English so schema validation and the
    SUMMARY.md index (which match those markers literally) keep working across
    languages.
    """
    lang = (language or "").strip()
    if lang.lower() in _ENGLISH:
        return ""
    name = _LANGUAGE_NAMES.get(lang.lower(), lang)
    return (
        f"LANGUAGE: Write ALL document CONTENT in {name} — every TL;DR bullet, definition, "
        "explanation and prose. BUT keep the STRUCTURE in English exactly as specified below: "
        "the YAML frontmatter keys (title, authors, year, tags), the section headings (e.g. "
        "'## TL;DR'), and the lowercase kebab-case tag values must stay in English and must NOT "
        "be translated. Keep proper nouns, book titles, author names, code and mathematical "
        f"notation unchanged. The reader wants the knowledge itself in {name}.\n\n"
    )


def _noop(**_kw) -> None:
    pass


# --------------------------------------------------------------------------- chunking
def _split_chunks(text: str, max_chars: int) -> list[str]:
    """Split on markdown heading boundaries, packing sections up to ``max_chars``."""
    sections = re.split(r"(?m)^(?=#{1,4} )", text)  # split right before a heading line
    chunks: list[str] = []
    cur = ""
    for sec in sections:
        if len(sec) > max_chars:  # a single section too big: flush, then paragraph-split it
            if cur.strip():
                chunks.append(cur)
                cur = ""
            chunks.extend(_split_by_paragraph(sec, max_chars))
            continue
        if len(cur) + len(sec) > max_chars and cur:
            chunks.append(cur)
            cur = ""
        cur += sec
    if cur.strip():
        chunks.append(cur)
    return chunks


def _split_by_paragraph(text: str, max_chars: int) -> list[str]:
    chunks: list[str] = []
    cur = ""
    for paragraph in text.split("\n\n"):
        if len(cur) + len(paragraph) + 2 > max_chars and cur:
            chunks.append(cur)
            cur = ""
        cur += paragraph + "\n\n"
    if cur.strip():
        chunks.append(cur)
    return chunks


def _condense_partials(partials, provider, model, merge_prompt, limit, reporter) -> str:
    """Tree-reduce map partials until their joined text fits one reduce call."""
    sep = "\n\n---\n\n"
    level = 0
    while True:
        joined = sep.join(partials)
        if len(partials) == 1 or len(joined) <= limit:
            return joined

        batches, cur, cur_len = [], [], 0
        for p in partials:
            if cur and cur_len + len(p) + len(sep) > limit:
                batches.append(cur)
                cur, cur_len = [], 0
            cur.append(p)
            cur_len += len(p) + len(sep)
        if cur:
            batches.append(cur)

        if len(batches) >= len(partials):  # a single partial already exceeds the limit
            reporter(phase="summarize", mode="merge", warning="a partial exceeds the reduce limit; truncating")
            return joined[:limit]

        level += 1
        reporter(phase="summarize", mode="merge", level=level, batches=len(batches))
        merged = []
        for b in batches:
            merged.append(call_llm(merge_prompt, sep.join(b), model, provider))
        partials = merged


# --------------------------------------------------------------------------- footer
def _with_footer(text: str, slug: str, provider: str, model: str, schema_label: str) -> str:
    footer = (
        f"\n\n---\n_Distilled from `{slug}` via {provider} ({model}) — preset: {schema_label}._"
    )
    return text.rstrip() + footer


def _capture_for(settings) -> str:
    key = settings.preset
    if settings.prompt_path:
        key = settings.schema if settings.schema in CAPTURE_TARGETS else "general"
    return CAPTURE_TARGETS.get(key, CAPTURE_TARGETS["general"])


def _schema_label(settings) -> str:
    return "custom" if settings.prompt_path else settings.preset


def _capture_terms_for(settings) -> str:
    key = settings.preset
    if settings.prompt_path:
        key = settings.schema if settings.schema in CAPTURE_TERMS else "general"
    return CAPTURE_TERMS.get(key, CAPTURE_TERMS["general"])


# --------------------------------------------------------------------------- spine (chapter mode)
_SPINE_RE = re.compile(r"<<SPINE>>(.*?)<</SPINE>>", re.S | re.I)


def _split_spine(raw: str) -> tuple[str | None, str]:
    """Split a chapter call's output into (spine_entry, body). entry is None if absent."""
    m = _SPINE_RE.search(raw)
    if not m:
        return None, raw.strip()
    entry = m.group(1).strip()
    body = (raw[: m.start()] + raw[m.end():]).strip()
    return (entry or None), body


def _fallback_spine_entry(body: str, cap: int) -> str:
    """Synthesize a spine entry from the body when the model omitted the <<SPINE>> block."""
    bullets = [ln.strip() for ln in body.splitlines() if ln.strip()[:1] in "-*"]
    if bullets:
        return "\n".join(bullets[:6])[:cap]
    return " ".join(body.split())[:cap]


def _bounded_spine(entries, max_chars: int) -> str:
    """Render the running spine, rolling up the oldest entries if over ``max_chars``."""
    if not entries:
        return ""
    blocks = [f"### {t}\n{e}".strip() for t, e in entries]
    joined = "\n\n".join(blocks)
    if len(joined) <= max_chars:
        return joined
    kept, total = [], 0
    for b in reversed(blocks):  # keep the newest blocks that fit
        if kept and total + len(b) + 2 > max_chars:
            break
        kept.append(b)
        total += len(b) + 2
    kept.reverse()
    n_rolled = len(blocks) - len(kept)
    parts = []
    if n_rolled:
        titles = "; ".join(t for t, _ in entries[:n_rolled])
        parts.append(f"### Earlier chapters (1–{n_rolled})\n{titles}")
    parts.extend(kept)
    return "\n\n".join(parts)[:max_chars]


def _chapter_frontmatter(book_slug: str, ch: dict) -> str:
    title = str(ch.get("title", "")).replace('"', "'")
    return (
        "---\n"
        f"book: {book_slug}\n"
        f"chapter: {ch.get('index')}\n"
        f'title: "{title}"\n'
        f"pages: \"{ch.get('start_page')}–{ch.get('end_page')}\"\n"
        "---\n"
    )


def _load_chapter_manifest(input_dir, slug, settings):
    """Return the ordered chapter list from chapters.json, or None to use the flat path.

    None (⇒ fallback) when: chapter mode is off, no manifest, the manifest marks
    chapter_mode false (reconciliation failed at extraction), it is empty/unparseable,
    or any chapter's text file is missing (incomplete extraction).
    """
    if getattr(settings, "chapter_mode", "auto") == "off":
        return None
    mpath = layout.chapters_json(input_dir, slug)
    if not mpath.exists():
        return None
    try:
        data = json.loads(mpath.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None
    if not data.get("chapter_mode"):
        return None
    chapters = data.get("chapters") or []
    if not chapters:
        return None
    contents = layout.contents_dir(input_dir, slug)
    for c in chapters:
        if not (contents / c.get("file", "")).exists():
            return None
    return chapters


def _summarize_by_chapters(slug, input_dir, settings, chapters, body_prompt, capture, content,
                           *, reporter=_noop) -> str:
    """Summarize chapters in order, threading a bounded running spine, then consolidate."""
    lang = language_directive(getattr(settings, "language", "en"))
    chapter_prompt = lang + CHAPTER_PROMPT_TMPL.format(
        capture=capture, capture_terms=_capture_terms_for(settings)
    )
    merge_prompt = MERGE_PROMPT_TMPL.format(capture=capture)
    chap_model = settings.chapter_model or settings.map_model
    contents = layout.contents_dir(input_dir, slug)
    cache = layout.chapter_partials_dir(input_dir, slug)
    cache.mkdir(parents=True, exist_ok=True)

    # Only chapters/appendices are summarized; front matter feeds metadata via the
    # reduce step's front-matter prepend, and back matter (index/biblio) is noise.
    body_segs = [c for c in chapters if c.get("kind") in ("chapter", "appendix")]

    spine_entries: list[tuple[str, str]] = []
    chapter_bodies: list[str] = []
    for i, ch in enumerate(body_segs, 1):
        title = ch.get("title", ch.get("slug", ""))
        text = (contents / ch["file"]).read_text(encoding="utf-8")
        key = hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]
        cache_file = cache / f"{key}.md"
        if cache_file.exists() and cache_file.stat().st_size > 0:
            reporter(phase="summarize", mode="chapter", i=i, n=len(body_segs), title=title, cached=True)
            raw = cache_file.read_text(encoding="utf-8")
        else:
            reporter(phase="summarize", mode="chapter", i=i, n=len(body_segs), title=title)
            spine = _bounded_spine(spine_entries, settings.spine_max_chars)
            chapter_input = (
                "<<SPINE — what earlier chapters already covered>>\n"
                f"{spine or '(this is the first chapter)'}\n<<END SPINE>>\n\n"
                "<<CHAPTER TEXT — summarize ONLY this>>\n"
                f"{text}"
            )
            raw = call_llm(chapter_prompt, chapter_input, chap_model, settings.provider)
            cache_file.write_text(raw, encoding="utf-8")

        entry, cbody = _split_spine(raw)
        if not entry:
            entry = _fallback_spine_entry(cbody, settings.spine_entry_chars)
        spine_entries.append((title, entry[: settings.spine_entry_chars]))
        chapter_bodies.append(cbody)

        out_file = layout.chapter_summary_md(input_dir, slug, ch["slug"])
        out_file.parent.mkdir(parents=True, exist_ok=True)
        out_file.write_text(_chapter_frontmatter(slug, ch) + "\n" + cbody + "\n", encoding="utf-8")

    joined = _condense_partials(
        chapter_bodies, settings.provider, settings.reduce_model, merge_prompt,
        settings.reduce_limit, reporter,
    )
    front = content[: settings.front_matter_chars]
    reduce_input = (
        "<<BOOK FRONT MATTER — verbatim title/copyright page; use ONLY to fill the YAML "
        "frontmatter (title/authors/year), NOT as body content>>\n"
        f"{front}\n<<END BOOK FRONT MATTER>>\n\n"
        "<<CHAPTER SUMMARIES — the actual content to distill>>\n"
        f"{joined}"
    )
    reporter(phase="summarize", mode="reduce")
    return call_llm(body_prompt, reduce_input, settings.reduce_model, settings.provider)


# --------------------------------------------------------------------------- pipeline
def summarize(slug: str, input_dir, settings, *, reporter=_noop):
    """Summarize ``content.md`` for ``slug`` into ``<slug>.md``. Return the output Path."""
    content_path = layout.content_md(input_dir, slug)
    if not content_path.exists():
        raise ExtractionFailed(f"{content_path} does not exist; run extraction first.")
    content = content_path.read_text(encoding="utf-8")

    body, validator = load_prompt(settings)
    body = language_directive(getattr(settings, "language", "en")) + body
    capture = _capture_for(settings)
    map_prompt = MAP_PROMPT_TMPL.format(capture=capture)
    merge_prompt = MERGE_PROMPT_TMPL.format(capture=capture)

    out_path = layout.summary_md(input_dir, slug)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    chapters = _load_chapter_manifest(input_dir, slug, settings)
    if chapters:
        final = _summarize_by_chapters(
            slug, input_dir, settings, chapters, body, capture, content, reporter=reporter
        )
    elif len(content) <= settings.chunk_threshold:
        reporter(phase="summarize", mode="single", chars=len(content))
        final = call_llm(body, content, settings.reduce_model, settings.provider)
    else:
        chunks = _split_chunks(content, settings.chunk_size)
        cache = layout.partials_dir(input_dir, slug)
        cache.mkdir(parents=True, exist_ok=True)
        partials = []
        for i, ch in enumerate(chunks, 1):
            cache_file = cache / f"{hashlib.sha1(ch.encode('utf-8')).hexdigest()[:16]}.md"
            if cache_file.exists() and cache_file.stat().st_size > 0:
                reporter(phase="summarize", mode="map", i=i, n=len(chunks), cached=True)
                partials.append(cache_file.read_text(encoding="utf-8"))
                continue
            reporter(phase="summarize", mode="map", i=i, n=len(chunks))
            out = call_llm(map_prompt, ch, settings.map_model, settings.provider)
            cache_file.write_text(out, encoding="utf-8")
            partials.append(out)

        joined = _condense_partials(
            partials, settings.provider, settings.reduce_model, merge_prompt,
            settings.reduce_limit, reporter,
        )
        # Forward the book's front matter verbatim so map-reduce books still get
        # correct frontmatter (the map step may drop the title/copyright page).
        front = content[: settings.front_matter_chars]
        reduce_input = (
            "<<BOOK FRONT MATTER — verbatim title/copyright page; use ONLY to fill the YAML "
            "frontmatter (title/authors/year), NOT as body content>>\n"
            f"{front}\n<<END BOOK FRONT MATTER>>\n\n"
            "<<CHAPTER SUMMARIES — the actual content to distill>>\n"
            f"{joined}"
        )
        reporter(phase="summarize", mode="reduce")
        final = call_llm(body, reduce_input, settings.reduce_model, settings.provider)

    final = _with_footer(final, slug, settings.provider, settings.reduce_model, _schema_label(settings))

    issues = validator(final)
    if issues:
        reporter(phase="warn", issues=issues)

    out_path.write_text(final + "\n", encoding="utf-8")
    shutil.rmtree(layout.partials_dir(input_dir, slug), ignore_errors=True)
    shutil.rmtree(layout.chapter_partials_dir(input_dir, slug), ignore_errors=True)
    return out_path
