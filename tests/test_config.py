import argparse

import pytest

from books_extract.config import Settings, load_dotenv, parse_dotenv
from books_extract.errors import ConfigError


def make_args(**over):
    base = dict(
        force=False,
        engine=None,
        fast=None,
        provider=None,
        model=None,
        map_model=None,
        reduce_model=None,
        preset=None,
        prompt=None,
        schema=None,
        dry_run=False,
        only=None,
        verbose=None,
    )
    base.update(over)
    return argparse.Namespace(**base)


# --- defaults & precedence -------------------------------------------------

def test_defaults_with_provider_that_has_default_model():
    s = Settings.resolve(make_args(provider="claude-cli"), env={})
    assert s.provider == "claude-cli"
    assert s.map_model == "sonnet"
    assert s.reduce_model == "sonnet"
    assert s.engine == "docling"
    assert s.preset == "general"
    assert s.fast is False
    assert s.verbose is False
    assert s.chunk_threshold == 600000
    assert s.chunk_size == 150000
    assert s.reduce_limit == 150000
    assert s.front_matter_chars == 3500
    assert s.scan_min_chars_per_page == 100


def test_env_overrides_default():
    s = Settings.resolve(make_args(provider="claude-cli"), env={"BOOKS_EXTRACT_ENGINE": "pymupdf"})
    assert s.engine == "pymupdf"


def test_flag_overrides_env():
    s = Settings.resolve(
        make_args(provider="claude-cli", engine="docling"),
        env={"BOOKS_EXTRACT_ENGINE": "pymupdf"},
    )
    assert s.engine == "docling"


def test_provider_default_is_opencode():
    # opencode is the default provider; it needs an explicit model.
    s = Settings.resolve(make_args(model="openai/gpt-5.5"), env={})
    assert s.provider == "opencode"


# --- model resolution ------------------------------------------------------

def test_model_sets_both_map_and_reduce():
    s = Settings.resolve(make_args(provider="claude-cli", model="opus"), env={})
    assert s.map_model == "opus"
    assert s.reduce_model == "opus"


def test_map_and_reduce_override_model():
    s = Settings.resolve(
        make_args(provider="claude-cli", model="sonnet", map_model="haiku"),
        env={},
    )
    assert s.map_model == "haiku"
    assert s.reduce_model == "sonnet"


def test_codex_default_model():
    s = Settings.resolve(make_args(provider="codex-cli"), env={})
    assert s.map_model == "gpt-5.5"


# --- language --------------------------------------------------------------

def test_language_defaults_to_en():
    s = Settings.resolve(make_args(provider="claude-cli"), env={})
    assert s.language == "en"


def test_language_from_flag():
    s = Settings.resolve(make_args(provider="claude-cli", lang="pt-BR"), env={})
    assert s.language == "pt-BR"


def test_language_from_env():
    s = Settings.resolve(make_args(provider="claude-cli"), env={"BOOKS_EXTRACT_LANG": "es"})
    assert s.language == "es"


def test_language_flag_beats_env():
    s = Settings.resolve(
        make_args(provider="claude-cli", lang="pt-BR"), env={"BOOKS_EXTRACT_LANG": "es"}
    )
    assert s.language == "pt-BR"


# --- chapter mode ----------------------------------------------------------

def test_chapter_mode_defaults_to_auto():
    s = Settings.resolve(make_args(provider="claude-cli"), env={})
    assert s.chapter_mode == "auto"


def test_chapter_mode_from_flag():
    s = Settings.resolve(make_args(provider="claude-cli", chapter_mode="off"), env={})
    assert s.chapter_mode == "off"


def test_chapter_mode_from_env():
    s = Settings.resolve(
        make_args(provider="claude-cli"), env={"BOOKS_EXTRACT_CHAPTER_MODE": "on"}
    )
    assert s.chapter_mode == "on"


def test_chapter_mode_flag_beats_env():
    s = Settings.resolve(
        make_args(provider="claude-cli", chapter_mode="off"),
        env={"BOOKS_EXTRACT_CHAPTER_MODE": "on"},
    )
    assert s.chapter_mode == "off"


def test_unknown_chapter_mode_rejected():
    with pytest.raises(ConfigError, match="chapter-mode"):
        Settings.resolve(make_args(provider="claude-cli", chapter_mode="bogus"), env={})


def test_chapter_model_defaults_to_none():
    s = Settings.resolve(make_args(provider="claude-cli"), env={})
    assert s.chapter_model is None


def test_chapter_model_from_flag():
    s = Settings.resolve(make_args(provider="claude-cli", chapter_model="opus"), env={})
    assert s.chapter_model == "opus"


def test_spine_defaults_and_env_coercion():
    s = Settings.resolve(make_args(provider="claude-cli"), env={})
    assert s.spine_max_chars == 8000
    assert s.spine_entry_chars == 600
    s2 = Settings.resolve(
        make_args(provider="claude-cli"),
        env={"BOOKS_EXTRACT_SPINE_MAX_CHARS": "5000", "BOOKS_EXTRACT_SPINE_ENTRY_CHARS": "400"},
    )
    assert s2.spine_max_chars == 5000
    assert s2.spine_entry_chars == 400


# --- opencode validation ---------------------------------------------------

def test_opencode_requires_explicit_model():
    with pytest.raises(ConfigError, match="opencode"):
        Settings.resolve(make_args(provider="opencode"), env={})


def test_dry_run_skips_model_validation():
    # --dry-run is a no-LLM preview, so a missing opencode model must NOT block it
    s = Settings.resolve(make_args(provider="opencode", dry_run=True), env={})
    assert s.dry_run is True
    assert s.provider == "opencode"


def test_opencode_model_must_contain_slash():
    with pytest.raises(ConfigError, match="provider/model"):
        Settings.resolve(make_args(provider="opencode", model="gpt-5.5"), env={})


def test_opencode_with_valid_model_ok():
    s = Settings.resolve(make_args(provider="opencode", model="openai/gpt-5.5"), env={})
    assert s.map_model == "openai/gpt-5.5"
    assert s.reduce_model == "openai/gpt-5.5"


def test_opencode_chapter_model_must_contain_slash():
    with pytest.raises(ConfigError, match="provider/model"):
        Settings.resolve(
            make_args(provider="opencode", model="openai/gpt-5.5", chapter_model="gpt-5.5"),
            env={},
        )


def test_opencode_chapter_model_none_is_ok():
    # chapter_model=None falls back to the (validated) map model — must not error.
    s = Settings.resolve(make_args(provider="opencode", model="openai/gpt-5.5"), env={})
    assert s.chapter_model is None


def test_unknown_provider_rejected():
    with pytest.raises(ConfigError):
        Settings.resolve(make_args(provider="bogus"), env={})


# --- coercion --------------------------------------------------------------

@pytest.mark.parametrize("raw", ["true", "1", "yes", "on", "TRUE", "On"])
def test_bool_env_truthy(raw):
    s = Settings.resolve(make_args(provider="claude-cli"), env={"BOOKS_EXTRACT_FAST": raw})
    assert s.fast is True


@pytest.mark.parametrize("raw", ["false", "0", "no", "off", ""])
def test_bool_env_falsy(raw):
    s = Settings.resolve(make_args(provider="claude-cli"), env={"BOOKS_EXTRACT_FAST": raw})
    assert s.fast is False


def test_fast_flag_beats_env():
    s = Settings.resolve(
        make_args(provider="claude-cli", fast=True),
        env={"BOOKS_EXTRACT_FAST": "false"},
    )
    assert s.fast is True


def test_int_env_coercion():
    s = Settings.resolve(
        make_args(provider="claude-cli"),
        env={"BOOKS_EXTRACT_CHUNK_SIZE": "123", "BOOKS_EXTRACT_SCAN_MIN_CHARS_PER_PAGE": "5"},
    )
    assert s.chunk_size == 123
    assert s.scan_min_chars_per_page == 5


def test_only_parsed_into_tuple():
    s = Settings.resolve(make_args(provider="claude-cli", only="a, b ,c"), env={})
    assert s.only == ("a", "b", "c")


def test_prompt_path_from_flag():
    s = Settings.resolve(make_args(provider="claude-cli", prompt="/x/p.md"), env={})
    assert s.prompt_path == "/x/p.md"


# --- .env loading ----------------------------------------------------------

def test_parse_dotenv_ignores_comments_and_strips_quotes():
    txt = '# c\n\nBOOKS_EXTRACT_PROVIDER=opencode\nBOOKS_EXTRACT_MODEL="openai/gpt-5.5"\n'
    assert parse_dotenv(txt) == {
        "BOOKS_EXTRACT_PROVIDER": "opencode",
        "BOOKS_EXTRACT_MODEL": "openai/gpt-5.5",
    }


def test_load_dotenv_does_not_override_real_env(tmp_path):
    (tmp_path / ".env").write_text("BOOKS_EXTRACT_PROVIDER=codex-cli\n")
    env = {"BOOKS_EXTRACT_PROVIDER": "opencode"}
    load_dotenv([tmp_path], env=env)
    assert env["BOOKS_EXTRACT_PROVIDER"] == "opencode"


def test_load_dotenv_sets_missing_keys(tmp_path):
    (tmp_path / ".env").write_text("BOOKS_EXTRACT_MODEL=anthropic/claude\n")
    env = {}
    load_dotenv([tmp_path], env=env)
    assert env["BOOKS_EXTRACT_MODEL"] == "anthropic/claude"
