"""Scan a folder, decide per-book status, run workers, refresh SUMMARY.md."""

from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path
from typing import NamedTuple

from books_extract import console, summary_index
from books_extract.hashing import sha256_of
from books_extract.pdfprobe import is_scanned
from books_extract.slugs import assign_unique_slugs
from books_extract.status import Decision, decide, quick_done


class Job(NamedTuple):
    pdf: Path
    slug: str
    file_hash: str
    decision: Decision


def _scan(path) -> tuple[Path, list[Path]]:
    path = Path(path)
    if path.is_file():
        return path.parent, [path]
    return path, sorted(path.glob("*.pdf"))


def plan_run(path, settings) -> tuple[Path, list[Job]]:
    input_dir, pdfs = _scan(path)
    slugs = assign_unique_slugs([p.stem for p in pdfs])
    jobs: list[Job] = []
    for pdf, slug in zip(pdfs, slugs):
        file_hash = sha256_of(pdf)
        done = quick_done(input_dir, slug, file_hash)
        scanned = False
        if not (done and not settings.force):
            scanned = is_scanned(pdf, settings.scan_min_chars_per_page)
        d = decide(input_dir, slug, file_hash, scanned=scanned, force=settings.force)
        if settings.only and slug not in settings.only and d.process:
            d = Decision(d.status, "skip (--only)", False, False, False)
        jobs.append(Job(pdf, slug, file_hash, d))
    return input_dir, jobs


def _build_argv(job: Job, input_dir, settings) -> list[str]:
    return [
        sys.executable, "-m", "books_extract.worker", str(job.pdf),
        "--input", str(input_dir),
        "--slug", job.slug,
        "--hash", job.file_hash,
        "--do-extract", "1" if job.decision.do_extract else "0",
        "--do-summarize", "1" if job.decision.do_summarize else "0",
        "--settings", json.dumps(asdict(settings)),
    ]


def _run_worker(job: Job, input_dir, settings, ui) -> bool:
    """Spawn the worker subprocess, forwarding its phase-events to the progress UI."""
    argv = _build_argv(job, input_dir, settings)
    proc = subprocess.Popen(
        argv,
        stdout=subprocess.PIPE,
        stderr=(None if settings.verbose else subprocess.DEVNULL),
        text=True,
    )
    ok = True
    for line in proc.stdout:
        line = line.strip()
        if not line:
            continue
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if event.get("phase") == "error":
            ok = False
            console.warn(f"{job.slug}: {event.get('error', 'failed')}")
        ui.event(**event)
    proc.wait()
    return ok and proc.returncode == 0


def run(path, settings, *, runner=_run_worker) -> int:
    input_dir, jobs = plan_run(path, settings)
    console.render_status_table(input_dir, jobs)
    if settings.dry_run:
        return 0

    pending = [j for j in jobs if j.decision.process]
    failed = 0
    if pending:
        if settings.engine == "docling" and any(j.decision.do_extract for j in pending):
            console.note(
                "Docling extracts with ML models per page — large books can take a few minutes "
                "on CPU. Use --engine pymupdf for speed, --fast to skip formula enrichment, or "
                "--verbose to watch live engine logs."
            )
        with console.ProgressUI(len(pending), settings.verbose) as ui:
            for job in pending:
                ui.start(job.slug)
                try:
                    ok = runner(job, input_dir, settings, ui)
                except Exception as e:  # noqa: BLE001
                    console.warn(f"{job.slug}: {e}")
                    ok = False
                if not ok:
                    failed += 1
                ui.advance()

    try:
        summary_index.regenerate(input_dir)
    except Exception as e:  # noqa: BLE001
        console.warn(f"SUMMARY.md regeneration failed: {e}")

    console.done_line(len(pending) - failed, failed)
    return 1 if failed else 0
