"""Writes a ``Document`` back out in the outline format (``parse`` reads it back)."""


def to_outline(doc):
    lines = [f"%{key} {value}" for key, value in doc.meta.items()]

    def emit(section, level):
        pad = "  " * level
        title = section.title
        if section.id:
            title += f" {{#{section.id}}}"
        lines.append(pad + title)
        for line in section.body:
            lines.append(f"{pad}  | {line}")
        for child in section.children:
            emit(child, level + 1)

    for section in doc.sections:
        emit(section, 0)
    return "".join(line + "\n" for line in lines)
