"""Single source of truth for the output directory tree.

Everything is relative to the user's input folder — no hardcoded roots. The
output lives in ``{input}/books-extract/`` (the app's own name).

    {input}/books-extract/
    ├── <slug>/
    │   ├── contents/
    │   │   ├── figures/
    │   │   ├── content.md
    │   │   ├── meta.json
    │   │   ├── tables.json
    │   │   ├── chapters/          # per-chapter extracted TEXT (outline mode)
    │   │   ├── chapters.json      # ordered chapter manifest (outline mode)
    │   │   ├── .partials/
    │   │   └── .chapter-partials/
    │   ├── chapters/              # per-chapter SUMMARIES (outline mode)
    │   └── <slug>.md
    └── SUMMARY.md
"""

from __future__ import annotations

from pathlib import Path

ROOT_NAME = "books-extract"
INDEX_NAME = "SUMMARY.md"


def output_root(input_dir: str | Path) -> Path:
    return Path(input_dir) / ROOT_NAME


def book_dir(input_dir: str | Path, slug: str) -> Path:
    return output_root(input_dir) / slug


def contents_dir(input_dir: str | Path, slug: str) -> Path:
    return book_dir(input_dir, slug) / "contents"


def figures_dir(input_dir: str | Path, slug: str) -> Path:
    return contents_dir(input_dir, slug) / "figures"


def content_md(input_dir: str | Path, slug: str) -> Path:
    return contents_dir(input_dir, slug) / "content.md"


def meta_json(input_dir: str | Path, slug: str) -> Path:
    return contents_dir(input_dir, slug) / "meta.json"


def tables_json(input_dir: str | Path, slug: str) -> Path:
    return contents_dir(input_dir, slug) / "tables.json"


def partials_dir(input_dir: str | Path, slug: str) -> Path:
    return contents_dir(input_dir, slug) / ".partials"


def status_file(input_dir: str | Path, slug: str) -> Path:
    return contents_dir(input_dir, slug) / ".status"


# Outline (chapter) mode -----------------------------------------------------
# Two distinct per-chapter trees, mirroring content.md (text) ↔ <slug>.md (summary):
#   contents/chapters/  holds extracted chapter TEXT;
#   <slug>/chapters/    holds chapter SUMMARIES.
def chapters_dir(input_dir: str | Path, slug: str) -> Path:
    return contents_dir(input_dir, slug) / "chapters"


def chapter_md(input_dir: str | Path, slug: str, name: str) -> Path:
    return chapters_dir(input_dir, slug) / f"{name}.md"


def chapters_json(input_dir: str | Path, slug: str) -> Path:
    return contents_dir(input_dir, slug) / "chapters.json"


def chapter_partials_dir(input_dir: str | Path, slug: str) -> Path:
    return contents_dir(input_dir, slug) / ".chapter-partials"


def chapter_summaries_dir(input_dir: str | Path, slug: str) -> Path:
    return book_dir(input_dir, slug) / "chapters"


def chapter_summary_md(input_dir: str | Path, slug: str, name: str) -> Path:
    return chapter_summaries_dir(input_dir, slug) / f"{name}.md"


def summary_md(input_dir: str | Path, slug: str) -> Path:
    return book_dir(input_dir, slug) / f"{slug}.md"


def index_md(input_dir: str | Path) -> Path:
    return output_root(input_dir) / INDEX_NAME
