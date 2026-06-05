"""Prompt presets, custom-prompt override, and preset-aware schema validation.

The distillation *body* comes from a built-in preset (``general``/``technical``)
or a user-supplied ``--prompt`` file. Each preset has a matching validator that
returns a list of human-readable issue strings (empty == conforming). Validation
is advisory: the summarizer warns but still writes the file.
"""

from __future__ import annotations

import re
from importlib.resources import files
from pathlib import Path

GENERAL_SECTIONS = [
    "## TL;DR",
    "## Key Ideas",
    "## Core Narrative & Context",
    "## Frameworks, Methods & Processes",
    "## Important Facts & Data",
    "## Notable Quotes",
    "## Examples & Case Studies",
    "## Glossary",
    "## Cross-References",
]

TECHNICAL_SECTIONS = [
    "## TL;DR",
    "## Key Concepts",
    "## Formulas",
    "## Methods & Algorithms",
    "## Assumptions & Limitations",
    "## Code Snippets",
    "## Glossary",
    "## Cross-References",
]


def read_preset(name: str) -> str:
    """Read a built-in prompt preset by name (e.g. 'general')."""
    return (files("books_extract.resources.prompts") / f"{name}.md").read_text(encoding="utf-8")


# --- validation ------------------------------------------------------------

def _frontmatter_issues(text: str) -> list[str]:
    s = text.lstrip()
    if not s.startswith("---"):
        return ["missing YAML frontmatter (document must start with '---')"]
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n", s, re.S)
    if not m:
        return ["malformed YAML frontmatter (no closing '---')"]
    fm = m.group(1)
    issues: list[str] = []
    for field in ("title", "authors", "year"):
        if not re.search(r"(?m)^" + field + r":", fm):
            issues.append(f"frontmatter missing '{field}'")
        elif re.search(r"(?m)^" + field + r':\s*"?\[UNKNOWN\]"?\s*$', fm):
            issues.append(f"frontmatter '{field}' not recovered ([UNKNOWN])")
    tags = re.search(r"(?m)^tags:\s*(.+)$", fm)
    if not tags or not tags.group(1).strip() or tags.group(1).strip() in ("[]", "[ ]"):
        issues.append("frontmatter 'tags' missing or empty")
    return issues


def _heading_pos(text: str, heading: str) -> int | None:
    m = re.search(r"(?m)^" + re.escape(heading) + r"\s*$", text)
    return m.start() if m else None


def _section_issues(text: str, required: list[str]) -> list[str]:
    issues: list[str] = []
    found: list[tuple[str, int]] = []
    for h in required:
        pos = _heading_pos(text, h)
        if pos is None:
            issues.append(f"missing section heading '{h}'")
        else:
            found.append((h, pos))
    for (h1, p1), (h2, p2) in zip(found, found[1:]):
        if p1 > p2:
            issues.append(f"section '{h1}' appears after '{h2}' (wrong order)")
    return issues


def _latex_issues(text: str) -> list[str]:
    if "\\(" in text or "\\[" in text:
        return [r"uses \( or \[ LaTeX delimiters (standard is $...$ / $$...$$)"]
    return []


def validate_general(text: str) -> list[str]:
    return _frontmatter_issues(text) + _section_issues(text, GENERAL_SECTIONS) + _latex_issues(text)


def validate_technical(text: str) -> list[str]:
    return (
        _frontmatter_issues(text) + _section_issues(text, TECHNICAL_SECTIONS) + _latex_issues(text)
    )


def validate_frontmatter_only(text: str) -> list[str]:
    """Validate only the frozen frontmatter contract (for custom prompts)."""
    return _frontmatter_issues(text)


SCHEMA_VALIDATORS = {
    "general": validate_general,
    "technical": validate_technical,
    "none": validate_frontmatter_only,
}


def load_prompt(settings):
    """Return ``(body, validator)`` for the active preset or custom prompt.

    - Built-in preset: body from ``resources/prompts/<preset>.md``; validator is
      ``settings.schema`` if set, else the preset's own validator.
    - Custom ``--prompt``: body from that file; validator is ``settings.schema``
      if set, else frontmatter-only (we can't assume a custom schema).
    """
    if settings.prompt_path:
        body = Path(settings.prompt_path).read_text(encoding="utf-8")
        schema = settings.schema or "none"
    else:
        body = read_preset(settings.preset)
        schema = settings.schema or settings.preset
    validator = SCHEMA_VALIDATORS.get(schema, validate_frontmatter_only)
    return body, validator
