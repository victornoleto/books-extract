# books-extract

Turn a folder of PDF books into **AI-optimized knowledge**. `books-extract` reads every
PDF in a folder, extracts its text/figures/tables, and uses an LLM to distill each book into
a dense, faithful markdown document — then keeps a master `SUMMARY.md` index of the whole
library.

It works for **any genre** (history, business, science, philosophy, technical) and runs the
LLM step through an **agent CLI you already use** — `opencode`, `claude`, or `codex` — so
there are **no API keys to manage**.

> Scanned / image-only PDFs are detected and skipped (no OCR yet — see [Roadmap](#roadmap)).

---

## How it works

1. **Scan** the input folder for PDFs and compute a content hash for each (for dedup).
2. **Extract** text, figures and tables from each PDF (Docling, with a PyMuPDF fallback).
3. **Distill** the extracted text into `<slug>.md` via your chosen LLM provider.
4. **Index** every book into `SUMMARY.md` — a mechanical navigation map (no LLM).

Everything is written *inside your input folder*, under `books-extract/`:

```
my-library/
├── Atomic Habits.pdf
├── sapiens.pdf
└── books-extract/
    ├── atomic-habits/
    │   ├── contents/
    │   │   ├── figures/            # fig_000.png, ...
    │   │   ├── content.md          # extracted text
    │   │   ├── meta.json           # slug, source, hash, engine, stats
    │   │   └── tables.json         # structured tables (Docling)
    │   └── atomic-habits.md        # the distilled knowledge document
    ├── sapiens/
    │   └── ...
    └── SUMMARY.md                  # master index of the whole library
```

The slug (e.g. `atomic-habits`) is just an ID derived from the filename — **your PDFs are
never renamed or moved**.

---

## Install

Requires **Python ≥ 3.12** and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/victornoleto/books-extract
cd books-extract
uv sync --extra extract     # installs the PDF extraction backends (Docling + PyMuPDF)
```

`--extra extract` pulls in Docling (high-fidelity tables/formulas, ~1–2 GB of models on first
run) and PyMuPDF. If you only want the light engine, install without the extra and always pass
`--engine pymupdf`.

Install it as a standalone command (then you can drop the `uv run` prefix shown below):

```bash
uv tool install '.[extract]'
books-extract --help
```

---

## Quick start

Pick a provider and run it on a folder of PDFs:

> Running from a cloned repo (no global install)? Prefix every command with
> `uv run --extra extract`, e.g. `uv run --extra extract books-extract ~/my-library --dry-run`.

```bash
# opencode (any model you've connected) — the default
books-extract ~/my-library --provider opencode --model anthropic/claude-sonnet-4-5

# Claude Code
books-extract ~/my-library --provider claude-cli --model sonnet

# Codex
books-extract ~/my-library --provider codex-cli --model gpt-5.5
```

Preview what would happen without doing any work:

```bash
books-extract ~/my-library --dry-run
```

Re-running is safe and incremental: books whose hash is unchanged are skipped. Change a PDF and
only that book is reprocessed; pass `--force` to redo everything.

---

## Providers & login

`books-extract` never stores API keys. It shells out to an agent CLI that uses **its own
existing login**:

| Provider | CLI | Auth | Model format |
|----------|-----|------|--------------|
| `opencode` (default) | [`opencode`](https://opencode.ai) | `opencode auth login` | **`provider/model`**, e.g. `openai/gpt-5.5` |
| `claude-cli` | `claude` (Claude Code) | your Claude Code session | `sonnet`, `opus` |
| `codex-cli` | `codex` | `codex login` | `gpt-5.5` |

> `opencode` has no default model — you **must** pass `--model provider/model` (or set
> `BOOKS_EXTRACT_MODEL`).

---

## Configuration

Every flag has an environment-variable equivalent. Precedence: **flag > env / `.env` > default**.
Copy [`.env.example`](.env.example) to `.env` (in your input folder or working dir) to set
defaults.

| Flag | Env | Default | Meaning |
|------|-----|---------|---------|
| `--provider` | `BOOKS_EXTRACT_PROVIDER` | `opencode` | LLM agent CLI |
| `--model` | `BOOKS_EXTRACT_MODEL` | — | model for map + reduce |
| `--map-model` / `--reduce-model` | `BOOKS_EXTRACT_MAP_MODEL` / `_REDUCE_MODEL` | = model | per-step model |
| `--engine` | `BOOKS_EXTRACT_ENGINE` | `docling` | `docling` or `pymupdf` |
| `--fast` | `BOOKS_EXTRACT_FAST` | `false` | Docling: skip formula enrichment |
| `--preset` | `BOOKS_EXTRACT_PRESET` | `general` | `general` or `technical` |
| `--prompt` | `BOOKS_EXTRACT_PROMPT` | — | custom prompt file |
| `--schema` | `BOOKS_EXTRACT_SCHEMA` | follows preset | validation for a custom prompt |
| `--lang` | `BOOKS_EXTRACT_LANG` | `en` | output language of the summary |
| `--chapter-mode` | `BOOKS_EXTRACT_CHAPTER_MODE` | `auto` | outline-driven per-chapter mode: `auto`/`on`/`off` |
| `--chapter-model` | `BOOKS_EXTRACT_CHAPTER_MODEL` | = map model | per-chapter model (chapter mode) |
| `--spine-max-chars` | `BOOKS_EXTRACT_SPINE_MAX_CHARS` | `8000` | cap on the running cross-chapter spine |
| `--force` | — | `false` | reprocess everything |
| `--dry-run` | — | `false` | print the status table and exit |
| `--only` | — | — | comma-separated slugs to process |
| `--verbose` | `BOOKS_EXTRACT_VERBOSE` | `false` | show engine/agent logs |

Map-reduce tuning for very large books: `BOOKS_EXTRACT_CHUNK_THRESHOLD`,
`BOOKS_EXTRACT_CHUNK_SIZE`, `BOOKS_EXTRACT_REDUCE_LIMIT`, `BOOKS_EXTRACT_FRONT_MATTER_CHARS`.
Spine cap per chapter entry: `BOOKS_EXTRACT_SPINE_ENTRY_CHARS` (default `600`).
Scanned-detection sensitivity: `BOOKS_EXTRACT_SCAN_MIN_CHARS_PER_PAGE` (default `100`).

---

## Chapter mode (outline-driven)

For a long book, splitting on arbitrary character boundaries fragments arguments and
summarizes each chunk blind to the others. When a PDF carries a usable embedded outline
(bookmarks), **chapter mode** instead slices the book by its real chapters (by page range)
and summarizes them **in reading order**, passing each chapter a compact running **spine** —
an index of what earlier chapters already covered — so later chapters build on and
cross-reference earlier ones instead of repeating them.

It produces both per-chapter summaries (`<slug>/chapters/NN-*.md`) and the usual consolidated
`<slug>.md`. Extraction also writes the per-chapter source text under `contents/chapters/`
plus a `contents/chapters.json` manifest.

Chapter mode is **`auto`** by default: it engages only when the outline looks real (enough
chapters, sane page ranges, good coverage) and the page slices reconcile against the flat
`content.md`; otherwise it falls back to single-pass / map-reduce with no change in output
contract. Use `--chapter-mode on` to require it (it warns and falls back if there is no usable
outline) or `--chapter-mode off` to disable it entirely. Because the spine makes chapters
sequential, point the per-chapter pass at a cheaper model with `--chapter-model` while keeping
a strong `--reduce-model` for the final consolidation.

---

## Prompts & presets

Two built-in prompts ship with the tool:

- **`general`** (default) — any genre. Sections: TL;DR, Key Ideas, Core Narrative & Context,
  Frameworks/Methods/Processes, Important Facts & Data, Notable Quotes, Examples & Case Studies,
  Glossary, Cross-References.
- **`technical`** — STEM/scientific. Adds Formulas (LaTeX), Methods & Algorithms, Code Snippets,
  Assumptions & Limitations.

Both enforce the same anti-hallucination discipline (be faithful, mark uncertainty with
`[UNCERTAIN]`, never invent), produce valid YAML frontmatter, and keep a fixed section order.

Use your own prompt with `--prompt path/to/prompt.md`. Pair it with `--schema general|technical`
to validate the output against a known shape, or leave the default to validate only the
frontmatter.

---

## Output language

By default summaries are written in **English** (`en`). Set `--lang` (or `BOOKS_EXTRACT_LANG`)
to a [BCP 47](https://en.wikipedia.org/wiki/IETF_language_tag) tag or a language name to get the
content in another language:

```bash
# Brazilian Portuguese
books-extract sample --lang pt-BR --provider claude-cli --model sonnet

# Spanish, French, German, ... (anything the model speaks)
books-extract sample --lang es
```

Accepted values include `en` (default), `pt-BR`, `pt`, `es`, `fr`, `de`, `it`, `ja`, `zh`, or any
language name (e.g. `dutch`) — it's passed to the model, so anything it understands works.

Only the **content** is translated (TL;DR, definitions, prose). The **section headings**
(`## TL;DR`, …), the **YAML frontmatter keys** (`title`, `authors`, `year`, `tags`), and the
**kebab-case tag values** always stay in English on purpose — that keeps schema validation and
the `SUMMARY.md` index/topic-router working consistently across a mixed-language library.

---

## SUMMARY.md

After each run, `books-extract/SUMMARY.md` is regenerated **mechanically** from each book's
frontmatter and verbatim TL;DR — an index, a topic→books router (from tags), and a per-book
snapshot. It's a navigation map, not a re-summary; the knowledge stays in each `<slug>.md`.

The block between the `<!-- AUTO -->` markers is regenerated every run; anything you write
*outside* it (intro, the hand-curated "Connections & contradictions across books" section) is
preserved. Feed `SUMMARY.md` to an LLM as a compact guide to your whole library.

---

## Development

```bash
uv sync
uv run pytest          # fast unit suite (no Docling/LLM needed)
uv run pytest -m slow  # opt-in end-to-end (needs PyMuPDF)
```

The code is split into small, single-purpose modules under `src/books_extract/` (config,
slugs, hashing, pdfprobe, extract, providers, summarize, prompts, summary_index, status,
worker, orchestrator, cli) — each independently testable.

---

## Roadmap

- OCR support for scanned / image-only PDFs.
- Parallel processing of multiple books.

## License

MIT — see [LICENSE](LICENSE).
