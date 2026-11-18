"""Errors that are reported to the user.

Every error the CLI shows as ``error: <message>`` (exit status 1) derives from
:class:`ShelfmateError`; anything else is a bug and gets a traceback.

An error raised with ``msg_id=`` (and placeholder values as keyword arguments) can be
shown in the user's language; ``str(exc)`` is always the English text.
"""


class ShelfmateError(Exception):
    """Base class for errors caused by the request or the data."""

    def __init__(self, message: str | None = None, *, msg_id: str | None = None, **params):
        if message is None:
            from shelfmate.i18n import ENGLISH

            message = ENGLISH(msg_id, **params)
        super().__init__(message)
        self.msg_id = msg_id
        self.params = params


class ValidationError(ShelfmateError):
    """The input is malformed or breaks a rule (bad ISBN, empty name, ...)."""


class NotFoundError(ShelfmateError):
    """A book or member that the request refers to does not exist."""


class LoanError(ShelfmateError):
    """A loan operation is not allowed (no copy left, limit reached, ...)."""


class StorageError(ShelfmateError):
    """A data file is missing, unreadable or malformed."""
