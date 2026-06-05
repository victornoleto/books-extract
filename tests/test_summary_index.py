from books_extract import layout
from books_extract import summary_index as SI


def write_book(input_dir, slug, title, year, tags, tldr, authors="Auth"):
    p = layout.summary_md(input_dir, slug)
    p.parent.mkdir(parents=True, exist_ok=True)
    fm = (
        f'---\ntitle: "{title}"\nauthors: "{authors}"\nyear: "{year}"\n'
        f'tags: [{", ".join(tags)}]\n---\n'
    )
    body = "## TL;DR\n" + "\n".join(f"- {b}" for b in tldr) + "\n\n## Key Ideas\n_None._\n"
    p.write_text(fm + "\n" + body, encoding="utf-8")
    return p


def test_parse_summary_extracts_fields(tmp_path):
    p = write_book(tmp_path, "atomic-habits", "Atomic Habits", "2018", ["habits", "focus"], ["one", "two"])
    b = SI.parse_summary(p)
    assert b["slug"] == "atomic-habits"
    assert b["title"] == "Atomic Habits"
    assert b["year"] == "2018"
    assert b["tags"] == ["habits", "focus"]
    assert b["tldr"] == ["- one", "- two"]


def test_regenerate_builds_index_router_and_snapshots(tmp_path):
    write_book(tmp_path, "b-book", "B Book", "2020", ["alpha", "shared"], ["b1"])
    write_book(tmp_path, "a-book", "A Book", "2019", ["shared"], ["a1"])

    info = SI.regenerate(tmp_path)
    assert info["books"] == 2

    text = layout.index_md(tmp_path).read_text(encoding="utf-8")
    assert "## Index — 2 books" in text
    assert text.index("A Book") < text.index("B Book")  # sorted by title
    assert "## Topic → books" in text
    assert "**shared**" in text
    assert "## Per-book snapshot" in text
    assert "- a1" in text and "- b1" in text
    # ratings removed
    assert "Rel" not in text
    assert "/5" not in text


def test_first_run_seeds_intro_and_connections(tmp_path):
    write_book(tmp_path, "x", "X", "2020", ["t"], ["x1"])
    info = SI.regenerate(tmp_path)
    assert info["seeded"] is True
    text = layout.index_md(tmp_path).read_text(encoding="utf-8")
    assert text.startswith("# SUMMARY")
    assert "Connections & contradictions across books" in text


def test_auto_markers_preserve_handwritten_section(tmp_path):
    write_book(tmp_path, "x", "X", "2020", ["t"], ["x1"])
    SI.regenerate(tmp_path)
    idx = layout.index_md(tmp_path)
    text = idx.read_text(encoding="utf-8")
    idx.write_text(
        text.replace("_(Add new connections", "MY HAND NOTE\n\n_(Add new connections"),
        encoding="utf-8",
    )

    write_book(tmp_path, "y", "Y", "2021", ["t"], ["y1"])
    SI.regenerate(tmp_path)
    new = idx.read_text(encoding="utf-8")
    assert "MY HAND NOTE" in new  # preserved (outside AUTO markers)
    assert "## Index — 2 books" in new  # auto block refreshed
    assert "- y1" in new


def test_is_up_to_date(tmp_path):
    write_book(tmp_path, "x", "X", "2020", ["t"], ["x1"])
    assert SI.is_up_to_date(tmp_path) is False  # file missing
    SI.regenerate(tmp_path)
    assert SI.is_up_to_date(tmp_path) is True
    write_book(tmp_path, "y", "Y", "2021", ["t"], ["y1"])
    assert SI.is_up_to_date(tmp_path) is False


def test_regenerate_with_no_books_is_tolerant(tmp_path):
    info = SI.regenerate(tmp_path)
    assert info["books"] == 0
    assert "0 books" in layout.index_md(tmp_path).read_text(encoding="utf-8")
