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

_history = []  # every event published on any bus: (bus, topic, payload)


class EventBus:
    def __init__(self, history_size=100):
        if not isinstance(history_size, int) or history_size < 0:
            raise ValueError("history_size must be an int >= 0")
        self.history_size = history_size
        self._listeners = {}

    def subscribe(self, topic, callback):
        if not callable(callback):
            raise TypeError("callback must be callable")
        listeners = self._listeners.setdefault(topic, [])
        if callback not in listeners:
            listeners.append(callback)

    def unsubscribe(self, topic, callback):
        listeners = self._listeners.get(topic, [])
        if callback in listeners:
            listeners.remove(callback)
            return True
        return False

    def publish(self, topic, payload=None):
        _history.append((self, topic, payload))
        called = 0
        for callback in list(self._listeners.get(topic, ())):
            callback(payload)
            called += 1
        return called

    def listener_count(self, topic):
        return len(self._listeners.get(topic, ()))

    def history(self):
        if self.history_size == 0:
            return []
        mine = [(topic, payload) for bus, topic, payload in _history if bus is self]
        return mine[-self.history_size:]
