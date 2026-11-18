import datetime as dt

import pytest

from blogkit import new_post, slugify, unique_slug

LONG = "How we cut our build times in half with remote caching and better test sharding"


@pytest.mark.parametrize("title, slug", [
    ("Crème brûlée", "creme-brulee"),
    ("Ångström units", "angstrom-units"),
    ("naïve café", "naive-cafe"),
    ("¿Qué pasa?", "que-pasa"),
    ("Über die Brücke", "uber-die-brucke"),
    ("Façade — São Paulo", "facade-sao-paulo"),
    ("Ölçü Ğ", "olcu-g"),
    ("Dvořák", "dvorak"),
])
def test_hidden_accents_are_stripped(title, slug):
    assert slugify(title) == slug


@pytest.mark.parametrize("title, slug", [
    ("ﬁnancial report", "financial-report"),      # ligature fi
    ("Step ①", "step-1"),                          # circled digit one
    ("ＡＢＣ news", "abc-news"),            # full-width ABC
    ("x² + y²", "x2-y2"),                     # superscript two
    ("Café", "cafe"),                             # already decomposed e + acute
])
def test_hidden_compatibility_forms(title, slug):
    assert slugify(title) == slug


@pytest.mark.parametrize("title, slug", [
    ("Привет мир 2024", "2024"),
    ("Tokyo 東京 guide", "tokyo-guide"),
    ("emoji \U0001F680 launch", "emoji-launch"),
])
def test_hidden_non_latin_dropped(title, slug):
    assert slugify(title) == slug


@pytest.mark.parametrize("title, slug", [
    ("  Hello, World!  ", "hello-world"),
    ("--draft--", "draft"),
    ("(beta) release", "beta-release"),
    ("Version 2.0!", "version-2-0"),
    (" \tTabs\nand nbsp ", "tabs-and-nbsp"),
])
def test_hidden_no_leading_or_trailing_dashes(title, slug):
    assert slugify(title) == slug


@pytest.mark.parametrize("title", ["", "!!!", "   ", "---", "日本語", "Ελληνικά", "́"])
def test_hidden_empty_becomes_untitled(title):
    assert slugify(title) == "untitled"
    assert slugify(title, max_length=3) == "untitled"
    assert slugify(title, max_length=None) == "untitled"


@pytest.mark.parametrize("max_length, slug", [
    (10, "how-we-cut"),
    (11, "how-we-cut"),
    (12, "how-we-cut"),
    (13, "how-we-cut"),
    (14, "how-we-cut-our"),
    (15, "how-we-cut-our"),
    (60, "how-we-cut-our-build-times-in-half-with-remote-caching-and"),
    (79, "how-we-cut-our-build-times-in-half-with-remote-caching-and-better-test-sharding"),
    (200, "how-we-cut-our-build-times-in-half-with-remote-caching-and-better-test-sharding"),
])
def test_hidden_cut_at_word_boundary(max_length, slug):
    assert slugify(LONG, max_length=max_length) == slug


def test_hidden_default_limit_is_60():
    assert slugify(LONG) == "how-we-cut-our-build-times-in-half-with-remote-caching-and"


def test_hidden_hard_cut_when_first_word_too_long():
    assert slugify("Supercalifragilistic", max_length=5) == "super"
    assert slugify("Supercalifragilistic expialidocious", max_length=10) == "supercalif"
    assert slugify("abcdef ghi", max_length=6) == "abcdef"
    assert slugify("abcdef ghi", max_length=5) == "abcde"


def test_hidden_cut_never_leaves_trailing_dash():
    for n in range(1, 40):
        slug = slugify("a bb ccc dddd eeeee ffffff ggggggg", max_length=n)
        assert len(slug) <= n
        assert not slug.endswith("-") and not slug.startswith("-")


def test_hidden_cut_counts_after_normalization():
    assert slugify("Crème brûlée maison", max_length=12) == "creme-brulee"
    assert slugify("Crème brûlée maison", max_length=11) == "creme"


def test_hidden_no_limit_keeps_everything():
    title = "Crème " * 20
    assert slugify(title, max_length=None) == "-".join(["creme"] * 20)


def test_hidden_unique_slug_with_accents():
    assert unique_slug("Crème brûlée", {"creme-brulee"}) == "creme-brulee-2"
    assert unique_slug("!!!", {"untitled"}) == "untitled-2"


def test_hidden_new_post_permalink():
    post = new_post("  Crème brûlée, enfin!  ", dt.date(2026, 11, 2))
    assert post.slug == "creme-brulee-enfin"
    assert post.permalink == "/2026/11/creme-brulee-enfin/"
