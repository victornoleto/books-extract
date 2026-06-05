import json

from books_extract import layout
from books_extract.status import decide, quick_done


def seed_meta(tmp, slug, h):
    mp = layout.meta_json(tmp, slug)
    mp.parent.mkdir(parents=True, exist_ok=True)
    mp.write_text(json.dumps({"slug": slug, "hash": h}), encoding="utf-8")


def seed_summary(tmp, slug):
    sp = layout.summary_md(tmp, slug)
    sp.parent.mkdir(parents=True, exist_ok=True)
    sp.write_text("# summary", encoding="utf-8")


def test_new_when_no_meta(tmp_path):
    d = decide(tmp_path, "b", "h1")
    assert d.status == "new"
    assert d.do_extract and d.do_summarize and d.process


def test_done_when_hash_matches_and_summary_exists(tmp_path):
    seed_meta(tmp_path, "b", "h1")
    seed_summary(tmp_path, "b")
    d = decide(tmp_path, "b", "h1")
    assert d.status == "done"
    assert d.action == "skip"
    assert not d.process


def test_partial_when_extracted_but_not_summarized(tmp_path):
    seed_meta(tmp_path, "b", "h1")
    d = decide(tmp_path, "b", "h1")
    assert d.status == "partial"
    assert d.action == "summarize"
    assert d.do_summarize and not d.do_extract


def test_changed_when_hash_differs(tmp_path):
    seed_meta(tmp_path, "b", "OLD")
    seed_summary(tmp_path, "b")
    d = decide(tmp_path, "b", "NEW")
    assert d.status == "changed"
    assert d.do_extract and d.do_summarize


def test_force_reprocesses_done(tmp_path):
    seed_meta(tmp_path, "b", "h1")
    seed_summary(tmp_path, "b")
    d = decide(tmp_path, "b", "h1", force=True)
    assert d.do_extract and d.do_summarize and d.process


def test_scanned_skips_even_with_force(tmp_path):
    d = decide(tmp_path, "b", "h1", scanned=True, force=True)
    assert d.status == "scanned"
    assert "image-only" in d.action
    assert not d.process


def test_corrupt_meta_treated_as_new(tmp_path):
    mp = layout.meta_json(tmp_path, "b")
    mp.parent.mkdir(parents=True, exist_ok=True)
    mp.write_text("{not valid json", encoding="utf-8")
    d = decide(tmp_path, "b", "h1")
    assert d.status == "new"


def test_quick_done(tmp_path):
    seed_meta(tmp_path, "b", "h1")
    seed_summary(tmp_path, "b")
    assert quick_done(tmp_path, "b", "h1") is True
    assert quick_done(tmp_path, "b", "OTHER") is False  # hash mismatch
    assert quick_done(tmp_path, "missing", "h1") is False
