"""Filtering pipelines: an event passes a pipeline when it passes every filter."""

from __future__ import annotations

from collections.abc import Callable, Iterable

from .events import Event
from .severity import at_least

Filter = Callable[[Event], bool]


def severity_at_least(threshold: str) -> Filter:
    return lambda event: at_least(event.severity, threshold)


def has_tag(tag: str) -> Filter:
    return lambda event: event.has_tag(tag)


def kind_in(*kinds: str) -> Filter:
    wanted = set(kinds)
    return lambda event: event.kind in wanted


class Pipeline:
    """An ordered list of filters. A new pipeline has no filters and passes everything."""

    def __init__(self) -> None:
        self.filters: list[Filter] = []

    def add_filter(self, check: Filter) -> Pipeline:
        self.filters.append(check)
        return self

    def accepts(self, event: Event) -> bool:
        return all(check(event) for check in self.filters)

    def run(self, events: Iterable[Event]) -> list[Event]:
        return [event for event in events if self.accepts(event)]
