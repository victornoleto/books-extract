from books_extract.summarize import _split_by_paragraph, _split_chunks


def test_small_doc_is_one_chunk_and_reconstructs():
    text = "# A\nshort\n\n## B\nalso short"
    chunks = _split_chunks(text, 1000)
    assert chunks == [text]


def test_heading_split_separates_sections():
    text = "# A\n" + "x" * 100 + "\n\n## B\n" + "y" * 100
    chunks = _split_chunks(text, 150)
    assert len(chunks) == 2


def test_heading_split_loses_no_content():
    # sections each under max -> packed by heading, reconstructed exactly
    text = "# A\n" + "x" * 100 + "\n\n## B\n" + "y" * 100 + "\n\n## C\n" + "z" * 100
    chunks = _split_chunks(text, 250)
    assert "".join(chunks) == text
    assert len(chunks) == 2


def test_oversized_section_falls_back_to_paragraph_split():
    text = "# Big\n" + "p1 " * 50 + "\n\n" + "p2 " * 50
    chunks = _split_chunks(text, 120)
    assert len(chunks) >= 2


def test_split_by_paragraph_packs_under_max():
    text = "\n\n".join("z" * 40 for _ in range(5))
    chunks = _split_by_paragraph(text, 100)
    assert len(chunks) == 3
