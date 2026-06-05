"""Extract a PDF into ``books-extract/<slug>/contents/`` (text + figures + tables).

Default engine: Docling (best at formulas/tables/layout). Automatic fallback to
PyMuPDF4LLM if Docling is unavailable or fails, or when ``engine="pymupdf"``.

OCR is intentionally NOT supported: scanned/image-only PDFs are detected and
skipped upstream (see ``pdfprobe``); this module only handles born-digital text.

Install the extraction backends with: ``uv sync --extra extract``.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from books_extract import layout
from books_extract import outline as _outline

# Outline mode safety net: if the per-chapter page slices capture less than this
# fraction of the flat content.md (e.g. many elements lack page provenance), we
# distrust the split and fall back to the flat path. Tuned lenient on purpose —
# per-page export vs full export differ only in whitespace/page-break joins.
_RECONCILE_MIN_RATIO = 0.5


def extract_docling(pdf: Path, out_dir: Path, *, formulas: bool = True,
                    outline=None, slug: str = "") -> dict:
    """Extract with Docling. Raises ImportError if docling is not installed."""
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import (
        AcceleratorDevice,
        AcceleratorOptions,
        PdfPipelineOptions,
    )
    from docling.document_converter import DocumentConverter, PdfFormatOption

    opts = PdfPipelineOptions()
    opts.generate_picture_images = True  # rasterize figures so we can save them
    opts.images_scale = 1.0  # 1x keeps figures readable but uses ~4x less RAM than 2x
    opts.do_table_structure = True  # structured tables
    opts.do_formula_enrichment = formulas  # display equations -> LaTeX (slower)
    opts.do_ocr = False  # OCR is not supported; scanned PDFs are skipped upstream

    # Run Docling's torch models on the GPU when available; silently CPU otherwise.
    try:
        import torch

        if torch.cuda.is_available():
            opts.accelerator_options = AcceleratorOptions(device=AcceleratorDevice.CUDA)
            print(f"[info] docling on GPU: {torch.cuda.get_device_name(0)}", file=sys.stderr)
    except Exception:  # noqa: BLE001
        pass

    converter = DocumentConverter(
        format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)}
    )
    result = converter.convert(str(pdf))
    doc = result.document

    content = doc.export_to_markdown()
    (out_dir / "content.md").write_text(content, encoding="utf-8")

    figures = out_dir / "figures"
    n_figs = 0
    try:
        figures.mkdir(exist_ok=True)
        for i, pic in enumerate(getattr(doc, "pictures", []) or []):
            img = pic.get_image(doc) if hasattr(pic, "get_image") else None
            if img is not None:
                img.save(figures / f"fig_{i:03d}.png")
                n_figs += 1
    except Exception as e:  # noqa: BLE001
        print(f"[warn] partial figure extraction: {e}", file=sys.stderr)

    n_tables = 0
    try:
        tables = []
        for t in getattr(doc, "tables", []) or []:
            tables.append(t.export_to_dataframe(doc).to_dict(orient="records"))
        (out_dir / "tables.json").write_text(
            json.dumps(tables, indent=2, ensure_ascii=False, default=str), encoding="utf-8"
        )
        n_tables = len(tables)
    except Exception as e:  # noqa: BLE001
        print(f"[warn] partial table extraction: {e}", file=sys.stderr)

    info = {"engine": "docling", "n_chars": len(content), "n_figures": n_figs, "n_tables": n_tables}
    if outline is not None:
        chap = _emit_chapters_docling(doc, out_dir, slug, outline, content)
        if chap:
            info.update(chap)
    return info


def extract_pymupdf(pdf: Path, out_dir: Path, *, outline=None, slug: str = "") -> dict:
    """Extract with PyMuPDF4LLM (light fallback)."""
    import pymupdf4llm

    figures = out_dir / "figures"
    figures.mkdir(exist_ok=True)
    content = pymupdf4llm.to_markdown(
        str(pdf), write_images=True, image_path=str(figures), image_format="png"
    )
    (out_dir / "content.md").write_text(content, encoding="utf-8")
    n_figs = len(list(figures.glob("*.png")))
    info = {"engine": "pymupdf4llm", "n_chars": len(content), "n_figures": n_figs, "n_tables": 0}
    if outline is not None:
        chap = _emit_chapters_pymupdf(pdf, out_dir, slug, outline, content)
        if chap:
            info.update(chap)
    return info


# --- outline (chapter) emission --------------------------------------------
def _docling_markdown_for_range(doc, start_page: int, end_page: int) -> str:
    """Serialize an already-converted Docling document for a page range (no model reload)."""
    parts = [doc.export_to_markdown(page_no=p) for p in range(start_page, end_page + 1)]
    return "\n\n".join(p for p in parts if p.strip())


def _prov_page(item):
    try:
        return int(item.prov[0].page_no)
    except Exception:  # noqa: BLE001
        return None


def _pages_by_segment(items, outline) -> dict:
    """Map each segment slug to the pages of the items (figures/tables) it contains."""
    out: dict[str, list[int]] = {}
    try:
        for it in items or []:
            pg = _prov_page(it)
            if pg is None:
                continue
            for s in outline.segments:
                if s.start_page <= pg <= s.end_page:
                    out.setdefault(s.slug, []).append(pg)
                    break
    except Exception:  # noqa: BLE001
        return {}
    return out


def _write_chapters(out_dir: Path, slug: str, outline, texts: dict, content: str, *,
                    engine: str, figure_pages=None, table_pages=None) -> dict | None:
    """Reconcile slices vs content.md, then write per-chapter text + chapters.json.

    Returns chapter meta to merge, or None (fall back to flat) on reconciliation failure.
    """
    n_chars = {sl: len(t) for sl, t in texts.items()}
    base = max(1, len(content))
    ratio = sum(n_chars.values()) / base
    if ratio < _RECONCILE_MIN_RATIO:
        print(
            f"[warn] chapter slices captured {ratio:.0%} of content.md; "
            "using flat content.md for this book",
            file=sys.stderr,
        )
        return None

    cdir = out_dir / "chapters"  # == layout.chapters_dir(.., slug); out_dir is contents_dir
    cdir.mkdir(parents=True, exist_ok=True)
    for s in outline.segments:
        (cdir / f"{s.slug}.md").write_text(texts.get(s.slug, ""), encoding="utf-8")

    man = _outline.manifest(
        outline, slug=slug, engine=engine, n_chars=n_chars,
        figure_pages=figure_pages, table_pages=table_pages,
        reconciliation_delta=round(1 - ratio, 4),
    )
    (out_dir / "chapters.json").write_text(
        json.dumps(man, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    n_ch = sum(1 for s in outline.segments if s.kind == "chapter")
    return {"chapters": n_ch, "outline_reason": outline.reason}


def _emit_chapters_docling(doc, out_dir: Path, slug: str, outline, content: str) -> dict | None:
    texts = {s.slug: _docling_markdown_for_range(doc, s.start_page, s.end_page)
             for s in outline.segments}
    figs = _pages_by_segment(getattr(doc, "pictures", []), outline)
    tabs = _pages_by_segment(getattr(doc, "tables", []), outline)
    return _write_chapters(out_dir, slug, outline, texts, content,
                           engine="docling", figure_pages=figs, table_pages=tabs)


def _emit_chapters_pymupdf(pdf: Path, out_dir: Path, slug: str, outline, content: str) -> dict | None:
    import pymupdf4llm

    texts = {}
    for s in outline.segments:
        pages = list(range(s.start_page - 1, s.end_page))  # pymupdf pages are 0-based
        texts[s.slug] = pymupdf4llm.to_markdown(str(pdf), pages=pages)
    return _write_chapters(out_dir, slug, outline, texts, content, engine="pymupdf4llm")


def extract(pdf_path, input_dir, slug: str, file_hash: str, *, engine: str = "docling",
            fast: bool = False, chapter_mode: str = "auto") -> dict:
    """Extract one PDF into the per-book ``contents/`` folder. Returns the meta dict.

    The slug and file hash are supplied by the caller (the orchestrator assigns
    collision-free slugs and hashes the file for dedup). Writes ``meta.json``.

    When ``chapter_mode`` is not "off" and the PDF has a usable embedded outline,
    also writes per-chapter text under ``contents/chapters/`` plus a ``chapters.json``
    manifest; otherwise extraction is unchanged (flat ``content.md`` only).
    """
    pdf = Path(pdf_path)
    out_dir = layout.contents_dir(input_dir, slug)
    out_dir.mkdir(parents=True, exist_ok=True)

    outline = None
    if chapter_mode != "off":
        try:
            outline = _outline.build_outline(pdf)
        except Exception as e:  # noqa: BLE001
            print(f"[warn] outline read failed ({e}); chapter mode off for this book", file=sys.stderr)
    use_chapters = outline is not None and (outline.usable or (chapter_mode == "on" and bool(outline.segments)))
    eff = outline if use_chapters else None

    if engine == "pymupdf":
        info = extract_pymupdf(pdf, out_dir, outline=eff, slug=slug)
    else:
        try:
            info = extract_docling(pdf, out_dir, formulas=not fast, outline=eff, slug=slug)
        except ImportError:
            print(
                "[warn] docling not installed (uv sync --extra extract). Using PyMuPDF.",
                file=sys.stderr,
            )
            info = extract_pymupdf(pdf, out_dir, outline=eff, slug=slug)
        except Exception as e:  # noqa: BLE001
            print(f"[warn] docling failed ({e}). Falling back to PyMuPDF.", file=sys.stderr)
            info = extract_pymupdf(pdf, out_dir, outline=eff, slug=slug)

    meta = {"slug": slug, "source": pdf.name, "hash": file_hash, **info}
    layout.meta_json(input_dir, slug).write_text(
        json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return meta
