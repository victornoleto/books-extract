from dataclasses import dataclass

from books_extract import prompts
from books_extract.prompts import load_prompt, read_preset


@dataclass
class FakeSettings:
    preset: str = "general"
    prompt_path: str | None = None
    schema: str | None = None


def test_read_preset_general_has_expected_sections():
    body = read_preset("general")
    assert "## TL;DR" in body
    assert "## Key Ideas" in body
    assert "## Cross-References" in body


def test_read_preset_technical_has_formulas_and_methods():
    body = read_preset("technical")
    assert "## Formulas" in body
    assert "## Methods & Algorithms" in body


def test_load_prompt_general_uses_general_validator():
    body, validator = load_prompt(FakeSettings(preset="general"))
    assert "## Key Ideas" in body
    assert validator is prompts.validate_general


def test_load_prompt_technical_uses_technical_validator():
    body, validator = load_prompt(FakeSettings(preset="technical"))
    assert validator is prompts.validate_technical


def test_custom_prompt_overrides_body_and_defaults_to_frontmatter_only(tmp_path):
    p = tmp_path / "custom.md"
    p.write_text("MY CUSTOM PROMPT BODY")
    body, validator = load_prompt(FakeSettings(prompt_path=str(p)))
    assert body == "MY CUSTOM PROMPT BODY"
    assert validator is prompts.validate_frontmatter_only


def test_custom_prompt_with_explicit_schema_selects_that_validator(tmp_path):
    p = tmp_path / "custom.md"
    p.write_text("X")
    _, validator = load_prompt(FakeSettings(prompt_path=str(p), schema="technical"))
    assert validator is prompts.validate_technical


def test_preset_with_schema_override(tmp_path):
    # preset general body, but validate as technical because schema set
    _, validator = load_prompt(FakeSettings(preset="general", schema="technical"))
    assert validator is prompts.validate_technical
