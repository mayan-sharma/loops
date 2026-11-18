import pytest

from pkgpin import ResolutionError, pin, resolve, satisfies

# (spec, matches, does not match): the table from the issue, plus further cases.
CASES = [
    ("*", ["0.0.1", "3.1.4", "0.0.0"], ["1.0.0-rc.1", "0.0.1-alpha"]),
    ("1.2.3", ["1.2.3"], ["1.2.4", "1.2.3-rc.1", "1.2.2"]),
    ("=1.2.3", ["1.2.3"], ["1.2.4", "1.2.3-rc.1"]),
    ("1.2.3-rc.1", ["1.2.3-rc.1"], ["1.2.3-rc.2", "1.2.3", "1.2.3-rc.1.1"]),
    (">=1.2.0,<2.0.0", ["1.2.0", "1.9.9", "1.10.0"], ["1.1.9", "2.0.0", "2.0.0-rc.1", "1.5.0-beta", "1.2.0-rc.1"]),
    (">1.2.3", ["1.2.4", "9.0.0", "1.10.0"], ["1.2.3", "1.2.4-alpha", "1.2.3-rc.1", "0.9.9"]),
    ("<=1.2.3", ["1.2.3", "0.1.0", "1.2.0"], ["1.2.4", "1.2.3-rc.1", "2.0.0"]),
    ("<1.2.3", ["1.2.2", "0.0.0"], ["1.2.3", "1.2.3-rc.1"]),
    ("^1.2.3", ["1.2.3", "1.9.0", "1.99.99"], ["1.2.2", "2.0.0", "2.0.0-rc.1", "1.3.0-beta.1", "1.2.3-rc.1"]),
    ("^0.2.3", ["0.2.3", "0.2.9"], ["0.2.2", "0.3.0", "1.0.0", "0.2.4-alpha"]),
    ("^0.0.3", ["0.0.3"], ["0.0.2", "0.0.4", "0.1.0"]),
    ("^0.0.0", ["0.0.0"], ["0.0.1", "0.1.0"]),
    ("^2.0.0", ["2.0.0", "2.5.1"], ["3.0.0", "1.9.9", "3.0.0-alpha", "2.1.0-rc.1"]),
    ("^1.2.3-beta.2", ["1.2.3-beta.2", "1.2.3-beta.10", "1.2.3-rc", "1.2.3", "1.4.0"],
     ["1.2.3-beta.1", "1.2.3-alpha", "1.2.4-beta.1", "2.0.0", "2.0.0-beta.2"]),
    ("^0.1.0-alpha", ["0.1.0-alpha", "0.1.0-alpha.1", "0.1.0", "0.1.7"], ["0.2.0", "0.1.1-alpha"]),
    ("~1.2.3", ["1.2.3", "1.2.9"], ["1.2.2", "1.3.0", "1.2.4-alpha"]),
    ("~0.2.3", ["0.2.3", "0.2.9"], ["0.3.0", "0.2.2"]),
    ("~0.0.1", ["0.0.1", "0.0.5"], ["0.1.0", "0.0.0"]),
    ("~1.2.3-rc.1", ["1.2.3-rc.1", "1.2.3-rc.2", "1.2.3", "1.2.5"], ["1.2.3-beta", "1.2.4-rc.1", "1.3.0"]),
    (">=1.0.0-rc.1, <2.0.0-beta.3", ["1.0.0-rc.1", "1.0.0-rc.2", "1.5.0", "2.0.0-alpha", "2.0.0-beta.2", "2.0.0-0"],
     ["1.0.0-beta", "1.5.0-rc.1", "2.0.0-beta.3", "2.0.0", "1.0.0-alpha"]),
    (">1.0.0-alpha.1", ["1.0.0-alpha.2", "1.0.0-beta", "1.0.0", "3.0.0"], ["1.0.0-alpha.1", "1.0.0-alpha", "1.0.1-alpha.2"]),
    ("<=2.0.0-rc.1", ["2.0.0-rc.1", "2.0.0-beta", "1.0.0"], ["2.0.0-rc.2", "2.0.0", "1.9.0-rc.1"]),
    ("^1.0.0,<1.4.0", ["1.0.0", "1.3.9"], ["1.4.0", "0.9.0"]),
    (">=1.1.0, ~1.2.0", ["1.2.0", "1.2.7"], ["1.1.5", "1.3.0"]),
    ("^1.2.3, ^1.4.0", ["1.4.0", "1.8.2"], ["1.3.0", "2.0.0"]),
    ("*, <2.0.0", ["1.0.0"], ["2.0.0", "1.0.0-rc.1"]),
    ("  ^1.2.3  ,  <1.5.0 ", ["1.4.9"], ["1.5.0"]),
    (">=1.0.0,<1.0.0", [], ["1.0.0", "0.9.0"]),
]

MATCH_PARAMS = [(spec, v) for spec, yes, _ in CASES for v in yes]
NO_MATCH_PARAMS = [(spec, v) for spec, _, no in CASES for v in no]


@pytest.mark.parametrize("spec, version", MATCH_PARAMS)
def test_hidden_matches(spec, version):
    assert satisfies(version, spec) is True


@pytest.mark.parametrize("spec, version", NO_MATCH_PARAMS)
def test_hidden_does_not_match(spec, version):
    assert satisfies(version, spec) is False


@pytest.mark.parametrize("spec, version", MATCH_PARAMS + NO_MATCH_PARAMS)
def test_hidden_resolve_agrees_with_satisfies(spec, version):
    expected = version if (spec, version) in MATCH_PARAMS else None
    assert resolve(spec, [version]) == expected


def test_hidden_issue_resolve_examples():
    assert resolve("^1.2.0", ["1.2.0", "1.9.3", "1.10.0-rc.1", "2.0.0"]) == "1.9.3"
    assert resolve("~0.4.1", ["0.4.0", "0.5.0"]) is None


def test_hidden_resolve_picks_highest_by_precedence():
    versions = ["1.9.0", "1.10.0", "1.2.0", "2.0.0-rc.1", "1.10.0-rc.3", "0.9.0"]
    assert resolve("^1.0.0", versions) == "1.10.0"
    assert resolve(">=1.0.0,<1.10.0", versions) == "1.9.0"
    assert resolve("~1.10.0-rc.1", versions) == "1.10.0"
    assert resolve("~1.10.0-rc.1", ["1.10.0-rc.3", "1.10.0-rc.10", "1.10.0-rc.2"]) == "1.10.0-rc.10"
    assert resolve("<2.0.0", versions) == "1.10.0"
    assert resolve(">1.0.0", versions) == "1.10.0"


def test_hidden_resolve_prerelease_only_with_opt_in():
    versions = ["1.0.0", "1.1.0-beta.1", "1.1.0-beta.2"]
    assert resolve("^1.0.0", versions) == "1.0.0"
    assert resolve("^1.1.0-beta.1", versions) == "1.1.0-beta.2"
    assert resolve(">=1.1.0-beta.1", versions) == "1.1.0-beta.2"
    assert resolve("*", versions) == "1.0.0"


def test_hidden_resolve_zero_major_caret():
    versions = ["0.1.0", "0.1.5", "0.2.0", "0.2.4", "0.3.0", "1.0.0"]
    assert resolve("^0.1.0", versions) == "0.1.5"
    assert resolve("^0.2.1", versions) == "0.2.4"
    assert resolve("^0.0.1", versions) is None
    assert resolve("~0.1.2", versions) == "0.1.5"


def test_hidden_resolve_returns_given_string():
    versions = ["1.2.3", "1.4.0"]
    result = resolve("^1.0.0", versions)
    assert result == "1.4.0" and isinstance(result, str)


INVALID = [
    "",
    "   ",
    "1.2",
    "^1.2",
    "~1",
    "1.x",
    "1.2.x",
    ">= 1.0.0",
    "=>1.0.0",
    ">=1.0.0,",
    ",1.0.0",
    "1.0.0,,2.0.0",
    "1.0.0 - 2.0.0",
    "1.0.0 || 2.0.0",
    "^*",
    "latest",
    "v1.2.3",
    "^^1.2.3",
    "<>1.0.0",
    ">=01.0.0",
]


@pytest.mark.parametrize("spec", INVALID)
def test_hidden_invalid_spec_satisfies(spec):
    with pytest.raises(ValueError):
        satisfies("1.0.0", spec)


@pytest.mark.parametrize("spec", INVALID)
def test_hidden_invalid_spec_resolve_even_when_empty(spec):
    with pytest.raises(ValueError):
        resolve(spec, [])
    with pytest.raises(ValueError):
        resolve(spec, ["1.0.0", "2.0.0"])


def test_hidden_pin_with_ranges():
    index = {
        "cli-kit": ["1.4.1", "1.4.2", "1.5.0", "2.0.0"],
        "colors": ["0.1.0", "0.1.4", "0.2.0"],
        "http": ["3.0.0-rc.1", "2.9.9", "2.10.0"],
    }
    manifest = {"cli-kit": "~1.4.0", "colors": "^0.1.0", "http": ">=2.0.0,<4.0.0"}
    assert pin(manifest, index) == {"cli-kit": "1.4.2", "colors": "0.1.4", "http": "2.10.0"}


def test_hidden_pin_range_unresolvable():
    with pytest.raises(ResolutionError) as info:
        pin({"colors": "^0.3.0", "abc": "*"}, {"colors": ["0.2.0", "1.0.0"], "abc": ["1.0.0"]})
    assert info.value.package == "colors"
    assert info.value.spec == "^0.3.0"
