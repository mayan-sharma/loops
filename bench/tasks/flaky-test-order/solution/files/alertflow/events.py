"""Alert events."""

from __future__ import annotations

from dataclasses import dataclass, field

from .severity import rank


@dataclass
class Event:
    kind: str
    message: str
    severity: str = "info"
    tags: list[str] = field(default_factory=list)
    attrs: dict[str, object] = field(default_factory=dict)

    def has_tag(self, tag: str) -> bool:
        return tag in self.tags


def make_event(kind, message, severity="info", tags=None, **attrs):
    """Build an Event.

    The event's tags are the given ``tags`` followed by ``"kind:<kind>"``; extra keyword
    arguments become ``attrs`` (used by templates, e.g. ``host="db-1"``).
    """
    rank(severity)  # validate
    tags = [*(tags or []), f"kind:{kind}"]
    return Event(kind=kind, message=message, severity=severity, tags=tags, attrs=dict(attrs))
