"""Inline markup: `code`, **bold**, *emphasis* and [links](url)."""

from __future__ import annotations

import html
import re

_CODE = re.compile(r"`([^`]+)`")
_LINK = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")
_BOLD = re.compile(r"\*\*(.+?)\*\*")
_EM = re.compile(r"(?<![*\w])\*(?![*\s])(.+?)(?<![*\s])\*(?![*\w])")


def escape(text: str) -> str:
    """Escape ``&``, ``<`` and ``>`` for HTML text content."""
    return html.escape(text, quote=False)


def escape_attr(text: str) -> str:
    """Escape a value for use inside a double-quoted HTML attribute."""
    return html.escape(text, quote=True)


def _link(match: re.Match) -> str:
    url = html.unescape(match.group(2))
    return f'<a href="{escape_attr(url)}">{match.group(1)}</a>'


def _span(text: str) -> str:
    text = escape(text)
    text = _LINK.sub(_link, text)
    text = _BOLD.sub(r"<strong>\1</strong>", text)
    text = _EM.sub(r"<em>\1</em>", text)
    return text


def render_inline(text: str) -> str:
    """Render one line (or a joined paragraph) of inline markdown to HTML.

    Code spans are literal: nothing inside backticks is interpreted.
    """
    out: list[str] = []
    pos = 0
    for match in _CODE.finditer(text):
        out.append(_span(text[pos : match.start()]))
        out.append(f"<code>{escape(match.group(1))}</code>")
        pos = match.end()
    out.append(_span(text[pos:]))
    return "".join(out)
