"""Writes a ``Document`` back out in the outline format (``parse`` reads it back)."""

from ..traversal import iter_levels


def to_outline(doc):
    lines = [f"%{key} {value}" for key, value in doc.meta.items()]
    for level, section in iter_levels(doc.sections, 0):
        pad = "  " * level
        title = section.title
        if section.id:
            title += f" {{#{section.id}}}"
        lines.append(pad + title)
        for line in section.body:
            lines.append(f"{pad}  | {line}")
    return "".join(line + "\n" for line in lines)
