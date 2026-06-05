"""Read a PDF's embedded outline (bookmarks) and turn it into ordered chapter
segments for outline-driven, per-chapter summarization.

The fitz I/O is isolated in ``read_toc`` / ``_page_count``; ``build_outline_from_toc``
is a pure function over ``(toc, page_count)`` and is fully unit-testable. We slice
by PAGE RANGE (not by matching titles in the extracted text) because outline titles
often carry typographic artifacts (e.g. "Event-DrivenT rends"), so the page numbers
are the reliable signal and the titles are only cosmetic (slug/display).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from statistics import median

from books_extract import pdfprobe
from books_extract.slugs import slugify_name


@dataclass(frozen=True)
class Segment:
    index: int  # 0-based position in the emitted sequence (drives spine order)
    slug: str  # "01-introduction": zero-padded, unique within the book
    title: str  # cleaned outline title (cosmetic — slicing is by page range)
    kind: str  # "front" | "chapter" | "appendix" | "back"
    start_page: int  # 1-based inclusive (matches fitz get_toc and docling pages)
    end_page: int  # 1-based inclusive (= next top-level start - 1; last = page_count)


@dataclass(frozen=True)
class Outline:
    segments: tuple[Segment, ...]
    usable: bool
    reason: str
    n_chapters: int
    page_count: int


# Title classification (matched against the cleaned, whitespace-collapsed title).
_CHAPTER_RE = re.compile(r"^(chapter|part|section|ch)\b", re.I)
_NUMBERED_RE = re.compile(r"^\d+([.)]\s|\s)")
_ROMAN_RE = re.compile(r"^[IVXLCDM]+[.)]")
_APPENDIX_RE = re.compile(r"^(appendix|annex)\b", re.I)
# Leading enumerator stripped only for slug generation (keeps the title field intact).
_ENUM_RE = re.compile(r"^(chapter|part|section|appendix|annex|ch\.?)\s+[0-9ivxlcdm]+[:.\-\s]*", re.I)
_LEAD_NUM_RE = re.compile(r"^\d+([.)]\s*|\s+)")


def _clean_title(raw: str) -> str:
    return re.sub(r"\s+", " ", raw).strip()


def _title_slug(title: str) -> str:
    base = _ENUM_RE.sub("", title)
    base = _LEAD_NUM_RE.sub("", base).strip()
    return slugify_name(base) or slugify_name(title) or "section"


def _classify_raw(title: str) -> str:
    """Classify a top-level title as chapter | appendix | other (title only)."""
    if _APPENDIX_RE.match(title):
        return "appendix"
    if _CHAPTER_RE.match(title) or _NUMBERED_RE.match(title) or _ROMAN_RE.match(title):
        return "chapter"
    return "other"


def build_outline_from_toc(toc, page_count, *, min_chapters: int = 3, min_coverage: float = 0.5) -> Outline:
    """Pure: turn a fitz-style TOC into ordered, page-tiled segments + a usability call."""
    page_count = int(page_count or 0)

    tops: list[tuple[str, int]] = []
    for lvl, title, page in toc:
        if int(lvl) != 1:  # chapter granularity: only top-level entries
            continue
        t = _clean_title(str(title))
        if not t:
            continue
        p = max(1, int(page))
        if page_count:
            p = min(p, page_count)
        tops.append((t, p))

    if not tops:
        return Outline((), False, "no embedded outline", 0, page_count)
    if page_count <= 0:
        return Outline((), False, "could not read page count", 0, page_count)

    tops.sort(key=lambda tp: tp[1])  # stable: preserve order within equal pages
    deduped, seen = [], set()
    for t, p in tops:  # drop entries sharing a start page (keep the first)
        if p in seen:
            continue
        seen.add(p)
        deduped.append((t, p))
    tops = deduped

    raw_kinds = [_classify_raw(t) for t, _ in tops]
    chapter_idxs = [i for i, k in enumerate(raw_kinds) if k == "chapter"]
    body_idxs = [i for i, k in enumerate(raw_kinds) if k in ("chapter", "appendix")]
    n_chapters = len(chapter_idxs)
    if not chapter_idxs:
        return Outline((), False, "no chapters found in the outline", 0, page_count)

    first_c, last_body = chapter_idxs[0], body_idxs[-1]
    first_chapter_page = tops[first_c][1]

    def end_of(i: int) -> int:
        return tops[i + 1][1] - 1 if i + 1 < len(tops) else page_count

    segments: list[Segment] = []

    def add(slug_base: str, title: str, kind: str, start: int, end: int) -> None:
        idx = len(segments)
        slug = f"{idx:02d}-{slug_base}"
        segments.append(Segment(idx, slug, title, kind, start, end))

    # Front matter: merge everything before the first chapter into one segment.
    if first_chapter_page > 1:
        add("front-matter", "Front Matter", "front", 1, first_chapter_page - 1)

    # Body: chapters + appendices (and any interleaved entries), each its own segment.
    for i in range(first_c, last_body + 1):
        t, p = tops[i]
        kind = "appendix" if raw_kinds[i] == "appendix" else "chapter"
        add(_title_slug(t), t, kind, p, end_of(i))

    # Back matter: merge everything after the last body entry into one segment.
    if last_body + 1 < len(tops):
        add("back-matter", "Back Matter", "back", tops[last_body + 1][1], page_count)

    usable, reason = _judge(segments, n_chapters, page_count, first_chapter_page, min_chapters, min_coverage)
    return Outline(tuple(segments), usable, reason, n_chapters, page_count)


def _judge(segments, n_chapters, page_count, first_chapter_page, min_chapters, min_coverage):
    if n_chapters < min_chapters:
        return False, f"only {n_chapters} top-level chapter(s) (need >= {min_chapters})"
    if any(s.start_page > s.end_page for s in segments):
        return False, "outline page ranges are degenerate (start > end)"

    body = [s for s in segments if s.kind in ("chapter", "appendix")]
    body_end = max(s.end_page for s in body)
    coverage = (body_end - first_chapter_page + 1) / page_count
    if coverage < min_coverage:
        return False, (
            f"chapters cover {coverage * 100:.0f}% of pages "
            f"(need >= {min_coverage * 100:.0f}% coverage)"
        )

    chapters = [s for s in segments if s.kind == "chapter"]
    if median(s.end_page - s.start_page + 1 for s in chapters) < 2:
        return False, "chapter page ranges look degenerate (median < 2 pages)"

    return True, f"{n_chapters} chapters, {coverage * 100:.0f}% page coverage"


def manifest(outline: Outline, *, slug: str, engine: str, n_chars=None, figure_pages=None,
             table_pages=None, reconciliation_delta=None) -> dict:
    """Build the ordered ``chapters.json`` manifest that drives the summarize step."""
    n_chars = n_chars or {}
    figure_pages = figure_pages or {}
    table_pages = table_pages or {}
    return {
        "version": 1,
        "slug": slug,
        "engine": engine,
        "page_count": outline.page_count,
        "chapter_mode": outline.usable,
        "outline_reason": outline.reason,
        "reconciliation_delta": reconciliation_delta,
        "chapters": [
            {
                "index": s.index,
                "slug": s.slug,
                "kind": s.kind,
                "title": s.title,
                "file": f"chapters/{s.slug}.md",
                "start_page": s.start_page,
                "end_page": s.end_page,
                "n_chars": int(n_chars.get(s.slug, 0)),
                "figure_pages": list(figure_pages.get(s.slug, [])),
                "table_pages": list(table_pages.get(s.slug, [])),
            }
            for s in outline.segments
        ],
    }


# --- fitz I/O (isolated so the logic above stays pure & testable) ----------
def read_toc(pdf) -> list[tuple[int, str, int]]:
    """Return the embedded outline as [(level, title, page1based), ...], or [] if none."""
    try:
        import fitz  # lazy: part of the `extract` extra
    except Exception:
        return []
    try:
        doc = fitz.open(pdf)
    except Exception:
        return []
    try:
        toc = doc.get_toc(simple=True)
    except Exception:
        toc = []
    finally:
        doc.close()
    return [(int(lvl), str(title), int(page)) for lvl, title, page in (toc or [])]


def _page_count(pdf) -> int:
    return pdfprobe.page_count(pdf) or 0


def build_outline(pdf, *, min_chapters: int = 3, min_coverage: float = 0.5) -> Outline:
    """Read the PDF outline and build the page-tiled segment list + usability call."""
    return build_outline_from_toc(
        read_toc(pdf), _page_count(pdf), min_chapters=min_chapters, min_coverage=min_coverage
    )
