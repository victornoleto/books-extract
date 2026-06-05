from books_extract.slugs import assign_unique_slugs, slugify_name


def test_slugify_lowercases_and_kebabs():
    assert slugify_name("Machine Trading") == "machine-trading"


def test_slugify_handles_underscores_and_caps():
    assert slugify_name("my_FILE_b") == "my-file-b"


def test_slugify_strips_accents():
    assert slugify_name("Análise & Câmbio") == "analise-cambio"


def test_slugify_collapses_punctuation():
    assert slugify_name("My File C (2nd ed.)") == "my-file-c-2nd-ed"


def test_assign_unique_slugs_disambiguates_collisions():
    names = ["My File", "my_file", "my-file"]
    assert assign_unique_slugs(names) == ["my-file", "my-file-2", "my-file-3"]


def test_assign_unique_slugs_leaves_distinct_untouched():
    assert assign_unique_slugs(["alpha", "beta"]) == ["alpha", "beta"]


def test_assign_unique_slugs_first_occurrence_keeps_bare_slug():
    assert assign_unique_slugs(["beta", "Beta"]) == ["beta", "beta-2"]
