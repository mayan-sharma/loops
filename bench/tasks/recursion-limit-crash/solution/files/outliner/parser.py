"""Reads the indented outline format into a ``Document``.

    %title Team handbook
    # comments and blank lines are ignored
    Introduction {#intro}
      | Body text belongs to the section above it,
      | indented one level deeper and prefixed with "| ".
      Goals
      Non-goals
    Process

Each level of nesting is two spaces. ``{#id}`` at the end of a title sets the section's
explicit id. ``%key value`` lines before the first section are document metadata.
"""

import re
from collections import namedtuple

from .errors import OutlineError
from .model import Document, Section

Line = namedtuple("Line", "number level kind text")  # kind: "section" or "body"

_TITLE_WITH_ID = re.compile(r"^(.*?)\s*\{#([A-Za-z0-9_-]+)\}$")


def parse(text):
    """Parse outline ``text``; raises ``OutlineError`` for malformed input."""
    meta, lines = _tokenize(text)
    doc = Document(meta=meta)
    open_sections = []  # open_sections[i] is the most recent section at level i
    for line in lines:
        if line.kind == "body":
            if not open_sections:
                raise OutlineError(line.number, "body text must follow a section")
            level = len(open_sections) - 1
            if line.level != level + 1:
                raise OutlineError(
                    line.number,
                    f"body text must be indented one level below its section (level {level + 1})",
                )
            open_sections[-1].body.append(line.text)
            continue
        if not open_sections and line.level != 0:
            raise OutlineError(line.number, "the first section must not be indented")
        deepest = len(open_sections) - 1
        if line.level > deepest + 1:
            raise OutlineError(
                line.number, f"indentation jumps from level {deepest} to level {line.level}"
            )
        section = _make_section(line)
        del open_sections[line.level:]
        if open_sections:
            open_sections[-1].children.append(section)
        else:
            doc.sections.append(section)
        open_sections.append(section)
    return doc


def _tokenize(text):
    meta = {}
    lines = []
    for number, raw in enumerate(text.splitlines(), 1):
        raw = raw.rstrip()
        stripped = raw.lstrip(" ")
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("\t"):
            raise OutlineError(number, "tab in indentation")
        indent = len(raw) - len(stripped)
        if stripped.startswith("%"):
            if lines:
                raise OutlineError(number, "metadata must come before the first section")
            if indent:
                raise OutlineError(number, "metadata must not be indented")
            key, _, value = stripped[1:].partition(" ")
            if not key:
                raise OutlineError(number, "empty metadata key")
            meta[key] = value.strip()
            continue
        if indent % 2:
            raise OutlineError(number, "indentation must be a multiple of 2 spaces")
        level = indent // 2
        if stripped.startswith("|"):
            body = stripped[1:]
            if body.startswith(" "):
                body = body[1:]
            lines.append(Line(number, level, "body", body))
        else:
            lines.append(Line(number, level, "section", stripped))
    return meta, lines


def _make_section(line):
    match = _TITLE_WITH_ID.match(line.text)
    if match:
        title, section_id = match.group(1), match.group(2)
    else:
        title, section_id = line.text, None
    if not title:
        raise OutlineError(line.number, "empty section title")
    return Section(title, id=section_id)
