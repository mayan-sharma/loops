"""Exception hierarchy.

Anything derived from :class:`SpendwiseError` is a user-facing problem: the CLI
prints it as ``error: <message>`` on stderr and exits with status 1. Other
exceptions are bugs and are allowed to propagate.
"""


class SpendwiseError(Exception):
    """Base class for errors that are reported to the user."""


class ValidationError(SpendwiseError):
    """Input that does not satisfy the rules (bad date, unknown category, ...)."""


class NotFoundError(SpendwiseError):
    """A referenced record does not exist."""


class StorageError(SpendwiseError):
    """A data file is missing, unreadable or malformed."""

    def __init__(self, path, reason: str) -> None:
        super().__init__(f"{path}: {reason}")
        self.path = path
        self.reason = reason
