import pytest

from pkgpin import InvalidVersion, Version


def test_hidden_parse_and_str():
    v = Version.parse("1.20.3-rc.1")
    assert (v.major, v.minor, v.patch, v.prerelease) == (1, 20, 3, ("rc", "1"))
    assert str(v) == "1.20.3-rc.1"
    assert not Version.parse("0.0.0").is_prerelease


@pytest.mark.parametrize("bad", ["1.2", "1.2.3.4", "01.2.3", "1.2.3-", "1.2.3-01", "v1.2.3", "1.2.x", ""])
def test_hidden_invalid(bad):
    with pytest.raises(InvalidVersion):
        Version.parse(bad)


def test_hidden_ordering_follows_semver():
    ordered = [
        "1.0.0-alpha",
        "1.0.0-alpha.1",
        "1.0.0-alpha.beta",
        "1.0.0-beta",
        "1.0.0-beta.2",
        "1.0.0-beta.11",
        "1.0.0-rc.1",
        "1.0.0",
        "1.0.1",
        "1.10.0",
        "2.0.0",
    ]
    parsed = [Version.parse(v) for v in ordered]
    assert sorted(reversed(parsed)) == parsed
