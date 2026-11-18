"""HTML rendering: nested ``<section>`` elements inside one ``<article>``."""

from html import escape

from ..anchors import assign_anchors
from ..numbering import section_numbers

_CLOSE = object()


def render_html(doc, *, numbered=False):
    """The document as HTML.

    The ``title`` metadata becomes an ``<h1>`` header; a level-N section gets an
    ``<h{N+1}>`` heading (capped at ``<h6>``); each body line is one ``<p>``. With
    ``numbered=True`` headings start with the section number (``1.2 Goals``).
    """
    anchors = assign_anchors(doc)
    numbers = section_numbers(doc) if numbered else None
    out = ["<article>\n"]
    title = doc.meta.get("title")
    if title:
        out.append(f"<header><h1>{escape(title)}</h1></header>\n")

    stack = [(section, 1) for section in reversed(doc.sections)]
    while stack:
        item = stack.pop()
        if item is _CLOSE:
            out.append("</section>\n")
            continue
        section, level = item
        tag = f"h{min(level + 1, 6)}"
        heading = escape(section.title)
        if numbers is not None:
            heading = f"{numbers[id(section)]} {heading}"
        out.append(f'<section id="{anchors[id(section)]}">\n')
        out.append(f"<{tag}>{heading}</{tag}>\n")
        for line in section.body:
            out.append(f"<p>{escape(line)}</p>\n")
        stack.append(_CLOSE)
        for child in reversed(section.children):
            stack.append((child, level + 1))
    out.append("</article>\n")
    return "".join(out)
