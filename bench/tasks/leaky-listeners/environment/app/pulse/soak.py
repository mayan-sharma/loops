"""Soak test: python -m pulse.soak [ROUNDS]

Simulates a long-running server: browser tabs open a dashboard, prices change, tabs
close. Afterwards nothing but the bus should be left, and the bus should remember at
most `history_size` events.
"""

import gc
import sys

from .bus import EventBus
from .dashboard import Dashboard
from .pricing import PriceBook


class Payload(dict):
    """An event payload (a dict subclass, so the garbage collector can count them)."""


def fake_loader(region, sku):
    return round(len(region) * 3.5 + sum(map(ord, sku)) / 100, 2)


def live(cls):
    return sum(1 for obj in gc.get_objects() if type(obj) is cls)


def main(argv):
    rounds = int(argv[0]) if argv else 2000
    bus = EventBus(history_size=50)
    for i in range(rounds):
        region = ("eu", "us", "apac")[i % 3]
        tab = Dashboard(bus, PriceBook(region, fake_loader), [f"SKU-{i % 40}", "SKU-1"])
        bus.publish("price.changed", Payload(region=region, sku="SKU-1"))
        bus.publish("prices.reloaded", Payload(region=region))
        del tab  # the tab is closed
    gc.collect()
    print(f"rounds: {rounds}")
    print(f"live dashboards: {live(Dashboard)}")
    print(f"live price books: {live(PriceBook)}")
    print(f"listeners: {bus.listener_count('price.changed') + bus.listener_count('prices.reloaded')}")
    print(f"history entries: {len(bus.history())}")
    print(f"payloads alive: {live(Payload)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
