"""Document statistics."""

from .traversal import iter_levels


def stats(doc):
    """``{"sections", "max_depth", "leaves", "words"}`` for the whole document.

    ``words`` counts whitespace-separated words in titles and body lines.
    """
    totals = {"sections": 0, "max_depth": 0, "leaves": 0, "words": 0}
    for level, section in iter_levels(doc.sections):
        totals["sections"] += 1
        totals["max_depth"] = max(totals["max_depth"], level)
        if not section.children:
            totals["leaves"] += 1
        totals["words"] += len(section.title.split()) + sum(len(line.split()) for line in section.body)
    return totals


def render_stats(doc):
    s = stats(doc)
    return (f"sections: {s['sections']}\n"
            f"max depth: {s['max_depth']}\n"
            f"leaves: {s['leaves']}\n"
            f"words: {s['words']}\n")
