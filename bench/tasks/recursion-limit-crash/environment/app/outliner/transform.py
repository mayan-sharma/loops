"""Tree transformations. Each returns a new ``Document`` and leaves its input untouched."""

from .model import Document, Section


def prune(doc, max_depth):
    """A copy of ``doc`` without the sections nested deeper than ``max_depth`` levels."""
    if max_depth < 1:
        raise ValueError("max_depth must be at least 1")

    def copy(section, level):
        children = [copy(child, level + 1) for child in section.children] if level < max_depth else []
        return Section(section.title, id=section.id, body=section.body, children=children)

    return Document([copy(section, 1) for section in doc.sections], meta=doc.meta)


def strip_bodies(doc):
    """A copy of ``doc`` with every section's body removed."""

    def copy(section):
        return Section(section.title, id=section.id,
                       children=[copy(child) for child in section.children])

    return Document([copy(section) for section in doc.sections], meta=doc.meta)
