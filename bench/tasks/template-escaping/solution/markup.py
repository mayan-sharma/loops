"""HTML escaping and strings that are already safe to insert."""


class Markup(str):
    """A string that must be inserted without escaping."""


def escape(text: str) -> str:
    """Escapes text for use in HTML element content and quoted attribute values."""
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&#x27;")
    )
