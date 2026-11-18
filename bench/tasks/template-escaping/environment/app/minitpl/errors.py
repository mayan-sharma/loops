class TemplateError(Exception):
    """A template that cannot be parsed or rendered."""


class UndefinedError(TemplateError):
    """A variable or dotted lookup that does not resolve."""
