"""Slug generation and collision disambiguation.

A slug is a kebab-case ID derived from a PDF's filename stem. We never rename
the PDF — the slug is only an identifier for the output folder.
"""

from __future__ import annotations

from slugify import slugify


def slugify_name(stem: str) -> str:
    """Return a kebab-case slug for a filename stem."""
    return slugify(stem)


def assign_unique_slugs(names: list[str]) -> list[str]:
    """Return a slug per name, disambiguating collisions deterministically.

    The first occurrence of a base slug keeps it; later collisions get
    ``-2``, ``-3``, ... suffixes. Order is preserved so callers can zip the
    result with the original inputs. Pass ``names`` sorted by filename for a
    stable assignment across runs.
    """
    counts: dict[str, int] = {}
    result: list[str] = []
    for name in names:
        base = slugify_name(name)
        counts[base] = counts.get(base, 0) + 1
        if counts[base] == 1:
            result.append(base)
        else:
            result.append(f"{base}-{counts[base]}")
    return result
