"""Per-book status decision: what to do with each PDF on this run.

Deduplication is content-based: each ``meta.json`` stores the PDF's sha256. A book
is skipped only when that stored hash matches the file's current hash AND its
summary exists. A different hash means the file changed -> reprocess.
"""

from __future__ import annotations

import json
from typing import NamedTuple

from books_extract import layout


class Decision(NamedTuple):
    status: str          # new | changed | done | partial | scanned
    action: str          # human-readable action for the status table
    do_extract: bool
    do_summarize: bool
    process: bool        # do_extract or do_summarize


def _stored_hash(input_dir, slug: str) -> str | None:
    path = layout.meta_json(input_dir, slug)
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8")).get("hash")
    except (ValueError, OSError):
        return None


def _summarized(input_dir, slug: str) -> bool:
    return layout.summary_md(input_dir, slug).exists()


def quick_done(input_dir, slug: str, current_hash: str) -> bool:
    """Cheap 'already fully processed' check (so callers can skip the scan probe)."""
    return _stored_hash(input_dir, slug) == current_hash and _summarized(input_dir, slug)


def decide(input_dir, slug: str, current_hash: str, *, scanned: bool = False,
           force: bool = False) -> Decision:
    if scanned:
        # Cannot extract an image-only PDF without OCR (not supported yet).
        return Decision("scanned", "skip (image-only PDF)", False, False, False)

    stored = _stored_hash(input_dir, slug)
    summarized = _summarized(input_dir, slug)

    if force:
        status = "new" if stored is None else ("changed" if stored != current_hash else "done")
        return Decision(status, "reprocess", True, True, True)

    if stored is None:
        return Decision("new", "extract + summarize", True, True, True)
    if stored != current_hash:
        return Decision("changed", "reprocess", True, True, True)
    if summarized:
        return Decision("done", "skip", False, False, False)
    return Decision("partial", "summarize", False, True, True)
