import argparse
import json

import pytest

from books_extract import layout
from books_extract import summarize as S
from books_extract.config import Settings


def settings(lang=None, **env):
    args = argparse.Namespace(
        force=False, engine=None, fast=None, provider="claude-cli", model="sonnet",
        map_model=None, reduce_model=None, preset="general", prompt=None, schema=None,
        dry_run=False, only=None, verbose=None, lang=lang,
    )
    return Settings.resolve(args, env=env)


def write_content(tmp_path, slug, text):
    cm = layout.content_md(tmp_path, slug)
    cm.parent.mkdir(parents=True, exist_ok=True)
    cm.write_text(text, encoding="utf-8")
    return cm


def test_single_pass_writes_summary_with_footer(tmp_path, monkeypatch):
    write_content(tmp_path, "book", "# Title\nshort content")
    calls = []
    monkeypatch.setattr(
        S, "call_llm",
        lambda instr, content, model, provider: calls.append((instr, model, provider)) or "RESULT DOC",
    )
    out = S.summarize("book", tmp_path, settings())

    assert out == layout.summary_md(tmp_path, "book")
    text = out.read_text(encoding="utf-8")
    assert "RESULT DOC" in text
    assert "Distilled from `book`" in text
    assert len(calls) == 1
    assert calls[0][1] == "sonnet"  # reduce model
    assert calls[0][2] == "claude-cli"


def test_map_reduce_runs_and_cleans_cache(tmp_path, monkeypatch):
    content = "\n\n".join(f"## Ch {i}\n" + "x" * 80 for i in range(5))
    write_content(tmp_path, "big", content)
    s = settings(BOOKS_EXTRACT_CHUNK_THRESHOLD="10", BOOKS_EXTRACT_CHUNK_SIZE="100")
    monkeypatch.setattr(S, "call_llm", lambda instr, c, m, p: "OUT")
    out = S.summarize("big", tmp_path, s)

    assert out.read_text(encoding="utf-8").count("OUT") >= 1
    # cache removed on success
    assert not layout.partials_dir(tmp_path, "big").exists()


def test_map_cache_survives_failed_reduce_and_is_reused(tmp_path, monkeypatch):
    content = "\n\n".join(f"## Ch {i}\n" + "x" * 80 for i in range(4))
    write_content(tmp_path, "big", content)
    s = settings(BOOKS_EXTRACT_CHUNK_THRESHOLD="10", BOOKS_EXTRACT_CHUNK_SIZE="100")

    map_calls = [0]
    fail = [True]

    def fake(instr, content, model, provider):
        if instr.startswith("From this EXCERPT"):  # MAP
            map_calls[0] += 1
            return "MAP"
        if "consolidating" in instr:  # MERGE
            return "MERGED"
        if fail[0]:  # the distill/reduce step
            raise RuntimeError("reduce boom")
        return "FINAL"

    monkeypatch.setattr(S, "call_llm", fake)

    with pytest.raises(RuntimeError):
        S.summarize("big", tmp_path, s)
    first = map_calls[0]
    assert first >= 1
    assert layout.partials_dir(tmp_path, "big").exists()  # cache kept after failure

    fail[0] = False
    out = S.summarize("big", tmp_path, s)
    assert map_calls[0] == first  # maps reused, not recomputed
    assert "FINAL" in out.read_text(encoding="utf-8")
    assert not layout.partials_dir(tmp_path, "big").exists()


def test_reporter_receives_phase_events(tmp_path, monkeypatch):
    write_content(tmp_path, "book", "short")
    monkeypatch.setattr(S, "call_llm", lambda *a: "X")
    events = []
    S.summarize("book", tmp_path, settings(), reporter=lambda **e: events.append(e))
    assert any(e.get("mode") == "single" for e in events)


def test_missing_content_raises(tmp_path):
    with pytest.raises(Exception):
        S.summarize("nope", tmp_path, settings())


# --- output language -------------------------------------------------------

def test_language_directive_empty_for_english():
    assert S.language_directive("en") == ""
    assert S.language_directive("EN") == ""
    assert S.language_directive("") == ""


def test_language_directive_for_ptbr_keeps_structure_english():
    d = S.language_directive("pt-BR")
    assert "Brazilian Portuguese" in d
    assert "headings" in d.lower()
    assert "frontmatter" in d.lower()


def test_language_directive_unknown_tag_passthrough():
    assert " catalan" in S.language_directive("catalan").lower()


def test_summarize_injects_language_directive(tmp_path, monkeypatch):
    write_content(tmp_path, "book", "short content")
    captured = {}
    monkeypatch.setattr(
        S, "call_llm",
        lambda instr, content, model, provider: captured.update(instr=instr) or "X",
    )
    S.summarize("book", tmp_path, settings(lang="pt-BR"))
    assert "Brazilian Portuguese" in captured["instr"]


def test_summarize_english_has_no_directive(tmp_path, monkeypatch):
    write_content(tmp_path, "book", "short content")
    captured = {}
    monkeypatch.setattr(
        S, "call_llm",
        lambda instr, content, model, provider: captured.update(instr=instr) or "X",
    )
    S.summarize("book", tmp_path, settings())  # default en
    assert "LANGUAGE:" not in captured["instr"]


# --- spine helpers ---------------------------------------------------------

def test_split_spine_extracts_block_and_keeps_metadata_in_body():
    raw = "BOOK METADATA: title=X\n<<SPINE>>\n- alpha\n- beta\n<</SPINE>>\n\nThe chapter body."
    entry, body = S._split_spine(raw)
    assert "- alpha" in entry and "- beta" in entry
    assert "<<SPINE>>" not in body and "<</SPINE>>" not in body
    assert "The chapter body." in body
    assert "BOOK METADATA" in body  # metadata stays in the body for final consolidation


def test_split_spine_missing_block_returns_none_entry():
    entry, body = S._split_spine("a plain body with no spine markers")
    assert entry is None
    assert body == "a plain body with no spine markers"


def test_bounded_spine_is_capped_and_keeps_most_recent():
    entries = [(f"Ch{i}", ("- point %d " % i) * 30) for i in range(1, 12)]
    out = S._bounded_spine(entries, 250)
    assert len(out) <= 250
    assert "Ch11" in out  # newest entry survives the rollup


def test_bounded_spine_under_cap_returns_all():
    out = S._bounded_spine([("Ch1", "- a"), ("Ch2", "- b")], 10_000)
    assert "Ch1" in out and "Ch2" in out


# --- chapter (outline) summarization ---------------------------------------

def write_chapter_book(tmp_path, slug, chapters, *, chapter_mode=True):
    """chapters: list of (cslug, kind, title, text). Writes content.md + chapters.json + text files."""
    cdir = layout.chapters_dir(tmp_path, slug)
    cdir.mkdir(parents=True, exist_ok=True)
    layout.content_md(tmp_path, slug).write_text("# Book Title\nby Someone, 2013\n", encoding="utf-8")
    man = {
        "version": 1, "slug": slug, "engine": "docling", "page_count": 100,
        "chapter_mode": chapter_mode, "outline_reason": "ok", "chapters": [],
    }
    for i, (cslug, kind, title, text) in enumerate(chapters):
        (cdir / f"{cslug}.md").write_text(text, encoding="utf-8")
        man["chapters"].append({
            "index": i, "slug": cslug, "kind": kind, "title": title,
            "file": f"chapters/{cslug}.md", "start_page": i * 10 + 1, "end_page": i * 10 + 10,
            "n_chars": len(text), "figure_pages": [], "table_pages": [],
        })
    layout.chapters_json(tmp_path, slug).write_text(json.dumps(man), encoding="utf-8")


FOUR_SEG = [
    ("00-front-matter", "front", "Front Matter", "title page text"),
    ("01-alpha", "chapter", "Alpha", "Alpha chapter content about moving averages"),
    ("02-beta", "chapter", "Beta", "Beta chapter content building on alpha"),
    ("03-back-matter", "back", "Back Matter", "index entries"),
]


def chapter_aware_fake(record=None):
    """A call_llm double that returns a spine block + body for chapter calls, FINAL otherwise."""
    def fake(instr, content, model, provider):
        if "ONE CHAPTER" in instr:
            if record is not None:
                record.append(content)
            return "<<SPINE>>\n- key idea\n<</SPINE>>\n\nBODY:" + content[-15:]
        return "FINAL DOC"
    return fake


def test_load_manifest_none_when_mode_off(tmp_path):
    write_chapter_book(tmp_path, "bk", FOUR_SEG)
    assert S._load_chapter_manifest(tmp_path, "bk", settings(BOOKS_EXTRACT_CHAPTER_MODE="off")) is None


def test_load_manifest_none_when_missing(tmp_path):
    assert S._load_chapter_manifest(tmp_path, "bk", settings()) is None


def test_load_manifest_none_when_chapter_mode_false(tmp_path):
    write_chapter_book(tmp_path, "bk", FOUR_SEG, chapter_mode=False)
    assert S._load_chapter_manifest(tmp_path, "bk", settings()) is None


def test_load_manifest_none_when_a_chapter_file_missing(tmp_path):
    write_chapter_book(tmp_path, "bk", FOUR_SEG)
    layout.chapter_md(tmp_path, "bk", "01-alpha").unlink()  # incomplete extraction
    assert S._load_chapter_manifest(tmp_path, "bk", settings()) is None


def test_chapter_path_summarizes_only_body_segments_sequentially(tmp_path, monkeypatch):
    write_chapter_book(tmp_path, "bk", FOUR_SEG)
    seen = []
    monkeypatch.setattr(S, "call_llm", chapter_aware_fake(seen))
    out = S.summarize("bk", tmp_path, settings())

    assert len(seen) == 2  # front + back skipped; only the two chapters summarized
    assert "key idea" in seen[1]  # chapter 2 receives chapter 1's spine entry
    assert "FINAL DOC" in out.read_text(encoding="utf-8")


def test_chapter_path_writes_per_chapter_summary_files(tmp_path, monkeypatch):
    write_chapter_book(tmp_path, "bk", FOUR_SEG)
    monkeypatch.setattr(S, "call_llm", chapter_aware_fake())
    S.summarize("bk", tmp_path, settings())

    assert layout.chapter_summary_md(tmp_path, "bk", "01-alpha").exists()
    assert "BODY:" in layout.chapter_summary_md(tmp_path, "bk", "01-alpha").read_text()
    # front/back are not summarized into their own files
    assert not layout.chapter_summary_md(tmp_path, "bk", "00-front-matter").exists()


def test_chapter_path_emits_chapter_progress_events(tmp_path, monkeypatch):
    write_chapter_book(tmp_path, "bk", FOUR_SEG)
    monkeypatch.setattr(S, "call_llm", chapter_aware_fake())
    events = []
    S.summarize("bk", tmp_path, settings(), reporter=lambda **e: events.append(e))
    chap_events = [e for e in events if e.get("mode") == "chapter"]
    assert len(chap_events) >= 2
    assert chap_events[0].get("title") == "Alpha"


def test_chapter_cache_survives_failed_reduce_and_is_reused(tmp_path, monkeypatch):
    write_chapter_book(tmp_path, "bk", FOUR_SEG)
    chap_calls = [0]
    fail = [True]

    def fake(instr, content, model, provider):
        if "ONE CHAPTER" in instr:
            chap_calls[0] += 1
            return "<<SPINE>>\n- x\n<</SPINE>>\n\nBODY"
        if fail[0]:
            raise RuntimeError("reduce boom")
        return "FINAL"

    monkeypatch.setattr(S, "call_llm", fake)
    with pytest.raises(RuntimeError):
        S.summarize("bk", tmp_path, settings())
    first = chap_calls[0]
    assert first == 2
    assert layout.chapter_partials_dir(tmp_path, "bk").exists()  # cache kept after failure

    fail[0] = False
    out = S.summarize("bk", tmp_path, settings())
    assert chap_calls[0] == first  # chapter summaries reused, not recomputed
    assert "FINAL" in out.read_text(encoding="utf-8")
    assert not layout.chapter_partials_dir(tmp_path, "bk").exists()  # cleaned on success


def test_chapter_path_falls_back_to_flat_when_no_manifest(tmp_path, monkeypatch):
    # No chapters.json -> behaves exactly like the existing single-pass path.
    write_content(tmp_path, "bk", "# Title\nshort content")
    calls = []
    monkeypatch.setattr(
        S, "call_llm",
        lambda instr, content, model, provider: calls.append(instr) or "DOC",
    )
    S.summarize("bk", tmp_path, settings())
    assert len(calls) == 1  # single-pass, no chapter calls
    assert "ONE CHAPTER" not in calls[0]
