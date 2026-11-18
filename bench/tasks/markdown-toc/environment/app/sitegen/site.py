"""Build a directory of markdown files into a directory of HTML pages."""

from __future__ import annotations

from pathlib import Path

from .blocks import Heading, parse
from .inline import escape
from .render import render_blocks

TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{title}</title>
<link rel="stylesheet" href="{root}style.css">
</head>
<body>
<main>
{body}</main>
</body>
</html>
"""


def page_title(blocks, fallback: str) -> str:
    """The text of the first level-1 heading, else ``fallback``."""
    for block in blocks:
        if isinstance(block, Heading) and block.level == 1:
            return block.text
    return fallback


def build_page(text: str, fallback_title: str, root: str = "") -> str:
    """Render one markdown document as a complete HTML page."""
    blocks = parse(text)
    return TEMPLATE.format(
        title=escape(page_title(blocks, fallback_title)),
        root=root,
        body=render_blocks(blocks),
    )


def build_site(src, out) -> list[Path]:
    """Render every ``*.md`` under ``src`` to the same relative path under ``out``.

    Returns the written files, sorted.
    """
    src, out = Path(src), Path(out)
    if not src.is_dir():
        raise FileNotFoundError(f"source directory not found: {src}")
    written: list[Path] = []
    for md in sorted(src.rglob("*.md")):
        rel = md.relative_to(src)
        target = (out / rel).with_suffix(".html")
        target.parent.mkdir(parents=True, exist_ok=True)
        root = "../" * (len(rel.parts) - 1)
        page = build_page(md.read_text(encoding="utf-8"), rel.stem, root)
        target.write_text(page, encoding="utf-8")
        written.append(target)
    return written
