"""Tree transformations. Each returns a new ``Document`` and leaves its input untouched."""

from .model import Document, Section


def _copy_tree(sections, max_depth=None, keep_body=True):
    def make(section):
        return Section(section.title, id=section.id, body=section.body if keep_body else ())

    copies = [make(section) for section in sections]
    stack = [(original, copy, 1) for original, copy in zip(sections, copies)]
    while stack:
        original, copy, level = stack.pop()
        if max_depth is not None and level >= max_depth:
            continue
        for child in original.children:
            child_copy = make(child)
            copy.children.append(child_copy)
            stack.append((child, child_copy, level + 1))
    return copies


def prune(doc, max_depth):
    """A copy of ``doc`` without the sections nested deeper than ``max_depth`` levels."""
    if max_depth < 1:
        raise ValueError("max_depth must be at least 1")
    return Document(_copy_tree(doc.sections, max_depth), meta=doc.meta)


def strip_bodies(doc):
    """A copy of ``doc`` with every section's body removed."""
    return Document(_copy_tree(doc.sections, keep_body=False), meta=doc.meta)
