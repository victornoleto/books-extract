from books_extract import pdfprobe
from books_extract.pdfprobe import _sample_indices


# --- pure sampling logic ---------------------------------------------------

def test_sample_indices_small_doc_returns_all():
    assert _sample_indices(3, 10) == [0, 1, 2]


def test_sample_indices_single_page():
    assert _sample_indices(1, 10) == [0]


def test_sample_indices_zero_pages():
    assert _sample_indices(0, 10) == []


def test_sample_indices_spans_first_and_last():
    idx = _sample_indices(100, 10)
    assert idx[0] == 0
    assert idx[-1] == 99
    assert len(idx) == 10


def test_sample_indices_evenly_spaced_when_equal():
    assert _sample_indices(10, 10) == list(range(10))


# --- is_scanned decision (probe monkeypatched) -----------------------------

def test_is_scanned_true_for_low_text(monkeypatch):
    monkeypatch.setattr(pdfprobe, "text_chars_per_page", lambda p, **k: 0.0)
    assert pdfprobe.is_scanned("x.pdf") is True


def test_is_scanned_false_for_rich_text(monkeypatch):
    monkeypatch.setattr(pdfprobe, "text_chars_per_page", lambda p, **k: 800.0)
    assert pdfprobe.is_scanned("x.pdf") is False


def test_is_scanned_threshold_is_strict(monkeypatch):
    # exactly at threshold is NOT scanned (strict <)
    monkeypatch.setattr(pdfprobe, "text_chars_per_page", lambda p, **k: 100.0)
    assert pdfprobe.is_scanned("x.pdf", min_chars_per_page=100) is False


def test_is_scanned_true_on_error(monkeypatch):
    def boom(p, **k):
        raise RuntimeError("broken/encrypted pdf")

    monkeypatch.setattr(pdfprobe, "text_chars_per_page", boom)
    assert pdfprobe.is_scanned("x.pdf") is True
