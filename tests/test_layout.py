from pathlib import Path

from books_extract import layout


def test_output_root():
    assert layout.output_root(Path("/in")) == Path("/in/books-extract")


def test_book_and_contents_paths():
    inp = Path("/in")
    assert layout.book_dir(inp, "s") == Path("/in/books-extract/s")
    assert layout.contents_dir(inp, "s") == Path("/in/books-extract/s/contents")
    assert layout.figures_dir(inp, "s") == Path("/in/books-extract/s/contents/figures")
    assert layout.content_md(inp, "s") == Path("/in/books-extract/s/contents/content.md")
    assert layout.meta_json(inp, "s") == Path("/in/books-extract/s/contents/meta.json")
    assert layout.tables_json(inp, "s") == Path("/in/books-extract/s/contents/tables.json")
    assert layout.partials_dir(inp, "s") == Path("/in/books-extract/s/contents/.partials")
    assert layout.status_file(inp, "s") == Path("/in/books-extract/s/contents/.status")


def test_summary_and_index_paths():
    inp = Path("/in")
    assert layout.summary_md(inp, "s") == Path("/in/books-extract/s/s.md")
    assert layout.index_md(inp) == Path("/in/books-extract/SUMMARY.md")


def test_chapter_text_paths_live_under_contents():
    inp = Path("/in")
    assert layout.chapters_dir(inp, "s") == Path("/in/books-extract/s/contents/chapters")
    assert layout.chapter_md(inp, "s", "01-intro") == Path(
        "/in/books-extract/s/contents/chapters/01-intro.md"
    )
    assert layout.chapters_json(inp, "s") == Path("/in/books-extract/s/contents/chapters.json")
    assert layout.chapter_partials_dir(inp, "s") == Path(
        "/in/books-extract/s/contents/.chapter-partials"
    )


def test_chapter_summary_paths_live_beside_the_final_doc():
    inp = Path("/in")
    # Summaries are a peer of <slug>.md, NOT under contents/ (which holds extracted text).
    assert layout.chapter_summaries_dir(inp, "s") == Path("/in/books-extract/s/chapters")
    assert layout.chapter_summary_md(inp, "s", "01-intro") == Path(
        "/in/books-extract/s/chapters/01-intro.md"
    )
