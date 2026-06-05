"""Configuration: merge built-in defaults, a ``.env`` file, and CLI flags.

Precedence (low → high): built-in default < environment (incl. ``.env``) < CLI flag.

No API keys live here — each provider CLI authenticates through its own login.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from books_extract.errors import ConfigError

PROVIDERS = ("opencode", "claude-cli", "codex-cli")
ENGINES = ("docling", "pymupdf")
PRESETS = ("general", "technical")
CHAPTER_MODES = ("auto", "on", "off")

# Per-provider default model. opencode has no safe default — it needs an
# explicit "provider/model" string pointing at a model the user has connected.
DEFAULT_MODELS = {
    "opencode": None,
    "claude-cli": "sonnet",
    "codex-cli": "gpt-5.5",
}

_TRUTHY = {"1", "true", "yes", "on"}


def _as_bool(value: str | None, default: bool) -> bool:
    if value is None:
        return default
    return value.strip().lower() in _TRUTHY


def _as_int(value: str | None, default: int) -> int:
    if value is None or value == "":
        return default
    return int(value)


def parse_dotenv(text: str) -> dict[str, str]:
    """Parse ``KEY=VALUE`` lines, ignoring blanks and ``#`` comments.

    Surrounding single/double quotes around the value are stripped.
    """
    out: dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        key = key.strip()
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in "\"'":
            val = val[1:-1]
        if key:
            out[key] = val
    return out


def load_dotenv(dirs, env: dict | None = None) -> None:
    """Load ``.env`` from each directory, without overriding existing keys.

    Real environment values always win over file values.
    """
    target = os.environ if env is None else env
    for d in dirs:
        path = Path(d) / ".env"
        if path.is_file():
            for key, val in parse_dotenv(path.read_text()).items():
                target.setdefault(key, val)


@dataclass(frozen=True)
class Settings:
    provider: str
    map_model: str
    reduce_model: str
    engine: str
    fast: bool
    preset: str
    prompt_path: str | None
    schema: str | None
    chunk_threshold: int
    chunk_size: int
    reduce_limit: int
    front_matter_chars: int
    scan_min_chars_per_page: int
    verbose: bool
    language: str = "en"
    force: bool = False
    dry_run: bool = False
    only: tuple[str, ...] = field(default_factory=tuple)
    # Outline-driven chapter mode (see outline.py / summarize.py)
    chapter_mode: str = "auto"  # auto: use outline if usable; on: require; off: never
    chapter_model: str | None = None  # per-chapter model; None => use map_model
    spine_max_chars: int = 8000  # total cap of the running cross-chapter spine
    spine_entry_chars: int = 600  # per-chapter cap on a spine entry

    @classmethod
    def resolve(cls, args, env: dict | None = None) -> "Settings":
        env = os.environ if env is None else env

        def pick(flag, env_key, default=None):
            if flag is not None:
                return flag
            if env_key in env and env[env_key] != "":
                return env[env_key]
            return default

        provider = pick(args.provider, "BOOKS_EXTRACT_PROVIDER", "opencode")
        if provider not in PROVIDERS:
            raise ConfigError(
                f"unknown provider {provider!r}; choose one of {', '.join(PROVIDERS)}"
            )

        engine = pick(args.engine, "BOOKS_EXTRACT_ENGINE", "docling")
        if engine not in ENGINES:
            raise ConfigError(
                f"unknown engine {engine!r}; choose one of {', '.join(ENGINES)}"
            )

        preset = pick(args.preset, "BOOKS_EXTRACT_PRESET", "general")
        if preset not in PRESETS:
            raise ConfigError(
                f"unknown preset {preset!r}; choose one of {', '.join(PRESETS)}"
            )

        chapter_mode = pick(getattr(args, "chapter_mode", None), "BOOKS_EXTRACT_CHAPTER_MODE", "auto")
        if chapter_mode not in CHAPTER_MODES:
            raise ConfigError(
                f"unknown chapter-mode {chapter_mode!r}; choose one of {', '.join(CHAPTER_MODES)}"
            )

        model = pick(args.model, "BOOKS_EXTRACT_MODEL")
        provider_default = DEFAULT_MODELS[provider]
        map_model = pick(args.map_model, "BOOKS_EXTRACT_MAP_MODEL", model or provider_default)
        reduce_model = pick(
            args.reduce_model, "BOOKS_EXTRACT_REDUCE_MODEL", model or provider_default
        )
        # Per-chapter model is optional; None means "use the map model" at call time.
        chapter_model = pick(getattr(args, "chapter_model", None), "BOOKS_EXTRACT_CHAPTER_MODEL")

        # --dry-run is a no-LLM preview, so don't require a valid provider/model for it.
        if not bool(args.dry_run):
            _validate_models(provider, map_model, reduce_model, chapter_model)

        only_raw = pick(args.only, "BOOKS_EXTRACT_ONLY")
        only = tuple(s.strip() for s in only_raw.split(",") if s.strip()) if only_raw else ()

        return cls(
            provider=provider,
            map_model=map_model,
            reduce_model=reduce_model,
            engine=engine,
            fast=args.fast if args.fast is not None else _as_bool(env.get("BOOKS_EXTRACT_FAST"), False),
            preset=preset,
            prompt_path=pick(args.prompt, "BOOKS_EXTRACT_PROMPT"),
            schema=pick(args.schema, "BOOKS_EXTRACT_SCHEMA"),
            chunk_threshold=_as_int(env.get("BOOKS_EXTRACT_CHUNK_THRESHOLD"), 600000),
            chunk_size=_as_int(env.get("BOOKS_EXTRACT_CHUNK_SIZE"), 150000),
            reduce_limit=_as_int(env.get("BOOKS_EXTRACT_REDUCE_LIMIT"), 150000),
            front_matter_chars=_as_int(env.get("BOOKS_EXTRACT_FRONT_MATTER_CHARS"), 3500),
            scan_min_chars_per_page=_as_int(env.get("BOOKS_EXTRACT_SCAN_MIN_CHARS_PER_PAGE"), 100),
            verbose=args.verbose if args.verbose is not None else _as_bool(env.get("BOOKS_EXTRACT_VERBOSE"), False),
            language=pick(getattr(args, "lang", None), "BOOKS_EXTRACT_LANG", "en"),
            force=bool(args.force),
            dry_run=bool(args.dry_run),
            only=only,
            chapter_mode=chapter_mode,
            chapter_model=chapter_model,
            spine_max_chars=_as_int(env.get("BOOKS_EXTRACT_SPINE_MAX_CHARS"), 8000),
            spine_entry_chars=_as_int(env.get("BOOKS_EXTRACT_SPINE_ENTRY_CHARS"), 600),
        )


def _validate_models(provider: str, map_model, reduce_model, chapter_model=None) -> None:
    # chapter_model is optional (None => falls back to map_model), so only check it when set.
    required = (("map", map_model), ("reduce", reduce_model))
    optional = (("chapter", chapter_model),) if chapter_model else ()
    if provider == "opencode":
        for label, m in required:
            if not m:
                raise ConfigError(
                    "opencode needs an explicit model in 'provider/model' form "
                    "(e.g. anthropic/claude-sonnet-4-5, openai/gpt-5.5). "
                    "Set --model or BOOKS_EXTRACT_MODEL."
                )
        for label, m in required + optional:
            if "/" not in m:
                raise ConfigError(
                    f"opencode {label} model {m!r} must be in 'provider/model' form "
                    "(e.g. openai/gpt-5.5)."
                )
    else:
        for label, m in required:
            if not m:
                raise ConfigError(
                    f"no {label} model for provider {provider!r}; set --model or "
                    "BOOKS_EXTRACT_MODEL."
                )
