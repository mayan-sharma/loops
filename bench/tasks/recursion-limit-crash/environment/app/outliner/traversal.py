"""Generic walks over a list of sibling sections."""


def iter_levels(sections, level=1):
    """Yield ``(level, section)`` for every section in document order.

    Top-level sections are level 1, their children level 2, and so on.
    """
    for section in sections:
        yield level, section
        yield from iter_levels(section.children, level + 1)


def iter_with_parent(sections, parent=None, level=1):
    """Yield ``(level, section, parent)`` in document order; ``parent`` is None at the top."""
    for section in sections:
        yield level, section, parent
        yield from iter_with_parent(section.children, section, level + 1)
