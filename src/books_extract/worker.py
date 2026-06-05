"""Single-book worker, run as a child process for memory isolation.

Docling reloads 1-2 GB of models per book; running each book in its own process
hands that memory back to the OS between books, preventing OOM on large batches.

The worker emits progress as JSON phase-events on stdout (one per line), which the
orchestrator parses to drive the progress bars. Human-readable diagnostics from
the engines/agents go to stderr (shown only under --verbose).

    python -m books_extract.worker <pdf> --input DIR --slug S --hash H \
        --do-extract 1 --do-summarize 1 --settings '<json>'
"""

from __future__ import annotations

import argparse
import json
import sys

from books_extract import extract as _extract
from books_extract import pdfprobe as _pdfprobe
from books_extract import summarize as _summarize
from books_extract.config import Settings


def run_job(pdf, input_dir, slug, file_hash, do_extract, do_summarize, settings, *, emit) -> None:
    if do_extract:
        emit(phase="extract", engine=settings.engine, pages=_pdfprobe.page_count(pdf))
        meta = _extract.extract(
            pdf, input_dir, slug, file_hash, engine=settings.engine, fast=settings.fast,
            chapter_mode=settings.chapter_mode,
        )
        if (meta or {}).get("chapters"):
            emit(phase="chapters", n=meta["chapters"])
        emit(phase="extracted", engine=(meta or {}).get("engine"))
    if do_summarize:
        _summarize.summarize(slug, input_dir, settings, reporter=emit)
        emit(phase="summarized", slug=slug)


def _settings_from_json(raw: str) -> Settings:
    data = json.loads(raw)
    data["only"] = tuple(data.get("only") or ())
    return Settings(**data)


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="books_extract.worker")
    ap.add_argument("pdf")
    ap.add_argument("--input", required=True)
    ap.add_argument("--slug", required=True)
    ap.add_argument("--hash", required=True)
    ap.add_argument("--do-extract", dest="do_extract", default="1")
    ap.add_argument("--do-summarize", dest="do_summarize", default="1")
    ap.add_argument("--settings", required=True)
    return ap


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    settings = _settings_from_json(args.settings)

    def emit(**event):
        sys.stdout.write(json.dumps(event) + "\n")
        sys.stdout.flush()

    try:
        run_job(
            args.pdf, args.input, args.slug, args.hash,
            args.do_extract == "1", args.do_summarize == "1", settings, emit=emit,
        )
    except Exception as e:  # noqa: BLE001
        emit(phase="error", error=str(e))
        return 1
    emit(phase="done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
