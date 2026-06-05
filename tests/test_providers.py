from pathlib import Path

import pytest

from books_extract import providers


class FakeCompleted:
    def __init__(self, returncode=0, stdout=""):
        self.returncode = returncode
        self.stdout = stdout


@pytest.fixture
def which_ok(monkeypatch):
    monkeypatch.setattr(providers.shutil, "which", lambda name: "/usr/bin/" + name)


def test_call_claude_argv_and_result(monkeypatch, which_ok):
    captured = {}

    def fake_run(cmd, **kw):
        captured["cmd"] = cmd
        captured["input"] = kw.get("input")
        return FakeCompleted(0, "  CLAUDE RESULT  ")

    monkeypatch.setattr(providers.subprocess, "run", fake_run)
    out = providers.call_llm("INSTR", "CONTENT", "sonnet", "claude-cli")

    assert out == "CLAUDE RESULT"
    cmd = captured["cmd"]
    assert cmd[0] == "claude"
    assert "-p" in cmd
    assert cmd[cmd.index("--model") + 1] == "sonnet"
    assert cmd[cmd.index("--output-format") + 1] == "text"
    assert "--disallowed-tools" in cmd
    assert captured["input"] == "CONTENT"
    assert cmd[cmd.index("-p") + 1].startswith("INSTR")


def test_call_opencode_argv(monkeypatch, which_ok):
    captured = {}

    def fake_run(cmd, **kw):
        captured["cmd"] = cmd
        captured["input"] = kw.get("input")
        return FakeCompleted(0, "OC RESULT")

    monkeypatch.setattr(providers.subprocess, "run", fake_run)
    out = providers.call_llm("INSTR", "CONTENT", "openai/gpt-5.5", "opencode")

    assert out == "OC RESULT"
    cmd = captured["cmd"]
    assert cmd[0] == "opencode"
    assert cmd[1] == "run"
    assert cmd[cmd.index("-m") + 1] == "openai/gpt-5.5"
    assert "-f" in cmd
    # opencode passes content via file, so stdin is empty
    assert captured["input"] == ""


def test_call_codex_argv_and_reads_output_file(monkeypatch, which_ok):
    captured = {}

    def fake_run(cmd, **kw):
        captured["cmd"] = cmd
        captured["input"] = kw.get("input")
        out_path = cmd[cmd.index("-o") + 1]
        Path(out_path).write_text("CODEX RESULT", encoding="utf-8")
        return FakeCompleted(0, "")

    monkeypatch.setattr(providers.subprocess, "run", fake_run)
    out = providers.call_llm("INSTR", "CONTENT", "gpt-5.5", "codex-cli")

    assert out == "CODEX RESULT"
    cmd = captured["cmd"]
    assert cmd[0] == "codex"
    assert cmd[1] == "exec"
    assert "read-only" in cmd
    assert cmd[cmd.index("-m") + 1] == "gpt-5.5"
    assert captured["input"] == "CONTENT"


def test_output_only_suffix_is_appended(monkeypatch, which_ok):
    captured = {}
    monkeypatch.setattr(
        providers.subprocess, "run",
        lambda cmd, **kw: captured.update(cmd=cmd) or FakeCompleted(0, "x"),
    )
    providers.call_llm("DO THE THING", "c", "sonnet", "claude-cli")
    instr = captured["cmd"][captured["cmd"].index("-p") + 1]
    assert "DO THE THING" in instr
    assert "ONLY" in instr  # the _OUTPUT_ONLY guard


def test_unknown_provider_raises():
    with pytest.raises(providers.BooksExtractError):
        providers.call_llm("i", "c", "m", "bogus")


def test_missing_cli_raises(monkeypatch):
    monkeypatch.setattr(providers.shutil, "which", lambda name: None)
    with pytest.raises(providers.ProviderNotFound):
        providers.call_llm("i", "c", "sonnet", "claude-cli")


def test_nonzero_exit_raises(monkeypatch, which_ok):
    monkeypatch.setattr(providers.subprocess, "run", lambda cmd, **kw: FakeCompleted(1, ""))
    with pytest.raises(providers.BooksExtractError):
        providers.call_llm("i", "c", "sonnet", "claude-cli")
