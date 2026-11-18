import pytest

from cfgkit import escape, parse_pointer, resolve, to_pointer


def test_hidden_escape():
    assert escape("a/b") == "a~1b"
    assert escape("m~n") == "m~0n"
    assert escape("~/") == "~0~1"
    assert escape(3) == "3"


def test_hidden_to_pointer():
    assert to_pointer([]) == ""
    assert to_pointer(["servers", 0, "a/b"]) == "/servers/0/a~1b"
    assert to_pointer([""]) == "/"


def test_hidden_parse_pointer_roundtrip():
    for tokens in [[], ["a"], ["a/b", "~", "0"], [""]]:
        assert parse_pointer(to_pointer(tokens)) == tokens


def test_hidden_parse_pointer_rejects_relative():
    with pytest.raises(ValueError):
        parse_pointer("a/b")


def test_hidden_resolve():
    doc = {"a": {"b/c": [10, 20]}, "": 1}
    assert resolve(doc, "") is doc
    assert resolve(doc, "/a/b~1c/1") == 20
    assert resolve(doc, "/") == 1


@pytest.mark.parametrize("pointer", ["/x", "/a/b~1c/2", "/a/b~1c/01", "/a/b~1c/-"])
def test_hidden_resolve_missing(pointer):
    with pytest.raises(KeyError):
        resolve({"a": {"b/c": [10, 20]}}, pointer)
