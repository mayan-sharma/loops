"""Routing events to notification channels."""

from __future__ import annotations

from collections.abc import Callable

from .events import Event

Handler = Callable[[Event], object]

class UnknownChannel(LookupError):
    pass


class Dispatcher:
    """Maps channel names to handlers.

    Every dispatcher starts with one built-in channel, ``"log"``, which records a line
    per event in ``dispatcher.log``. Channels registered on a dispatcher belong to that
    dispatcher.
    """

    def __init__(self) -> None:
        self.log: list[str] = []
        self._handlers: dict[str, Handler] = {}
        self.register("log", self._log_handler)

    def _log_handler(self, event: Event) -> str:
        line = f"{event.severity.upper()} {event.kind}: {event.message}"
        self.log.append(line)
        return line

    def register(self, channel: str, handler: Handler) -> None:
        self._handlers[channel] = handler

    def unregister(self, channel: str) -> None:
        if channel == "log":
            raise ValueError("the log channel cannot be removed")
        self._handlers.pop(channel, None)

    def channels(self) -> list[str]:
        return sorted(self._handlers)

    def dispatch(self, channel: str, event: Event) -> object:
        try:
            handler = self._handlers[channel]
        except KeyError:
            raise UnknownChannel(channel) from None
        return handler(event)

    def broadcast(self, event: Event) -> dict[str, object]:
        """Send ``event`` to every channel; returns each handler's result by channel."""
        return {channel: self.dispatch(channel, event) for channel in self.channels()}
