"""Shallow documents: output must stay exactly what the original implementation produced."""

import importlib.util
import json
from pathlib import Path

import pytest

import outliner
from outliner import OutlineError, parse

GOLDEN_DIR = Path(__file__).resolve().parent / "golden"
GOLDEN = json.loads((GOLDEN_DIR / "golden.json").read_text(encoding="utf-8"))
NAMES = sorted(GOLDEN)


def load(name):
    return parse((GOLDEN_DIR / f"{name}.outline").read_text(encoding="utf-8"))


def outputs(doc):
    return {
        "html": outliner.render_html(doc),
        "html_numbered": outliner.render_html(doc, numbered=True),
        "md": outliner.render_markdown(doc),
        "toc": outliner.render_toc(doc),
        "toc_2": outliner.render_toc(doc, max_depth=2),
        "flat": outliner.render_flat(doc),
        "outline": outliner.to_outline(doc),
        "stats": outliner.stats(doc),
        "pruned_3_flat": outliner.render_flat(outliner.prune(doc, 3)),
        "stripped_md": outliner.render_markdown(outliner.strip_bodies(doc)),
        "count": doc.count(),
        "height": doc.height(),
        "walk": [s.title for s in doc.walk()],
    }


@pytest.mark.parametrize("name", NAMES)
def test_hidden_golden_outputs(name):
    got = outputs(load(name))
    for key, expected in GOLDEN[name].items():
        assert got[key] == expected, key


@pytest.mark.parametrize("name", NAMES)
def test_hidden_golden_round_trip_and_equality(name):
    doc = load(name)
    again = parse(outliner.to_outline(doc))
    assert again == doc
    assert doc.clone() == doc
    assert not (doc.clone() != doc)
    changed = doc.clone()
    list(changed.walk())[-1].title += "?"
    assert changed != doc


@pytest.mark.parametrize("name", NAMES)
def test_hidden_golden_toc_entries_and_flatten(name):
    doc = load(name)
    entries = outliner.toc_entries(doc)
    assert all(isinstance(e, outliner.TocEntry) for e in entries)
    assert "".join("  " * (e.level - 1) + f"{e.number} {e.title}\n" for e in entries) == GOLDEN[name]["toc"]
    rows = outliner.flatten(doc)
    assert all(isinstance(r, outliner.FlatRow) for r in rows)
    assert "".join(f"{r.level}\t{r.anchor}\t{r.parent or '-'}\t{r.title}\n" for r in rows) == GOLDEN[name]["flat"]
    anchors = outliner.assign_anchors(doc)
    assert [anchors[id(s)] for s in doc.walk()] == [r.anchor for r in rows]


def test_hidden_reference_matches_golden():
    # deep_reference.py (used for the deep cases) agrees with the original output.
    spec = importlib.util.spec_from_file_location("deep_reference", GOLDEN_DIR.parent / "deep_reference.py")
    ref = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ref)
    for name in NAMES:
        doc = load(name)
        g = GOLDEN[name]
        assert ref.html(doc) == g["html"]
        assert ref.html(doc, numbered=True) == g["html_numbered"]
        assert ref.markdown(doc) == g["md"]
        assert ref.toc_text(doc) == g["toc"]
        assert ref.toc_text(doc, 2) == g["toc_2"]
        assert ref.flat_text(doc) == g["flat"]
        assert ref.outline(doc) == g["outline"]
        assert ref.stats(doc) == g["stats"]
        assert ref.flat_text(ref.ref_prune(doc, 3)) == g["pruned_3_flat"]
    small = 40
    for build in (ref.chain, ref.zigzag, ref.deep_file):
        doc = build(small)
        assert outliner.render_html(doc) == ref.html(doc)
        assert outliner.render_markdown(doc) == ref.markdown(doc)
        assert outliner.render_flat(doc) == ref.flat_text(doc)
        assert outliner.render_toc(doc) == ref.toc_text(doc)
        assert outliner.to_outline(doc) == ref.outline(doc)
        assert outliner.stats(doc) == ref.stats(doc)
    assert outliner.to_outline(ref.deep_file(small)) == ref.deep_file_text(small)


@pytest.mark.parametrize("text, message", [
    ("A\n   B\n", "line 2: indentation must be a multiple of 2 spaces"),
    ("A\n    B\n", "line 2: indentation jumps from level 0 to level 2"),
    ("A\n  B\n    C\n        D\n", "line 4: indentation jumps from level 2 to level 4"),
    ("  A\n", "line 1: the first section must not be indented"),
    ("%t x\n\n  A\n", "line 3: the first section must not be indented"),
    ("| body\n", "line 1: body text must follow a section"),
    ("A\n| body\n", "line 2: body text must be indented one level below its section (level 1)"),
    ("A\n  B\n  | late body\n", "line 3: body text must be indented one level below its section (level 2)"),
    ("A\n  B\n    | ok\n  | late\n", "line 4: body text must be indented one level below its section (level 2)"),
    ("A\n  B\n    C\n| top body\n", "line 4: body text must be indented one level below its section (level 3)"),
    ("A\n  B\n      | deep body\n", "line 3: body text must be indented one level below its section (level 2)"),
    ("A\n\tB\n", "line 2: tab in indentation"),
    ("A\n%title late\n", "line 2: metadata must come before the first section"),
    ("  %title x\nA\n", "line 1: metadata must not be indented"),
    ("% x\n", "line 1: empty metadata key"),
    ("A\n  {#x}\n", "line 2: empty section title"),
    ("A\n  B\n      {#x}\n", "line 3: indentation jumps from level 1 to level 3"),
])
def test_hidden_parse_errors_unchanged(text, message):
    with pytest.raises(OutlineError) as info:
        parse(text)
    assert str(info.value) == message
    assert info.value.line == int(message.split(":")[0].split()[1])


def test_hidden_parse_details_unchanged():
    doc = parse("%a 1\n%b  two words \nX {#ex}\n  |\n  |no space\n  |  two spaces\n  Y{#why}\nZ {#bad id}\n")
    assert doc.meta == {"a": "1", "b": "two words"}
    x = doc.sections[0]
    assert (x.title, x.id, x.body) == ("X", "ex", ["", "no space", " two spaces"])
    assert (x.children[0].title, x.children[0].id) == ("Y", "why")
    assert (doc.sections[1].title, doc.sections[1].id) == ("Z {#bad id}", None)
    assert parse("") == outliner.Document()
    assert parse("# only a comment\n\n") == outliner.Document()


def test_hidden_empty_document_renders():
    doc = outliner.Document()
    assert outliner.render_html(doc) == "<article>\n</article>\n"
    assert outliner.render_markdown(doc) == "\n"
    assert outliner.render_toc(doc) == ""
    assert outliner.render_flat(doc) == ""
    assert outliner.to_outline(doc) == ""
    assert doc.count() == 0 and doc.height() == 0 and list(doc.walk()) == []
    assert outliner.toc_entries(load("handbook"), max_depth=0) == []
    with pytest.raises(ValueError):
        outliner.prune(load("handbook"), 0)
