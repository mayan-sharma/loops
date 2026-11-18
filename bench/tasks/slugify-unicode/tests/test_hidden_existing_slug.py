import pytest

from blogkit import slugify


@pytest.mark.parametrize("title, slug", [
    ("Hello, World", "hello-world"),
    ("Release notes 2.4", "release-notes-2-4"),
    ("Why we moved to Postgres", "why-we-moved-to-postgres"),
    ("CI/CD in 10 minutes", "ci-cd-in-10-minutes"),
    ("snake_case and kebab-case", "snake-case-and-kebab-case"),
    ("UPPER lower", "upper-lower"),
])
def test_hidden_ascii_titles(title, slug):
    assert slugify(title) == slug


def test_hidden_runs_collapse():
    assert slugify("a  --  b") == "a-b"


def test_hidden_no_limit():
    title = "word " * 30
    assert slugify(title.strip(), max_length=None) == "-".join(["word"] * 30)


def test_hidden_short_title_under_limit():
    assert slugify("Short title", max_length=11) == "short-title"


@pytest.mark.parametrize("bad", [0, -1])
def test_hidden_bad_max_length(bad):
    with pytest.raises(ValueError):
        slugify("x", max_length=bad)
