"""Hierarchical section numbers: 1, 1.1, 1.2, 2, 2.1.1, ..."""


def section_numbers(doc):
    """Map ``id(section)`` to its number string for every section of ``doc``."""
    numbers = {}
    stack = [(section, str(index)) for index, section in enumerate(doc.sections, 1)]
    stack.reverse()
    while stack:
        section, number = stack.pop()
        numbers[id(section)] = number
        for index in range(len(section.children), 0, -1):
            stack.append((section.children[index - 1], f"{number}.{index}"))
    return numbers
