"""outliner: nested documents from indented outline files, rendered to HTML, Markdown,
a table of contents, a flat index, or back to the outline format."""

from .anchors import assign_anchors, slugify
from .errors import OutlineError
from .model import Document, Section
from .numbering import section_numbers
from .parser import parse
from .render import (FlatRow, TocEntry, flatten, render_flat, render_html, render_markdown,
                     render_toc, to_outline, toc_entries)
from .stats import render_stats, stats
from .transform import prune, strip_bodies

__all__ = [
    "Document", "FlatRow", "OutlineError", "Section", "TocEntry", "assign_anchors",
    "flatten", "parse", "prune", "render_flat", "render_html", "render_markdown",
    "render_stats", "render_toc", "section_numbers", "slugify", "stats", "strip_bodies",
    "to_outline", "toc_entries",
]
