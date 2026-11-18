"""Copied from tests/test_parser.py in the repository."""

from pathlib import Path

import pytest

from outliner import Document, OutlineError, Section, parse, to_outline

EXAMPLE = Path.cwd() / "examples" / "handbook.outline"


def test_hidden_parse_example():
    doc = parse(EXAMPLE.read_text(encoding="utf-8"))
    assert doc.meta == {"title": "Team handbook", "owner": "Platform group"}
    assert [s.title for s in doc.sections] == ["Introduction", "How we work", "Appendix"]
    intro = doc.sections[0]
    assert intro.id == "intro"
    assert intro.body == ["Welcome to the platform team.", "Start here & ask questions <early>."]
    assert [c.title for c in intro.children] == ["Goals", "Non-goals"]
    assert doc.count() == 20
    assert doc.height() == 4


def test_hidden_parse_builds_same_tree_as_api():
    text = "A\n  | text\n  B {#bee}\n    C\n  D\nE\n"
    expected = Document([
        Section("A", body=["text"], children=[
            Section("B", id="bee", children=[Section("C")]),
            Section("D"),
        ]),
        Section("E"),
    ])
    assert parse(text) == expected


def test_hidden_round_trip():
    text = EXAMPLE.read_text(encoding="utf-8")
    doc = parse(text)
    assert parse(to_outline(doc)) == doc


def test_hidden_comments_and_blank_lines_ignored():
    assert parse("# hi\n\nA\n\n  # inner\n  B\n") == Document([Section("A", children=[Section("B")])])


@pytest.mark.parametrize("text, message", [
    ("A\n   B\n", "line 2: indentation must be a multiple of 2 spaces"),
    ("A\n    B\n", "line 2: indentation jumps from level 0 to level 2"),
    ("  A\n", "line 1: the first section must not be indented"),
    ("| body\n", "line 1: body text must follow a section"),
    ("A\n| body\n", "line 2: body text must be indented one level below its section (level 1)"),
    ("A\n\tB\n", "line 2: tab in indentation"),
    ("A\n%title late\n", "line 2: metadata must come before the first section"),
    ("A\n  {#x}\n", "line 2: empty section title"),
])
def test_hidden_errors(text, message):
    with pytest.raises(OutlineError) as info:
        parse(text)
    assert str(info.value) == message


def test_hidden_section_helpers():
    doc = parse("A\n  B\n    C\n  D\n")
    assert [s.title for s in doc.walk()] == ["A", "B", "C", "D"]
    assert doc.find("C") is doc.sections[0].children[0].children[0]
    assert doc.find("Z") is None
    copy = doc.clone()
    assert copy == doc and copy.sections[0] is not doc.sections[0]
    copy.sections[0].children[0].children[0].title = "X"
    assert copy != doc
