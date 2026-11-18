"""Table of contents."""

from collections import namedtuple

from ..anchors import assign_anchors

TocEntry = namedtuple("TocEntry", "level number title anchor")


def toc_entries(doc, max_depth=None):
    """One ``TocEntry`` per section in document order, down to ``max_depth`` levels."""
    anchors = assign_anchors(doc)
    entries = []
    if max_depth is not None and max_depth < 1:
        return entries
    stack = [(section, str(index), 1) for index, section in enumerate(doc.sections, 1)]
    stack.reverse()
    while stack:
        section, number, level = stack.pop()
        entries.append(TocEntry(level, number, section.title, anchors[id(section)]))
        if max_depth is not None and level + 1 > max_depth:
            continue
        for index in range(len(section.children), 0, -1):
            stack.append((section.children[index - 1], f"{number}.{index}", level + 1))
    return entries


def render_toc(doc, max_depth=None):
    """The contents as text: two spaces of indent per level below the first, the number,
    a space, the title."""
    lines = ["  " * (entry.level - 1) + f"{entry.number} {entry.title}"
             for entry in toc_entries(doc, max_depth)]
    return "".join(line + "\n" for line in lines)
