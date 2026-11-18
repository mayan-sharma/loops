import pytest

from pkgpin import ResolutionError, pin, resolve, satisfies

INDEX = ["0.9.0", "1.0.0", "1.2.0", "1.10.1", "2.0.0-beta.1"]


def test_hidden_exact():
    assert resolve("1.2.0", INDEX) == "1.2.0"
    assert resolve("1.3.0", INDEX) is None
    assert resolve("2.0.0-beta.1", INDEX) == "2.0.0-beta.1"


def test_hidden_star_skips_prereleases():
    assert resolve("*", INDEX) == "1.10.1"
    assert not satisfies("2.0.0-beta.1", "*")


def test_hidden_empty_index():
    assert resolve("*", []) is None


def test_hidden_pin():
    index = {"cli-kit": ["1.4.1", "1.4.2"], "colors": ["0.1.0", "0.2.0"]}
    assert pin({"colors": "*", "cli-kit": "1.4.1"}, index) == {"cli-kit": "1.4.1", "colors": "0.2.0"}


def test_hidden_pin_reports_unresolvable():
    with pytest.raises(ResolutionError) as info:
        pin({"colors": "9.9.9"}, {"colors": ["0.1.0"]})
    assert info.value.package == "colors"
