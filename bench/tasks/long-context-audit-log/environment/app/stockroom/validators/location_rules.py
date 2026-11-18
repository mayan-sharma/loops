"""Rules for locations."""

from __future__ import annotations

from stockroom.config import LOCATION_KINDS
from stockroom.errors import ValidationError
from stockroom.models import Location
from stockroom.validators.fields import parse_count, require_text


def clean_kind(value: str) -> str:
    kind = str(value).strip().lower()
    if kind not in LOCATION_KINDS:
        raise ValidationError(f"unknown location kind {value!r} (use one of: {', '.join(LOCATION_KINDS)})")
    return kind


def clean_capacity(value) -> int | None:
    if value is None:
        return None
    return parse_count(value, "capacity", minimum=1)


def clean_location(name, kind, capacity) -> dict:
    return {
        "name": require_text(name, "location name", max_length=60),
        "kind": clean_kind(kind),
        "capacity": clean_capacity(capacity),
    }


def check_capacity_change(location: Location, capacity: int | None, units_on_hand: int) -> None:
    """A location's capacity cannot drop below what it already holds."""
    if capacity is not None and capacity < units_on_hand:
        raise ValidationError(
            f"location {location.code} holds {units_on_hand} units; capacity {capacity} is too small"
        )
