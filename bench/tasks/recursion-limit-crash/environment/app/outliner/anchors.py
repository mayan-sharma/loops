"""HTML anchors for sections: unique across a document, assigned in document order."""

import re

_NON_WORD = re.compile(r"[^a-z0-9]+")


def slugify(title):
    """``"Goals & non-goals"`` -> ``"goals-non-goals"``; ``"section"`` if nothing is left."""
    slug = _NON_WORD.sub("-", title.lower()).strip("-")
    return slug or "section"


def assign_anchors(doc):
    """Map ``id(section)`` to its anchor for every section of ``doc``.

    A section's anchor is its explicit id, or else the slug of its title. When that is
    already taken by an earlier section (in document order), ``-2``, ``-3``, ... is
    appended until it is unique.
    """
    used = set()
    anchors = {}

    def visit(section):
        base = section.id or slugify(section.title)
        anchor = base
        n = 2
        while anchor in used:
            anchor = f"{base}-{n}"
            n += 1
        used.add(anchor)
        anchors[id(section)] = anchor
        for child in section.children:
            visit(child)

    for section in doc.sections:
        visit(section)
    return anchors
