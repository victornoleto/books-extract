import json

from books_extract import extract as E
from books_extract import layout
from books_extract import outline as O


def fake_docling(pdf, out_dir, **kw):
    (out_dir / "content.md").write_text("docling text", encoding="utf-8")
    return {"engine": "docling", "n_chars": 12, "n_figures": 3, "n_tables": 2}


def fake_pymupdf(pdf, out_dir, **kw):
    (out_dir / "content.md").write_text("pymupdf text", encoding="utf-8")
    return {"engine": "pymupdf4llm", "n_chars": 12, "n_figures": 1, "n_tables": 0}


def raises(exc):
    def f(*a, **k):
        raise exc

    return f


def make_pdf(tmp_path, name="book.pdf"):
    p = tmp_path / name
    p.write_bytes(b"%PDF-1.4 fake")
    return p


def test_extract_uses_docling_by_default_and_writes_meta(tmp_path, monkeypatch):
    pdf = make_pdf(tmp_path)
    monkeypatch.setattr(E, "extract_docling", fake_docling)
    monkeypatch.setattr(E, "extract_pymupdf", raises(AssertionError("must not fall back")))

    meta = E.extract(pdf, tmp_path, "book", "deadbeef", engine="docling")

    assert meta == {
        "slug": "book",
        "source": "book.pdf",
        "hash": "deadbeef",
        "engine": "docling",
        "n_chars": 12,
        "n_figures": 3,
        "n_tables": 2,
    }
    on_disk = json.loads(layout.meta_json(tmp_path, "book").read_text(encoding="utf-8"))
    assert on_disk["hash"] == "deadbeef"
    assert layout.content_md(tmp_path, "book").read_text(encoding="utf-8") == "docling text"


def test_falls_back_to_pymupdf_on_import_error(tmp_path, monkeypatch):
    pdf = make_pdf(tmp_path)
    monkeypatch.setattr(E, "extract_docling", raises(ImportError("no docling")))
    monkeypatch.setattr(E, "extract_pymupdf", fake_pymupdf)

    meta = E.extract(pdf, tmp_path, "book", "h", engine="docling")
    assert meta["engine"] == "pymupdf4llm"


def test_falls_back_to_pymupdf_on_docling_exception(tmp_path, monkeypatch):
    pdf = make_pdf(tmp_path)
    monkeypatch.setattr(E, "extract_docling", raises(RuntimeError("boom")))
    monkeypatch.setattr(E, "extract_pymupdf", fake_pymupdf)

    meta = E.extract(pdf, tmp_path, "book", "h")
    assert meta["engine"] == "pymupdf4llm"


def test_engine_pymupdf_skips_docling(tmp_path, monkeypatch):
    pdf = make_pdf(tmp_path)
    monkeypatch.setattr(E, "extract_docling", raises(AssertionError("docling must be skipped")))
    monkeypatch.setattr(E, "extract_pymupdf", fake_pymupdf)

    meta = E.extract(pdf, tmp_path, "book", "h", engine="pymupdf")
    assert meta["engine"] == "pymupdf4llm"


def test_meta_includes_contents_layout(tmp_path, monkeypatch):
    pdf = make_pdf(tmp_path, "My Book.pdf")
    monkeypatch.setattr(E, "extract_docling", fake_docling)
    E.extract(pdf, tmp_path, "my-book", "abc", engine="docling")
    # everything lands under books-extract/<slug>/contents/
    assert layout.meta_json(tmp_path, "my-book").exists()
    assert layout.content_md(tmp_path, "my-book").exists()
    assert layout.contents_dir(tmp_path, "my-book").name == "contents"


# --- chapter (outline) mode ------------------------------------------------

class FakeDoc:
    """Minimal stand-in for a converted DoclingDocument: per-page markdown export."""

    def __init__(self, pages):  # pages: dict[int, str]
        self._pages = pages
        self.pictures = []
        self.tables = []

    def export_to_markdown(self, page_no=None):
        if page_no is None:
            return "".join(self._pages[p] for p in sorted(self._pages))
        return self._pages.get(page_no, "")


def usable_outline():
    # front (p1), three ~10-page chapters; tiles pages 1..31.
    toc = [(1, "CHAPTER 1 Alpha", 2), (1, "CHAPTER 2 Beta", 12), (1, "CHAPTER 3 Gamma", 22)]
    return O.build_outline_from_toc(toc, 31)


def test_docling_markdown_for_range_joins_pages():
    doc = FakeDoc({p: f"P{p}." for p in range(1, 6)})
    assert E._docling_markdown_for_range(doc, 2, 4) == "P2.\n\nP3.\n\nP4."


def test_emit_chapters_writes_files_and_manifest(tmp_path):
    out_dir = layout.contents_dir(tmp_path, "bk")
    out_dir.mkdir(parents=True, exist_ok=True)
    pages = {p: f"page {p} body. " for p in range(1, 32)}
    doc = FakeDoc(pages)
    content = doc.export_to_markdown()  # full export = baseline for reconciliation
    o = usable_outline()

    info = E._emit_chapters_docling(doc, out_dir, "bk", o, content)

    assert info["chapters"] == 3
    # per-chapter TEXT files under contents/chapters/
    assert layout.chapter_md(tmp_path, "bk", "01-alpha").exists()
    assert "page 2 body." in layout.chapter_md(tmp_path, "bk", "01-alpha").read_text()
    man = json.loads(layout.chapters_json(tmp_path, "bk").read_text())
    assert man["chapter_mode"] is True
    assert [c["slug"] for c in man["chapters"]] == [
        "00-front-matter", "01-alpha", "02-beta", "03-gamma",
    ]
    assert man["chapters"][1]["start_page"] == 2 and man["chapters"][1]["end_page"] == 11


def test_emit_chapters_reconciliation_falls_back(tmp_path):
    out_dir = layout.contents_dir(tmp_path, "bk")
    out_dir.mkdir(parents=True, exist_ok=True)
    doc = FakeDoc({p: f"p{p} " for p in range(1, 32)})
    # content.md is 100x larger than the page slices -> catastrophic mismatch.
    content = "x" * (len(doc.export_to_markdown()) * 100)
    o = usable_outline()

    info = E._emit_chapters_docling(doc, out_dir, "bk", o, content)

    assert info is None
    assert not layout.chapters_json(tmp_path, "bk").exists()  # no manifest -> summarize falls back


def test_extract_off_mode_never_reads_outline(tmp_path, monkeypatch):
    pdf = make_pdf(tmp_path)
    captured = {}

    def fake(pdf, out_dir, **kw):
        captured["outline"] = kw.get("outline")
        (out_dir / "content.md").write_text("x", encoding="utf-8")
        return {"engine": "docling", "n_chars": 1, "n_figures": 0, "n_tables": 0}

    monkeypatch.setattr(E, "extract_docling", fake)
    monkeypatch.setattr(E._outline, "build_outline", raises(AssertionError("must not read outline")))

    E.extract(pdf, tmp_path, "book", "h", engine="docling", chapter_mode="off")
    assert captured["outline"] is None


def test_extract_passes_usable_outline_to_engine(tmp_path, monkeypatch):
    pdf = make_pdf(tmp_path)
    captured = {}

    def fake(pdf, out_dir, **kw):
        captured["outline"] = kw.get("outline")
        (out_dir / "content.md").write_text("x", encoding="utf-8")
        return {"engine": "docling", "n_chars": 1, "n_figures": 0, "n_tables": 0}

    monkeypatch.setattr(E, "extract_docling", fake)
    monkeypatch.setattr(E._outline, "build_outline", lambda pdf: usable_outline())

    E.extract(pdf, tmp_path, "book", "h", engine="docling", chapter_mode="auto")
    assert captured["outline"] is not None
    assert captured["outline"].usable is True


def test_extract_unusable_outline_not_passed(tmp_path, monkeypatch):
    pdf = make_pdf(tmp_path)
    captured = {}

    def fake(pdf, out_dir, **kw):
        captured["outline"] = kw.get("outline")
        (out_dir / "content.md").write_text("x", encoding="utf-8")
        return {"engine": "docling", "n_chars": 1, "n_figures": 0, "n_tables": 0}

    unusable = O.build_outline_from_toc([], 0)
    monkeypatch.setattr(E, "extract_docling", fake)
    monkeypatch.setattr(E._outline, "build_outline", lambda pdf: unusable)

    E.extract(pdf, tmp_path, "book", "h", engine="docling", chapter_mode="auto")
    assert captured["outline"] is None
