"""In-process publish/subscribe.

API
---
EventBus(history_size=100)
    A bus. `history_size` (an int >= 0) is how many published events the bus remembers.

bus.subscribe(topic, callback)
    Call `callback(payload)` for every event published on `topic`, in subscription order.
    Subscribing the same callback to the same topic again does nothing.
    Bound methods (`inspect.ismethod(callback)` is true, e.g. `widget.on_change`) are
    held weakly: subscribing one does not keep its object alive, and once the object
    has been garbage collected the subscription is gone (it is no longer called or
    counted). Every other callable (functions, lambdas, `functools.partial`, objects
    with `__call__`) is held strongly until it is unsubscribed.

bus.unsubscribe(topic, callback) -> bool
    Remove the subscription; True if there was one. Bound methods compare equal when
    they are the same function on the same object, so `bus.unsubscribe(t, obj.method)`
    works with a fresh bound method.

bus.publish(topic, payload=None) -> int
    Call the topic's callbacks with `payload`; returns how many were called. The event
    is recorded in the bus's history.

bus.listener_count(topic) -> int
    The number of live subscriptions for `topic`.

bus.history() -> list[tuple[str, object]]
    The last `history_size` events published on this bus, oldest first, as
    `(topic, payload)` pairs. The bus keeps no other record of published events.
"""

import inspect
import weakref
from collections import deque


class _Strong:
    """A strong reference with the same interface as weakref.WeakMethod."""

    __slots__ = ("callback",)

    def __init__(self, callback):
        self.callback = callback

    def __call__(self):
        return self.callback


def _ref(callback):
    if inspect.ismethod(callback):
        return weakref.WeakMethod(callback)
    return _Strong(callback)


class EventBus:
    def __init__(self, history_size=100):
        if not isinstance(history_size, int) or history_size < 0:
            raise ValueError("history_size must be an int >= 0")
        self.history_size = history_size
        self._listeners = {}
        self._history = deque(maxlen=history_size)

    def _live(self, topic):
        """The topic's live callbacks, dropping subscriptions whose object is gone."""
        refs = self._listeners.get(topic)
        if not refs:
            return []
        alive = [(ref, ref()) for ref in refs]
        refs[:] = [ref for ref, callback in alive if callback is not None]
        return [callback for _, callback in alive if callback is not None]

    def subscribe(self, topic, callback):
        if not callable(callback):
            raise TypeError("callback must be callable")
        if callback in self._live(topic):
            return
        self._listeners.setdefault(topic, []).append(_ref(callback))

    def unsubscribe(self, topic, callback):
        callbacks = self._live(topic)
        if callback not in callbacks:
            return False
        del self._listeners[topic][callbacks.index(callback)]
        return True

    def publish(self, topic, payload=None):
        self._history.append((topic, payload))
        callbacks = self._live(topic)
        for callback in callbacks:
            callback(payload)
        return len(callbacks)

    def listener_count(self, topic):
        return len(self._live(topic))

    def history(self):
        return list(self._history)
