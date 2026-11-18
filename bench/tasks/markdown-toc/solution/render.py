"""Render block tokens to HTML."""

from __future__ import annotations

from .blocks import Block, CodeBlock, Heading, ListBlock, Paragraph, Rule, Toc, parse
from .inline import escape, escape_attr, render_inline
from .toc import assign_ids, render_toc


def render_heading(block: Heading, anchor: str | None = None) -> str:
    attr = f' id="{escape_attr(anchor)}"' if anchor else ""
    return f"<h{block.level}{attr}>{render_inline(block.text)}</h{block.level}>"


def render_code(block: CodeBlock) -> str:
    attr = f' class="language-{escape_attr(block.lang)}"' if block.lang else ""
    body = escape("\n".join(block.lines))
    return f"<pre><code{attr}>{body}</code></pre>"


def render_list(block: ListBlock) -> str:
    tag = "ol" if block.ordered else "ul"
    items = "\n".join(f"<li>{render_inline(item)}</li>" for item in block.items)
    return f"<{tag}>\n{items}\n</{tag}>"


def render_block(block: Block) -> str:
    if isinstance(block, Heading):
        return render_heading(block)
    if isinstance(block, Paragraph):
        return f"<p>{render_inline(chr(10).join(block.lines))}</p>"
    if isinstance(block, CodeBlock):
        return render_code(block)
    if isinstance(block, ListBlock):
        return render_list(block)
    if isinstance(block, Rule):
        return "<hr>"
    raise TypeError(f"unknown block: {block!r}")


def render_blocks(blocks: list[Block]) -> str:
    """Render blocks one per line; the result ends with a newline unless empty.

    Every heading gets an ``id``; each ``[[toc]]`` block becomes the table of contents
    (omitted when the document has no h2-h4 headings).
    """
    ids = assign_ids(blocks)
    toc = render_toc(blocks, ids)
    parts: list[str] = []
    for index, block in enumerate(blocks):
        if isinstance(block, Toc):
            if toc:
                parts.append(toc)
        elif isinstance(block, Heading):
            parts.append(render_heading(block, ids[index]))
        else:
            parts.append(render_block(block))
    return "\n".join(parts) + "\n" if parts else ""


def render(text: str) -> str:
    """Render a markdown document to an HTML fragment."""
    return render_blocks(parse(text))
