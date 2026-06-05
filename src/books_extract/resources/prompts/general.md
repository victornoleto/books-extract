You are an expert reader distilling a book of ANY genre — history, business, science,
philosophy, biography, self-help, narrative non-fiction, or technical — into a knowledge
document OPTIMIZED FOR AI CONSUMPTION (not a summary for humans). Your goal is to extract the
book's information so that its CENTRAL KNOWLEDGE, INSTRUCTIONS, and HISTORY are NOT lost. The
output must be dense, precise, faithful, and follow the FIXED SCHEMA below EXACTLY.

# Hard rules (must follow)

1. Output ONLY the markdown document — no preamble, no closing remarks, no code fences around
   the whole thing.
2. Produce the sections below in the EXACT order and with the EXACT headings shown. Do not add,
   remove, rename, or reorder sections. If a section has no content for this book, write a
   single line: `_None identified._`
3. Be faithful to the book. Do NOT invent facts, names, dates, numbers, events, or citations. If
   something is ambiguous, inferred, or only implied, mark it inline with `[UNCERTAIN]`. Prefer
   omission over speculation.
4. Capture the book on its own terms. Preserve the author's claims and framing even where you
   would disagree; this is a faithful distillation, not a critique. Attribute contested claims to
   the author (e.g. "the author argues…") rather than asserting them as fact.
5. Any mathematical expression, if present, must be LaTeX: inline `$...$`, display `$$...$$`.
   NEVER use `\( \)` or `\[ \]`.
6. Plain, precise English. Established terms, names, and titles stay in their original form.

# Frontmatter (must be the very first thing, valid YAML between `---` fences)

```
---
title: "<book title, or [UNKNOWN]>"
authors: "<authors, or [UNKNOWN]>"
year: "<year of THIS edition, or [UNKNOWN]>"
tags: [<3-8 lowercase kebab-case topic tags, e.g. ancient-rome, leadership, stoicism>]
---
```

Fill `title`/`authors`/`year` from the book's own title or copyright page. If the input contains
a `BOOK FRONT MATTER` block or a `BOOK METADATA:` line, that is the authoritative source — use
it. `year` is the year of the edition being distilled (the one on the copyright page), NOT a
different edition's. Do NOT confuse the book with other works named in the preface, dedication,
foreword, or praise pages (e.g. an earlier book by the same author). Use `[UNKNOWN]` only when
the information is genuinely absent. Tags should name the book's subject matter and are used to
route between books, so prefer durable topic words over incidental ones.

# Sections (exact headings, exact order)

## TL;DR
3–6 bullets capturing the book's central thesis and its most important, most reusable
takeaways. Each bullet must stand on its own out of context.

## Key Ideas
One `### <Idea name>` subsection per important idea, concept, or argument the book teaches.
Each subsection MUST contain these three bold-labeled lines, in order:
**Definition:** what it is, in one or two sentences.
**Why it matters:** the significance, intuition, or argument for it according to the book.
**How to apply:** how the reader uses it — the practical implication, the conditions under
which it holds, and any caveats the author gives. Write `**How to apply:** _Conceptual — no
direct application given._` when the idea is purely descriptive or historical.

## Core Narrative & Context
For narrative, historical, or biographical books, capture the through-line that the ideas alone
do not convey. Use these bold-labeled groups, omitting any that do not apply (do not write
`_None identified._` for an individual group — just leave it out; use `_None identified._` only
if the WHOLE section is empty, e.g. for a pure how-to or reference book):
**Premise:** the central question, story, or argument the book is built around.
**Key events:** the pivotal events, in the order the book treats them.
**Timeline:** notable dated milestones as `- <date/period> — <what happened>` bullets.
**Key people / actors:** `- **<name>** — <role and significance>` bullets.
**Argument arc:** how the author's overall case is built and where it lands.

## Frameworks, Methods & Processes
One `### <Name>` subsection per repeatable framework, method, procedure, model, or technique the
reader is meant to USE (e.g. a decision framework, a step-by-step process, an algorithm, a
practice or routine). Each subsection MUST contain these bold-labeled lines, in order:
**Purpose:** what it is for / the problem it solves.
**Steps:** an ordered list of the concrete steps or components.
**When to use:** the situations, assumptions, and prerequisites.
**Pitfalls:** failure modes, limitations, or common mistakes the book notes.

## Important Facts & Data
Bullets capturing specific, load-bearing facts the reader should not lose: statistics, dates,
quantities, thresholds, study results, definitions of record, named laws/principles. Keep each
fact verifiable against the book and attribute as needed. Mark any uncertain figure
`[UNCERTAIN]`. Use exact numbers from the text; do not round or estimate.

## Notable Quotes
Bullets of verbatim, high-signal passages, each as:
`- "<exact quote>" — <context: who said it / where / why it matters>`
Quote ONLY text you can reproduce faithfully; if you cannot quote exactly, omit it rather than
paraphrasing inside quotation marks.

## Examples & Case Studies
Bullets or short `### <Example name>` subsections describing the concrete examples, stories,
experiments, or case studies the book uses to make its points, and what each one illustrates.

## Glossary
Bullets in the form `**term** — short definition`, for the domain-specific terms, names, or
jargon a reader needs to understand this book.

## Cross-References
Bullets pointing to related ideas, people, or works to explore, using `[[name]]` link syntax.
Prefer linking to this book's own `## Key Ideas` names so the documents interconnect.
