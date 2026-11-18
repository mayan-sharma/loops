"""Copied from tests/test_render.py in the repository."""

from outliner import (Document, Section, flatten, parse, prune, render_flat, render_html,
                      render_markdown, render_toc, stats, strip_bodies, toc_entries)

DOC_TEXT = """\
%title Notes
Intro
  | Hello & welcome.
  Goals
    Speed
  Goals
Intro
"""


def doc():
    return parse(DOC_TEXT)


def test_hidden_html():
    assert render_html(doc()) == (
        "<article>\n"
        "<header><h1>Notes</h1></header>\n"
        '<section id="intro">\n'
        "<h2>Intro</h2>\n"
        "<p>Hello &amp; welcome.</p>\n"
        '<section id="goals">\n'
        "<h3>Goals</h3>\n"
        '<section id="speed">\n'
        "<h4>Speed</h4>\n"
        "</section>\n"
        "</section>\n"
        '<section id="goals-2">\n'
        "<h3>Goals</h3>\n"
        "</section>\n"
        "</section>\n"
        '<section id="intro-2">\n'
        "<h2>Intro</h2>\n"
        "</section>\n"
        "</article>\n"
    )


def test_hidden_html_numbered_and_heading_cap():
    deep = Section("L1")
    node = deep
    for i in range(2, 8):
        node = node.add(Section(f"L{i}"))
    html = render_html(Document([deep]), numbered=True)
    assert "<h2>1 L1</h2>" in html
    assert "<h6>1.1.1.1.1 L5</h6>" in html
    assert "<h6>1.1.1.1.1.1.1 L7</h6>" in html


def test_hidden_markdown():
    assert render_markdown(doc()) == (
        "# Notes\n\n## Intro\n\nHello & welcome.\n\n### Goals\n\n#### Speed\n\n### Goals\n\n## Intro\n"
    )


def test_hidden_toc():
    assert render_toc(doc()) == "1 Intro\n  1.1 Goals\n    1.1.1 Speed\n  1.2 Goals\n2 Intro\n"
    assert [(e.number, e.anchor) for e in toc_entries(doc(), max_depth=2)] == [
        ("1", "intro"), ("1.1", "goals"), ("1.2", "goals-2"), ("2", "intro-2")]


def test_hidden_flat():
    rows = flatten(doc())
    assert [(r.level, r.anchor, r.parent) for r in rows] == [
        (1, "intro", None), (2, "goals", "intro"), (3, "speed", "goals"),
        (2, "goals-2", "intro"), (1, "intro-2", None)]
    assert render_flat(doc()).splitlines()[0] == "1\tintro\t-\tIntro"


def test_hidden_stats():
    assert stats(doc()) == {"sections": 5, "max_depth": 3, "leaves": 3, "words": 8}
    assert stats(Document()) == {"sections": 0, "max_depth": 0, "leaves": 0, "words": 0}


def test_hidden_prune_and_strip_leave_input_alone():
    original = doc()
    pruned = prune(original, 2)
    assert [s.title for s in pruned.walk()] == ["Intro", "Goals", "Goals", "Intro"]
    assert original.count() == 5
    stripped = strip_bodies(original)
    assert all(not s.body for s in stripped.walk())
    assert original.sections[0].body == ["Hello & welcome."]
