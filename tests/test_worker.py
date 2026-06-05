import argparse
import dataclasses
import json

from books_extract import worker
from books_extract.config import Settings


def fake_settings():
    args = argparse.Namespace(
        force=False, engine="pymupdf", fast=None, provider="claude-cli", model="sonnet",
        map_model=None, reduce_model=None, preset="general", prompt=None, schema=None,
        dry_run=False, only=None, verbose=None,
    )
    return Settings.resolve(args, env={})


def test_run_job_extracts_then_summarizes(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(
        worker._extract, "extract",
        lambda *a, **k: calls.append("extract") or {"engine": "pymupdf4llm", "n_chars": 5},
    )
    monkeypatch.setattr(
        worker._summarize, "summarize",
        lambda slug, inp, s, reporter=None: calls.append("summarize"),
    )
    events = []
    worker.run_job("x.pdf", tmp_path, "slug", "h", True, True, fake_settings(),
                   emit=lambda **e: events.append(e))

    assert calls == ["extract", "summarize"]
    phases = [e["phase"] for e in events]
    assert "extract" in phases
    assert "summarized" in phases


def test_run_job_passes_chapter_mode_to_extract(tmp_path, monkeypatch):
    captured = {}
    monkeypatch.setattr(
        worker._extract, "extract",
        lambda *a, **k: captured.update(k) or {"engine": "pymupdf4llm"},
    )
    monkeypatch.setattr(worker._summarize, "summarize", lambda *a, **k: None)
    worker.run_job("x.pdf", tmp_path, "slug", "h", True, False, fake_settings(),
                   emit=lambda **e: None)
    assert captured.get("chapter_mode") == "auto"


def test_run_job_summarize_only_skips_extract(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(worker._extract, "extract", lambda *a, **k: calls.append("extract"))
    monkeypatch.setattr(worker._summarize, "summarize", lambda *a, **k: calls.append("summarize"))
    worker.run_job("x.pdf", tmp_path, "slug", "h", False, True, fake_settings(), emit=lambda **e: None)
    assert calls == ["summarize"]


def test_main_roundtrips_settings_and_emits_done(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(worker._extract, "extract", lambda *a, **k: {"engine": "pymupdf4llm"})
    monkeypatch.setattr(worker._summarize, "summarize", lambda *a, **k: None)
    s = fake_settings()
    argv = [
        "x.pdf", "--input", str(tmp_path), "--slug", "slug", "--hash", "h",
        "--do-extract", "1", "--do-summarize", "1",
        "--settings", json.dumps(dataclasses.asdict(s)),
    ]
    rc = worker.main(argv)
    assert rc == 0
    out = capsys.readouterr().out
    assert '"phase": "done"' in out


def test_main_emits_error_on_failure(tmp_path, monkeypatch, capsys):
    def boom(*a, **k):
        raise RuntimeError("extract exploded")

    monkeypatch.setattr(worker._extract, "extract", boom)
    s = fake_settings()
    argv = [
        "x.pdf", "--input", str(tmp_path), "--slug", "slug", "--hash", "h",
        "--do-extract", "1", "--do-summarize", "0",
        "--settings", json.dumps(dataclasses.asdict(s)),
    ]
    rc = worker.main(argv)
    assert rc == 1
    assert "error" in capsys.readouterr().out
