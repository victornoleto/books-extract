from books_extract import outline as O
from books_extract.outline import build_outline_from_toc


# A small but representative Kaufman-shaped outline: front matter, three chapters,
# one appendix, and back matter (bibliography + index). Level-2 entries must be
# ignored. Pages are 1-based, exactly like fitz get_toc(simple=True).
KAUFMAN_LIKE = [
    (1, "Trading Systems and Methods", 3),
    (1, "Contents", 9),
    (1, "Preface to the Fifth Edition", 17),
    (1, "CHAPTER 1 Introduction", 21),
    (2, "THE EXPANDING ROLE OF TECHNICAL ANALYSIS", 21),  # ignored (level 2)
    (2, "RANDOM WALK", 26),  # ignored
    (1, "CHAPTER 2 Basic Concepts and Calculations", 45),
    (1, "CHAPTER 3 Charting", 99),
    (1, "APPENDIX 1 Statistical Tables", 1167),
    (1, "Bibliography", 1195),
    (1, "Index", 1213),
]
PAGE_COUNT = 1232


def test_empty_toc_is_unusable():
    o = build_outline_from_toc([], 100)
    assert o.usable is False
    assert o.segments == ()
    assert o.n_chapters == 0
    assert "outline" in o.reason.lower()


def test_kaufman_like_outline_is_usable_with_right_chapter_count():
    o = build_outline_from_toc(KAUFMAN_LIKE, PAGE_COUNT)
    assert o.usable is True
    assert o.n_chapters == 3  # CHAPTER 1..3 (appendix is not a chapter)
    assert o.page_count == PAGE_COUNT


def test_segments_tile_the_book_with_no_gaps():
    o = build_outline_from_toc(KAUFMAN_LIKE, PAGE_COUNT)
    segs = o.segments
    # Front matter is merged into one leading segment starting at page 1.
    assert segs[0].kind == "front"
    assert segs[0].start_page == 1
    # Contiguous tiling: each segment starts right after the previous ends.
    for prev, nxt in zip(segs, segs[1:]):
        assert nxt.start_page == prev.end_page + 1
    # Coverage runs to the last page.
    assert segs[-1].end_page == PAGE_COUNT


def test_chapter_page_ranges_match_the_outline():
    o = build_outline_from_toc(KAUFMAN_LIKE, PAGE_COUNT)
    by_slug = {s.slug: s for s in o.segments}
    assert (by_slug["01-introduction"].start_page, by_slug["01-introduction"].end_page) == (21, 44)
    assert by_slug["02-basic-concepts-and-calculations"].start_page == 45
    assert by_slug["02-basic-concepts-and-calculations"].end_page == 98
    assert by_slug["03-charting"].start_page == 99


def test_kinds_and_ordering():
    o = build_outline_from_toc(KAUFMAN_LIKE, PAGE_COUNT)
    kinds = [s.kind for s in o.segments]
    # front, three chapters, one appendix, merged back matter
    assert kinds == ["front", "chapter", "chapter", "chapter", "appendix", "back"]
    indices = [s.index for s in o.segments]
    assert indices == [0, 1, 2, 3, 4, 5]


def test_slugs_are_unique_and_zero_padded():
    o = build_outline_from_toc(KAUFMAN_LIKE, PAGE_COUNT)
    slugs = [s.slug for s in o.segments]
    assert slugs[0] == "00-front-matter"
    assert slugs[-1] == "05-back-matter"
    assert "04-statistical-tables" in slugs  # appendix enumerator stripped
    assert len(set(slugs)) == len(slugs)


def test_appendix_classified_as_appendix_not_chapter():
    o = build_outline_from_toc(KAUFMAN_LIKE, PAGE_COUNT)
    app = next(s for s in o.segments if s.slug == "04-statistical-tables")
    assert app.kind == "appendix"


def test_too_few_chapters_is_unusable():
    toc = [
        (1, "Cover", 1),
        (1, "CHAPTER 1 Only One", 2),
    ]
    o = build_outline_from_toc(toc, 50)
    assert o.usable is False
    assert "chapter" in o.reason.lower()


def test_low_coverage_is_unusable():
    # Real-sized chapters, but a trailing bookmark truncates the body to a tiny
    # fraction of a long book -> the outline doesn't represent the whole book.
    toc = [
        (1, "CHAPTER 1 A", 1),
        (1, "CHAPTER 2 B", 10),
        (1, "CHAPTER 3 C", 20),
        (1, "Index", 30),
    ]
    o = build_outline_from_toc(toc, 1000)
    assert o.usable is False
    assert "coverage" in o.reason.lower()


def test_clustered_tiny_chapters_unusable():
    # Bookmarks crammed onto consecutive pages: median chapter length < 2 pages.
    toc = [
        (1, "CHAPTER 1 A", 1),
        (1, "CHAPTER 2 B", 2),
        (1, "CHAPTER 3 C", 3),
    ]
    o = build_outline_from_toc(toc, 1000)
    assert o.usable is False


def test_full_24_chapter_book_is_usable():
    # Synthesize 24 chapters, 50 pages apart, to exercise the count/coverage path.
    toc = [(1, "Preface", 5)]
    toc += [(1, f"CHAPTER {i} Topic {i}", 21 + (i - 1) * 50) for i in range(1, 25)]
    page_count = 21 + 24 * 50
    o = build_outline_from_toc(toc, page_count)
    assert o.usable is True
    assert o.n_chapters == 24
    chapter_slugs = [s.slug for s in o.segments if s.kind == "chapter"]
    assert chapter_slugs[0] == "01-topic-1"
    assert len(chapter_slugs) == 24


def test_dedupes_entries_sharing_a_start_page():
    toc = [
        (1, "CHAPTER 1 A", 10),
        (1, "CHAPTER 1 A (dup bookmark)", 10),  # same page -> dropped
        (1, "CHAPTER 2 B", 20),
        (1, "CHAPTER 3 C", 30),
    ]
    o = build_outline_from_toc(toc, 40)
    starts = [s.start_page for s in o.segments if s.kind == "chapter"]
    assert starts == [10, 20, 30]


def test_build_outline_reads_toc_via_fitz(monkeypatch):
    # build_outline delegates to read_toc + page count, then the pure builder.
    monkeypatch.setattr(O, "read_toc", lambda pdf: KAUFMAN_LIKE)
    monkeypatch.setattr(O, "_page_count", lambda pdf: PAGE_COUNT)
    o = O.build_outline("/fake.pdf")
    assert o.usable is True
    assert o.n_chapters == 3
