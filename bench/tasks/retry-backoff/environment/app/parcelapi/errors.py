"""Exceptions raised by the parcel API client."""

from __future__ import annotations


class ParcelApiError(Exception):
    """Base class for everything the client raises."""


class ConnectionFailed(ParcelApiError):
    """The request never got an HTTP response (DNS, refused connection, timeout...)."""


class ApiError(ParcelApiError):
    """The API answered with an error status."""

    def __init__(self, status: int, message: str = "") -> None:
        super().__init__(f"HTTP {status}: {message}" if message else f"HTTP {status}")
        self.status = status
        self.message = message


class NotFoundError(ApiError):
    """404: the shipment or tracking number does not exist."""


class TransientError(ApiError):
    """429, 502, 503 or 504: the same request may succeed if sent again later."""


TRANSIENT_STATUSES = frozenset({429, 502, 503, 504})


def error_for(status: int, message: str = "") -> ApiError:
    if status == 404:
        return NotFoundError(status, message)
    if status in TRANSIENT_STATUSES:
        return TransientError(status, message)
    return ApiError(status, message)
