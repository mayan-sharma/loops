"""Errors raised while reading outline files."""


class OutlineError(Exception):
    """A malformed outline. ``line`` is the 1-based line number in the source text."""

    def __init__(self, line, message):
        super().__init__(f"line {line}: {message}")
        self.line = line
        self.message = message
