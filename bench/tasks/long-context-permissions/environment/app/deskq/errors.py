"""Exceptions shared by every layer of deskq.

Services raise these; the CLI turns them into an ``error: ...`` line on stderr and a
non-zero exit status (see ``deskq.cli.main``).
"""


class DeskqError(Exception):
    """Base class for errors caused by the user or the data, not by a bug."""


class ValidationError(DeskqError):
    """Input that does not make sense (bad priority, empty title, ...)."""


class NotFoundError(DeskqError):
    """A ticket, comment or user that does not exist."""


class TransitionError(ValidationError):
    """A status change the workflow does not allow."""


class StorageError(DeskqError):
    """The data files are missing, unreadable or malformed."""
