"""Exceptions shared across billkit. The CLI prints ``error: <message>`` and exits 1."""


class BillkitError(Exception):
    """Base class for expected, user-facing errors."""


class ValidationError(BillkitError):
    """Input (a month, a customer id, a data file) is malformed."""


class NotFoundError(BillkitError):
    """A referenced record does not exist."""


class DataError(BillkitError):
    """A data file is missing or cannot be parsed."""
