"""Cheap detection of image-only / scanned PDFs.

We do not run OCR. A born-digital book yields hundreds–thousands of characters
per page from its text layer; a pure scan yields ~0. We sample pages evenly and
average the character count, so image-heavy front matter does not skew the call.
"""

from __future__ import annotations

from pathlib import Path


def _sample_indices(n_pages: int, sample_pages: int) -> list[int]:
    """Return up to ``sample_pages`` page indices spread evenly across the doc."""
    if n_pages <= 0:
        return []
    k = min(sample_pages, n_pages)
    if k == 1:
        return [0]
    step = (n_pages - 1) / (k - 1)
    return sorted({round(i * step) for i in range(k)})


def text_chars_per_page(pdf: str | Path, sample_pages: int = 10) -> float:
    """Average extracted-text length over a sample of pages (needs PyMuPDF)."""
    import fitz  # lazy: only needed at runtime, part of the `extract` extra

    doc = fitz.open(pdf)
    try:
        n = doc.page_count
        idxs = _sample_indices(n, sample_pages)
        if not idxs:
            return 0.0
        total = sum(len(doc[i].get_text("text")) for i in idxs)
        return total / len(idxs)
    finally:
        doc.close()


def page_count(pdf: str | Path) -> int | None:
    """Best-effort page count (for progress display); None if it can't be read."""
    try:
        import fitz

        doc = fitz.open(pdf)
        try:
            return doc.page_count
        finally:
            doc.close()
    except Exception:
        return None


def is_scanned(pdf: str | Path, min_chars_per_page: int = 100) -> bool:
    """True if the PDF looks image-only/scanned (or cannot be read at all)."""
    try:
        return text_chars_per_page(pdf) < min_chars_per_page
    except Exception:
        # Broken, encrypted, or otherwise unreadable: skip it like a scan
        # rather than handing a bad file to the heavy extractor.
        return True
