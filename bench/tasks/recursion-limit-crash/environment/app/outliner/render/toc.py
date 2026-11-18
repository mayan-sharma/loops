"""Table of contents."""

from collections import namedtuple

from ..anchors import assign_anchors

TocEntry = namedtuple("TocEntry", "level number title anchor")


def toc_entries(doc, max_depth=None):
    """One ``TocEntry`` per section in document order, down to ``max_depth`` levels."""
    anchors = assign_anchors(doc)
    entries = []

    def visit(sections, prefix, level):
        if max_depth is not None and level > max_depth:
            return
        for index, section in enumerate(sections, 1):
            number = f"{prefix}{index}"
            entries.append(TocEntry(level, number, section.title, anchors[id(section)]))
            visit(section.children, number + ".", level + 1)

    visit(doc.sections, "", 1)
    return entries


def render_toc(doc, max_depth=None):
    """The contents as text: two spaces of indent per level below the first, the number,
    a space, the title."""
    lines = ["  " * (entry.level - 1) + f"{entry.number} {entry.title}"
             for entry in toc_entries(doc, max_depth)]
    return "".join(line + "\n" for line in lines)
