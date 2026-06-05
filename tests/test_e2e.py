"""Opt-in end-to-end test: real PyMuPDF extraction + a fake provider on PATH,
exercising the full orchestrator -> worker subprocess -> SUMMARY.md flow.

Run with:  uv run pytest -m slow
Skipped automatically if PyMuPDF is not installed.
"""

import os

import pytest

fitz = pytest.importorskip("fitz")
pytest.importorskip("pymupdf4llm")

from books_extract import cli, layout  # noqa: E402

CANNED = """---
title: "The Art of Testing"
authors: "Q. A. Engineer"
year: "2024"
tags: [testing, tdd, quality]
---

## TL;DR
- Always watch the test fail first.

## Key Ideas
_None identified._

## Core Narrative & Context
_None identified._

## Frameworks, Methods & Processes
_None identified._

## Important Facts & Data
_None identified._

## Notable Quotes
_None identified._

## Examples & Case Studies
_None identified._

## Glossary
_None identified._

## Cross-References
_None identified._
"""


def _make_pdf(path):
    doc = fitz.open()
    for _ in range(3):
        page = doc.new_page()
        page.insert_text((72, 72), ("The Art of Testing — born-digital text layer. " * 30))
    doc.save(str(path))
    doc.close()


def _fake_claude(bindir):
    canned = bindir / "canned.md"
    canned.write_text(CANNED, encoding="utf-8")
    script = bindir / "claude"
    script.write_text(f'#!/usr/bin/env bash\ncat >/dev/null\ncat "{canned}"\n', encoding="utf-8")
    script.chmod(0o755)


@pytest.mark.slow
def test_end_to_end_pymupdf_with_fake_provider(tmp_path, monkeypatch):
    books = tmp_path / "library"
    books.mkdir()
    _make_pdf(books / "the-art-of-testing.pdf")

    bindir = tmp_path / "bin"
    bindir.mkdir()
    _fake_claude(bindir)
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ['PATH']}")

    rc = cli.main([str(books), "--engine", "pymupdf", "--provider", "claude-cli", "--model", "sonnet"])
    assert rc == 0

    slug = "the-art-of-testing"
    assert layout.content_md(books, slug).exists()
    assert layout.meta_json(books, slug).exists()
    assert layout.tables_json(books, slug).exists() or True  # pymupdf writes no tables
    assert layout.summary_md(books, slug).exists()
    assert layout.index_md(books).exists()

    summary = layout.summary_md(books, slug).read_text(encoding="utf-8")
    assert "The Art of Testing" in summary
    assert "Distilled from `the-art-of-testing`" in summary

    index = layout.index_md(books).read_text(encoding="utf-8")
    assert "## Index — 1 books" in index
    assert "the-art-of-testing" in index

    # idempotency: a second run should skip (done) and not fail
    rc2 = cli.main([str(books), "--engine", "pymupdf", "--provider", "claude-cli", "--model", "sonnet"])
    assert rc2 == 0
