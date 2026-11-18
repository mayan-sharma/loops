"""Split markdown source into block tokens.

Supported blocks: ATX headings (``#`` to ``######``), paragraphs, fenced code blocks
(three or more backticks, optional language), ``-``/``*`` and ``1.`` lists (one level,
indented continuation lines allowed), horizontal rules (``---``, ``***``) and a
``[[toc]]`` line, which marks where the table of contents goes.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_FENCE = re.compile(r"^(`{3,})\s*([\w+-]*)\s*$")
_HEADING = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t]*$")
_RULE = re.compile(r"^(?:-{3,}|\*{3,})\s*$")
_BULLET = re.compile(r"^[-*][ \t]+(.*)$")
_NUMBERED = re.compile(r"^\d+\.[ \t]+(.*)$")


@dataclass
class Heading:
    level: int
    text: str


@dataclass
class Paragraph:
    lines: list[str]


@dataclass
class CodeBlock:
    lang: str
    lines: list[str]


@dataclass
class ListBlock:
    ordered: bool
    items: list[str] = field(default_factory=list)


@dataclass
class Rule:
    pass


@dataclass
class Toc:
    """Placeholder for the table of contents (a ``[[toc]]`` line)."""


TOC_MARKER = "[[toc]]"

Block = Heading | Paragraph | CodeBlock | ListBlock | Rule | Toc


def _list_item(line: str) -> tuple[bool, str] | None:
    match = _BULLET.match(line)
    if match:
        return False, match.group(1).strip()
    match = _NUMBERED.match(line)
    if match:
        return True, match.group(1).strip()
    return None


def parse(text: str) -> list[Block]:
    """Parse markdown ``text`` into a list of blocks."""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    blocks: list[Block] = []
    para: list[str] = []
    current_list: ListBlock | None = None

    def flush() -> None:
        nonlocal para, current_list
        if para:
            blocks.append(Paragraph(para))
            para = []
        if current_list is not None:
            blocks.append(current_list)
            current_list = None

    i = 0
    while i < len(lines):
        line = lines[i]
        fence = _FENCE.match(line)
        if fence:
            flush()
            ticks, lang = fence.groups()
            code: list[str] = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith(ticks):
                code.append(lines[i])
                i += 1
            blocks.append(CodeBlock(lang, code))
            i += 1  # skip the closing fence (or run off the end)
            continue

        if not line.strip():
            flush()
        elif line.strip() == TOC_MARKER:
            flush()
            blocks.append(Toc())
        elif (heading := _HEADING.match(line)) is not None:
            flush()
            blocks.append(Heading(len(heading.group(1)), heading.group(2)))
        elif _RULE.match(line):
            flush()
            blocks.append(Rule())
        elif (item := _list_item(line)) is not None:
            ordered, content = item
            if current_list is None or current_list.ordered != ordered:
                flush()
                current_list = ListBlock(ordered)
            current_list.items.append(content)
        elif current_list is not None and line.startswith(("  ", "\t")):
            current_list.items[-1] += " " + line.strip()
        else:
            if current_list is not None:
                flush()
            para.append(line.strip())
        i += 1

    flush()
    return blocks
