from books_extract.prompts import (
    validate_frontmatter_only,
    validate_general,
    validate_technical,
)

GOOD_FM = (
    '---\n'
    'title: "A Book"\n'
    'authors: "An Author"\n'
    'year: "2020"\n'
    'tags: [alpha, beta, gamma]\n'
    '---\n'
)

GENERAL = [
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
TECHNICAL = [
    "## TL;DR",
    "## Key Concepts",
    "## Formulas",
    "## Methods & Algorithms",
    "## Assumptions & Limitations",
    "## Code Snippets",
    "## Glossary",
    "## Cross-References",
]


def doc(headings, fm=GOOD_FM, extra=""):
    body = "\n\n".join(h + "\n_None identified._" for h in headings)
    return fm + "\n" + body + extra


# --- general ---------------------------------------------------------------

def test_general_valid_doc_has_no_issues():
    assert validate_general(doc(GENERAL)) == []


def test_general_missing_section_flagged():
    issues = validate_general(doc([h for h in GENERAL if h != "## Glossary"]))
    assert any("Glossary" in i for i in issues)


def test_general_wrong_order_flagged():
    reordered = ["## Cross-References"] + [h for h in GENERAL if h != "## Cross-References"]
    issues = validate_general(doc(reordered))
    assert any("order" in i.lower() for i in issues)


# --- frontmatter -----------------------------------------------------------

def test_missing_frontmatter_flagged():
    issues = validate_general("## TL;DR\nstuff")
    assert any("frontmatter" in i.lower() for i in issues)


def test_unknown_title_flagged():
    fm = GOOD_FM.replace('"A Book"', '"[UNKNOWN]"')
    issues = validate_general(doc(GENERAL, fm=fm))
    assert any("title" in i for i in issues)


def test_empty_tags_flagged():
    fm = GOOD_FM.replace("[alpha, beta, gamma]", "[]")
    issues = validate_general(doc(GENERAL, fm=fm))
    assert any("tags" in i for i in issues)


# --- latex -----------------------------------------------------------------

def test_latex_paren_delimiter_flagged():
    issues = validate_general(doc(GENERAL, extra="\nmath \\(x\\) here"))
    assert any("LaTeX" in i for i in issues)


def test_dollar_latex_ok():
    assert validate_general(doc(GENERAL, extra="\nmath $x$ and $$y$$")) == []


# --- technical -------------------------------------------------------------

def test_technical_valid_doc_has_no_issues():
    assert validate_technical(doc(TECHNICAL)) == []


def test_technical_requires_formulas_section():
    issues = validate_technical(doc([h for h in TECHNICAL if h != "## Formulas"]))
    assert any("Formulas" in i for i in issues)


# --- frontmatter-only (custom prompt / schema none) ------------------------

def test_frontmatter_only_ignores_sections():
    assert validate_frontmatter_only(GOOD_FM + "\njust prose, no sections at all") == []


def test_frontmatter_only_still_checks_frontmatter():
    assert validate_frontmatter_only("no frontmatter here") != []
