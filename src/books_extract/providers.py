"""LLM providers, called as headless agent CLIs — no API key in code.

Each provider authenticates through its own existing login:
  - opencode    -> `opencode run -m <provider/model>`
  - claude-cli  -> `claude -p ... --model <model>`
  - codex-cli   -> `codex exec ... -m <model>`

The agent CLIs write progress to stderr; we let it inherit the parent's stderr
so it streams live. The orchestrator decides whether that stderr is visible by
controlling the worker subprocess's stderr (silenced unless --verbose).
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from books_extract.errors import BooksExtractError, ProviderNotFound

_OUTPUT_ONLY = (
    "\n\nIMPORTANT: respond ONLY with the final markdown document. "
    "Do NOT use any tools, do NOT write files, do NOT include any preamble "
    "or commentary — just the markdown."
)

# Claude tools to disable so `claude -p` only prints text (does not try to Write).
_CLAUDE_NO_TOOLS = "Write Edit Read Bash Glob Grep Task WebFetch WebSearch NotebookEdit TodoWrite"


def _run_streaming(cmd: list[str], stdin: str, *, want_stdout: bool) -> str:
    """Run ``cmd`` with stderr inherited (live progress). Return stdout if asked."""
    proc = subprocess.run(
        cmd,
        input=stdin,
        text=True,
        stdout=(subprocess.PIPE if want_stdout else subprocess.DEVNULL),
        stderr=None,  # inherit -> live progress; the worker's stderr is gated by --verbose
    )
    if proc.returncode != 0:
        raise BooksExtractError(f"{cmd[0]} failed (exit code {proc.returncode}); see output above.")
    return proc.stdout or ""


def _require(binary: str) -> None:
    if shutil.which(binary) is None:
        raise ProviderNotFound(
            f"'{binary}' CLI not found on PATH. Install it and complete its login first."
        )


def _call_codex(instruction: str, content: str, model: str) -> str:
    """`codex exec` with a read-only sandbox so it only generates text."""
    _require("codex")
    fd, out_file = tempfile.mkstemp(suffix=".md")
    os.close(fd)
    try:
        cmd = [
            "codex", "exec", "--skip-git-repo-check", "--ephemeral",
            "--sandbox", "read-only", "--color", "never",
            "-m", model, "-o", out_file,
            instruction + _OUTPUT_ONLY,
        ]
        _run_streaming(cmd, content, want_stdout=False)
        return Path(out_file).read_text(encoding="utf-8").strip()
    finally:
        try:
            os.unlink(out_file)
        except OSError:
            pass


def _call_claude(instruction: str, content: str, model: str) -> str:
    """`claude -p` with tools disabled so it only prints the markdown (result on stdout)."""
    _require("claude")
    cmd = [
        "claude", "-p", instruction + _OUTPUT_ONLY, "--model", model,
        "--output-format", "text", "--disallowed-tools", _CLAUDE_NO_TOOLS,
    ]
    return _run_streaming(cmd, content, want_stdout=True).strip()


def _call_opencode(instruction: str, content: str, model: str) -> str:
    """`opencode run -m <provider/model>`; content attached via -f, result on stdout."""
    _require("opencode")
    fd, in_file = tempfile.mkstemp(suffix=".md")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(content)
    try:
        cmd = [
            "opencode", "run", "-m", model, "--format", "default",
            "-f", in_file, instruction + _OUTPUT_ONLY,
        ]
        return _run_streaming(cmd, "", want_stdout=True).strip()
    finally:
        try:
            os.unlink(in_file)
        except OSError:
            pass


PROVIDERS = {
    "opencode": _call_opencode,
    "claude-cli": _call_claude,
    "codex-cli": _call_codex,
}


def call_llm(instruction: str, content: str, model: str, provider: str) -> str:
    fn = PROVIDERS.get(provider)
    if fn is None:
        raise BooksExtractError(
            f"unknown provider {provider!r}; options: {', '.join(PROVIDERS)}."
        )
    return fn(instruction, content, model)
