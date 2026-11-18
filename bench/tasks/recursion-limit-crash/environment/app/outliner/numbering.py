"""Hierarchical section numbers: 1, 1.1, 1.2, 2, 2.1.1, ..."""


def section_numbers(doc):
    """Map ``id(section)`` to its number string for every section of ``doc``."""
    numbers = {}

    def visit(sections, prefix):
        for index, section in enumerate(sections, 1):
            number = f"{prefix}{index}"
            numbers[id(section)] = number
            visit(section.children, number + ".")

    visit(doc.sections, "")
    return numbers
