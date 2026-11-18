"""Flattened listing: one row per section with its level and parent, for indexing."""

from collections import namedtuple

from ..anchors import assign_anchors
from ..traversal import iter_with_parent

FlatRow = namedtuple("FlatRow", "level anchor parent title")


def flatten(doc):
    """``FlatRow``s in document order; ``parent`` is the parent's anchor (None at the top)."""
    anchors = assign_anchors(doc)
    return [
        FlatRow(level, anchors[id(section)],
                anchors[id(parent)] if parent is not None else None, section.title)
        for level, section, parent in iter_with_parent(doc.sections)
    ]


def render_flat(doc):
    """Tab-separated ``level, anchor, parent anchor (or -), title`` lines."""
    return "".join(f"{row.level}\t{row.anchor}\t{row.parent or '-'}\t{row.title}\n"
                   for row in flatten(doc))
