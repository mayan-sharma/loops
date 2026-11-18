"""Generic walks over a list of sibling sections (explicit stacks, any depth)."""


def iter_levels(sections, level=1):
    """Yield ``(level, section)`` for every section in document order.

    Top-level sections are level 1, their children level 2, and so on.
    """
    for level, section, _ in iter_with_parent(sections, None, level):
        yield level, section


def iter_with_parent(sections, parent=None, level=1):
    """Yield ``(level, section, parent)`` in document order; ``parent`` is None at the top."""
    stack = [(level, section, parent) for section in reversed(sections)]
    while stack:
        item = stack.pop()
        yield item
        item_level, section, _ = item
        for child in reversed(section.children):
            stack.append((item_level + 1, child, section))
