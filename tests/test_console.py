from pathlib import Path

from books_extract import console
from books_extract.orchestrator import Job
from books_extract.status import Decision


def test_render_status_table_runs(capsys):
    jobs = [
        Job(Path("/x/a.pdf"), "a", "abcd1234" * 8, Decision("new", "extract + summarize", True, True, True)),
        Job(Path("/x/b.pdf"), "b", "ffff0000" * 8, Decision("scanned", "skip (image-only PDF)", False, False, False)),
    ]
    console.render_status_table(Path("/x"), jobs)
    out = capsys.readouterr().out
    assert "a" in out
    assert "scanned" in out


def test_progress_ui_lifecycle_no_error():
    with console.ProgressUI(2, verbose=False) as ui:
        ui.start("a")
        ui.event(phase="extract", engine="docling")
        ui.advance()
        ui.start("b")
        ui.event(phase="summarize", mode="map", i=1, n=3)
        ui.advance()


def test_done_line(capsys):
    console.done_line(3, 1)
    out = capsys.readouterr().out
    assert "3" in out
    assert "1" in out


def test_describe_chapter_progress():
    desc = console._describe(
        {"phase": "summarize", "mode": "chapter", "i": 2, "n": 24, "title": "Charting"}
    )
    assert desc is not None
    assert "chapter" in desc.lower()
    assert "2/24" in desc


def test_describe_chapters_detected_phase():
    desc = console._describe({"phase": "chapters", "n": 24})
    assert desc is not None
    assert "24" in desc


def test_progress_ui_accepts_chapter_events():
    with console.ProgressUI(1, verbose=False) as ui:
        ui.start("bk")
        ui.event(phase="chapters", n=24)
        ui.event(phase="summarize", mode="chapter", i=1, n=24, title="Introduction")
        ui.advance()
