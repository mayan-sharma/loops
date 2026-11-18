"""Markdown rendering: one heading per section, body lines as a paragraph."""

from ..traversal import iter_levels


def render_markdown(doc):
    """Blocks separated by blank lines: the ``title`` metadata as ``# title``, then each
    section as a heading with one ``#`` more than its level (at most six), followed by its
    body lines (one per line) when it has any."""
    blocks = []
    title = doc.meta.get("title")
    if title:
        blocks.append(f"# {title}")
    for level, section in iter_levels(doc.sections):
        blocks.append("#" * min(level + 1, 6) + " " + section.title)
        if section.body:
            blocks.append("\n".join(section.body))
    return "\n\n".join(blocks) + "\n"
