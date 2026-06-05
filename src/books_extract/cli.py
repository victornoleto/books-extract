"""Command-line entry point for books-extract."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from books_extract import orchestrator
from books_extract.config import Settings, load_dotenv
from books_extract.errors import ConfigError


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="books-extract",
        description=(
            "Extract and distill knowledge from a folder of PDF books into "
            "AI-optimized markdown. Output is written under <input>/books-extract/."
        ),
    )
    p.add_argument("path", help="A folder of PDFs, or a single .pdf file.")
    p.add_argument("--force", action="store_true",
                   help="Reprocess everything, ignoring the dedup hash.")
    p.add_argument("--engine", choices=["docling", "pymupdf"], default=None,
                   help="Extraction engine (default: docling, with pymupdf fallback).")
    p.add_argument("--fast", action="store_true", default=None,
                   help="Docling only: skip formula enrichment for a faster run.")
    p.add_argument("--provider", choices=["opencode", "claude-cli", "codex-cli"], default=None,
                   help="Summarization agent CLI (default: opencode).")
    p.add_argument("--model", default=None, help="Model for both map and reduce steps.")
    p.add_argument("--map-model", default=None, help="Override the map-step model.")
    p.add_argument("--reduce-model", default=None, help="Override the reduce/single-pass model.")
    p.add_argument("--preset", choices=["general", "technical"], default=None,
                   help="Built-in prompt + schema (default: general).")
    p.add_argument("--prompt", default=None, help="Path to a custom prompt file (overrides --preset).")
    p.add_argument("--schema", choices=["general", "technical", "none"], default=None,
                   help="Validation rules for a custom --prompt (default: frontmatter only).")
    p.add_argument("--lang", default=None,
                   help="Output language of the summary as a BCP 47 tag or name "
                        "(e.g. en, pt-BR, es, fr). Headings/keys stay English. Default: en.")
    p.add_argument("--chapter-mode", choices=["auto", "on", "off"], default=None,
                   help="Outline-driven per-chapter summarization (default: auto — use the "
                        "PDF's embedded outline when usable, else fall back to map-reduce).")
    p.add_argument("--chapter-model", default=None,
                   help="Override the per-chapter summary model (default: the map model).")
    p.add_argument("--spine-max-chars", type=int, default=None,
                   help="Max size of the running cross-chapter 'spine' carried between chapters.")
    p.add_argument("--dry-run", action="store_true", help="Print the status table and exit.")
    p.add_argument("--only", default=None,
                   help="Comma-separated slugs to process (others are still scanned/indexed).")
    p.add_argument("--verbose", action="store_true", default=None,
                   help="Show per-step logs (engine/agent output) under the progress bars.")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    path = Path(args.path)
    if not path.exists():
        print(f"[error] path not found: {path}", file=sys.stderr)
        return 2

    input_dir = path.parent if path.is_file() else path
    load_dotenv([input_dir, Path.cwd()])

    try:
        settings = Settings.resolve(args)
    except ConfigError as e:
        print(f"[config] {e}", file=sys.stderr)
        return 2

    return orchestrator.run(str(path), settings)


if __name__ == "__main__":
    raise SystemExit(main())
