"""Document statistics."""


def stats(doc):
    """``{"sections", "max_depth", "leaves", "words"}`` for the whole document.

    ``words`` counts whitespace-separated words in titles and body lines.
    """

    def visit(section, level):
        result = {
            "sections": 1,
            "max_depth": level,
            "leaves": 0 if section.children else 1,
            "words": len(section.title.split()) + sum(len(line.split()) for line in section.body),
        }
        for child in section.children:
            sub = visit(child, level + 1)
            result["sections"] += sub["sections"]
            result["max_depth"] = max(result["max_depth"], sub["max_depth"])
            result["leaves"] += sub["leaves"]
            result["words"] += sub["words"]
        return result

    totals = {"sections": 0, "max_depth": 0, "leaves": 0, "words": 0}
    for section in doc.sections:
        sub = visit(section, 1)
        totals["sections"] += sub["sections"]
        totals["max_depth"] = max(totals["max_depth"], sub["max_depth"])
        totals["leaves"] += sub["leaves"]
        totals["words"] += sub["words"]
    return totals


def render_stats(doc):
    s = stats(doc)
    return (f"sections: {s['sections']}\n"
            f"max depth: {s['max_depth']}\n"
            f"leaves: {s['leaves']}\n"
            f"words: {s['words']}\n")
