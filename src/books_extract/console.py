"""Terminal output: status table, progress bars, and gated step logs (rich).

The parent process is the SOLE writer to the terminal. Worker subprocesses report
progress as JSON phase-events on their stdout, which the orchestrator turns into
``ProgressUI.event(**event)`` calls. Worker diagnostics go to stderr and are only
shown under ``--verbose``.
"""

from __future__ import annotations

from rich.console import Console
from rich.progress import (
    BarColumn,
    MofNCompleteColumn,
    Progress,
    SpinnerColumn,
    TextColumn,
    TimeElapsedColumn,
)
from rich.table import Table

_out = Console()
_err = Console(stderr=True)


def info(msg: str) -> None:
    _out.print(msg)


def warn(msg: str) -> None:
    _err.print(f"[yellow]warn[/yellow] {msg}")


def note(msg: str) -> None:
    _out.print(f"[dim]· {msg}[/dim]")


_STATUS_STYLE = {
    "new": "green",
    "changed": "yellow",
    "done": "dim",
    "partial": "cyan",
    "scanned": "red",
}


def render_status_table(input_dir, jobs) -> None:
    table = Table(title=f"books-extract — {input_dir}")
    table.add_column("Book (slug)", overflow="fold")
    table.add_column("Hash")
    table.add_column("Status")
    table.add_column("Action")
    for j in jobs:
        style = _STATUS_STYLE.get(j.decision.status, "")
        short = (j.file_hash[:8] if j.file_hash else "—")
        table.add_row(j.slug, short, f"[{style}]{j.decision.status}[/{style}]" if style else j.decision.status, j.decision.action)
    _out.print(table)

    n_proc = sum(1 for j in jobs if j.decision.process)
    n_done = sum(1 for j in jobs if j.decision.status == "done" and not j.decision.process)
    n_scan = sum(1 for j in jobs if j.decision.status == "scanned")
    _out.print(
        f"[bold]{len(jobs)}[/bold] books · [bold]{n_proc}[/bold] to process · "
        f"{n_done} done · {n_scan} scanned"
    )


def done_line(done: int, failed: int) -> None:
    msg = f"Done: [green]{done}[/green] processed"
    if failed:
        msg += f", [red]{failed}[/red] failed"
    _out.print(msg)


def _describe(event: dict) -> str | None:
    phase = event.get("phase")
    if phase == "extract":
        eng = event.get("engine", "")
        pages = event.get("pages")
        if pages:
            return f"extracting with {eng} ({pages} pages, this can take a few min)"
        return f"extracting with {eng}"
    if phase == "extracted":
        return "extracted"
    if phase == "chapters":
        return f"detected {event.get('n')} chapters"
    if phase == "summarize":
        mode = event.get("mode")
        if mode == "single":
            return "summarizing"
        if mode == "map":
            return f"summarizing (map {event.get('i')}/{event.get('n')})"
        if mode == "chapter":
            title = event.get("title", "")
            return f"summarizing (chapter {event.get('i')}/{event.get('n')}: {title})"
        if mode == "reduce":
            return "summarizing (reduce)"
        if mode == "merge":
            return "summarizing (merge)"
    if phase == "summarized":
        return "writing summary"
    return None


class ProgressUI:
    """Single-line rich progress: spinner + current book/phase + N/total + elapsed time."""

    def __init__(self, total: int, verbose: bool):
        self.total = total
        self.verbose = verbose
        self._slug = ""
        self._p = Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            MofNCompleteColumn(),
            TimeElapsedColumn(),
            console=_out,
            transient=False,
        )
        self._task = None

    def __enter__(self):
        self._p.start()
        self._task = self._p.add_task("starting", total=self.total)
        return self

    def __exit__(self, *exc):
        self._p.stop()
        return False

    def start(self, slug: str) -> None:
        self._slug = slug
        self._p.update(self._task, description=f"{slug} · starting")

    def event(self, **event) -> None:
        if event.get("phase") == "warn":
            if self.verbose:
                for issue in event.get("issues", []):
                    warn(f"{self._slug}: schema — {issue}")
            return
        desc = _describe(event)
        if desc:
            self._p.update(self._task, description=f"{self._slug} · {desc}")

    def advance(self) -> None:
        self._p.advance(self._task)
