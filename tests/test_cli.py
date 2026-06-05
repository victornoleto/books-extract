import os

from books_extract import cli


def test_parser_parses_core_flags():
    args = cli.build_parser().parse_args(
        ["/x", "--provider", "claude-cli", "--engine", "pymupdf", "--dry-run",
         "--force", "--only", "a,b", "--fast", "--verbose", "--preset", "technical",
         "--lang", "pt-BR"]
    )
    assert args.path == "/x"
    assert args.provider == "claude-cli"
    assert args.engine == "pymupdf"
    assert args.dry_run is True
    assert args.force is True
    assert args.only == "a,b"
    assert args.fast is True
    assert args.verbose is True
    assert args.preset == "technical"
    assert args.lang == "pt-BR"


def test_env_backed_flags_default_to_none():
    args = cli.build_parser().parse_args(["/x"])
    assert args.provider is None
    assert args.engine is None
    assert args.fast is None
    assert args.verbose is None
    assert args.force is False
    assert args.dry_run is False


def test_parser_parses_chapter_flags():
    args = cli.build_parser().parse_args(
        ["/x", "--chapter-mode", "on", "--chapter-model", "opus", "--spine-max-chars", "5000"]
    )
    assert args.chapter_mode == "on"
    assert args.chapter_model == "opus"
    assert args.spine_max_chars == 5000


def test_chapter_flags_default_to_none():
    args = cli.build_parser().parse_args(["/x"])
    assert args.chapter_mode is None
    assert args.chapter_model is None
    assert args.spine_max_chars is None


def test_chapter_mode_choices_enforced():
    import pytest

    with pytest.raises(SystemExit):
        cli.build_parser().parse_args(["/x", "--chapter-mode", "bogus"])


def test_main_dispatches_to_orchestrator(tmp_path, monkeypatch):
    (tmp_path / "a.pdf").write_bytes(b"x")
    monkeypatch.setattr(os, "environ", {})
    captured = {}
    monkeypatch.setattr(
        cli.orchestrator, "run",
        lambda path, settings: captured.update(path=path, settings=settings) or 0,
    )
    rc = cli.main([str(tmp_path), "--provider", "claude-cli", "--dry-run"])
    assert rc == 0
    assert captured["settings"].provider == "claude-cli"
    assert captured["settings"].dry_run is True


def test_main_config_error_returns_2(tmp_path, monkeypatch):
    (tmp_path / "a.pdf").write_bytes(b"x")
    monkeypatch.setattr(os, "environ", {})
    # opencode without a model -> ConfigError -> exit 2
    rc = cli.main([str(tmp_path), "--provider", "opencode"])
    assert rc == 2


def test_main_missing_path_returns_2():
    assert cli.main(["/nonexistent/path/should/not/exist"]) == 2
