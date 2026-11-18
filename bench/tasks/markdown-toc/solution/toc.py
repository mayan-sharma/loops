"""Heading ids and the ``[[toc]]`` table of contents."""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field

from .blocks import Block, Heading
from .inline import escape, escape_attr, render_inline

TOC_LEVELS = (2, 3, 4)
_TAG = re.compile(r"<[^>]+>")
_NON_ALNUM = re.compile(r"[^a-z0-9]+")


def plain_text(markdown: str) -> str:
    """Heading text as displayed: inline markup removed, entities decoded."""
    return html.unescape(_TAG.sub("", render_inline(markdown)))


def slugify(text: str) -> str:
    slug = _NON_ALNUM.sub("-", text.lower()).strip("-")
    return slug or "section"


def assign_ids(blocks: list[Block]) -> dict[int, str]:
    """Map the index of every heading block to a unique id."""
    used: set[str] = set()
    ids: dict[int, str] = {}
    for index, block in enumerate(blocks):
        if not isinstance(block, Heading):
            continue
        base = slugify(plain_text(block.text))
        slug, n = base, 1
        while slug in used:
            slug = f"{base}-{n}"
            n += 1
        used.add(slug)
        ids[index] = slug
    return ids


@dataclass
class _Node:
    level: int
    anchor: str
    text: str
    children: list["_Node"] = field(default_factory=list)


def _render_list(nodes: list[_Node]) -> str:
    lines = ["<ul>"]
    for node in nodes:
        link = f'<li><a href="#{escape_attr(node.anchor)}">{escape(node.text)}</a>'
        if node.children:
            lines += [link, _render_list(node.children), "</li>"]
        else:
            lines.append(link + "</li>")
    lines.append("</ul>")
    return "\n".join(lines)


def render_toc(blocks: list[Block], ids: dict[int, str]) -> str:
    """The ``<nav class="toc">`` element for the h2-h4 headings, or "" if there are none."""
    roots: list[_Node] = []
    stack: list[_Node] = []
    for index, block in enumerate(blocks):
        if not isinstance(block, Heading) or block.level not in TOC_LEVELS:
            continue
        node = _Node(block.level, ids[index], plain_text(block.text))
        while stack and stack[-1].level >= node.level:
            stack.pop()
        (stack[-1].children if stack else roots).append(node)
        stack.append(node)
    if not roots:
        return ""
    return '<nav class="toc">\n' + _render_list(roots) + "\n</nav>"
