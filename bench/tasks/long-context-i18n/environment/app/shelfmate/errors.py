"""Errors that are reported to the user.

Every error the CLI shows as ``error: <message>`` (exit status 1) derives from
:class:`ShelfmateError`; anything else is a bug and gets a traceback.
"""


class ShelfmateError(Exception):
    """Base class for errors caused by the request or the data."""


class ValidationError(ShelfmateError):
    """The input is malformed or breaks a rule (bad ISBN, empty name, ...)."""


class NotFoundError(ShelfmateError):
    """A book or member that the request refers to does not exist."""


class LoanError(ShelfmateError):
    """A loan operation is not allowed (no copy left, limit reached, ...)."""


class StorageError(ShelfmateError):
    """A data file is missing, unreadable or malformed."""
