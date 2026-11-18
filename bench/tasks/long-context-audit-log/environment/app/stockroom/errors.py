"""Errors raised by stockroom. The CLI prints ``error: <message>`` and exits 1 for all of them."""


class StockroomError(Exception):
    """Base class for every error a user can cause (bad input, missing records, ...)."""


class ValidationError(StockroomError):
    """Input that does not pass validation (bad SKU, negative cost, unknown kind, ...)."""


class NotFoundError(StockroomError):
    """An item or location that does not exist."""


class ConflictError(StockroomError):
    """Creating something that already exists."""


class StockError(StockroomError):
    """A stock operation that would break a rule: not enough on hand, location full, ..."""


class StorageError(StockroomError):
    """A data file that cannot be read or parsed."""
