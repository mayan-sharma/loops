"""Rules for item fields."""

from __future__ import annotations

from stockroom.errors import ValidationError
from stockroom.validators.fields import parse_cost, parse_count, require_text

UNITS = ("ea", "box", "pack", "kg", "m", "l")


def clean_category(value: str | None) -> str | None:
    """Categories are lower-case words; an empty value means "no category"."""
    if value is None:
        return None
    text = "-".join(str(value).strip().lower().split())
    return text or None


def clean_unit(value: str | None) -> str:
    unit = (value or "ea").strip().lower()
    if unit not in UNITS:
        raise ValidationError(f"unknown unit {value!r} (use one of: {', '.join(UNITS)})")
    return unit


def clean_new_item(name, unit_cost, category=None, unit=None, reorder_level=0) -> dict:
    """The clean editable fields of a new item."""
    return {
        "name": require_text(name, "name"),
        "category": clean_category(category),
        "unit": clean_unit(unit),
        "unit_cost": parse_cost(unit_cost),
        "reorder_level": parse_count(reorder_level, "reorder level"),
    }


def clean_item_changes(changes: dict) -> dict:
    """Validate the fields given to `item update`; fields that are None are left out.

    ``category`` may be given as an empty string to clear it.
    """
    clean = {}
    if changes.get("name") is not None:
        clean["name"] = require_text(changes["name"], "name")
    if changes.get("category") is not None:
        clean["category"] = clean_category(changes["category"])
    if changes.get("unit") is not None:
        clean["unit"] = clean_unit(changes["unit"])
    if changes.get("unit_cost") is not None:
        clean["unit_cost"] = parse_cost(changes["unit_cost"])
    if changes.get("reorder_level") is not None:
        clean["reorder_level"] = parse_count(changes["reorder_level"], "reorder level")
    unknown = set(changes) - {"name", "category", "unit", "unit_cost", "reorder_level"}
    if unknown:
        raise ValidationError(f"cannot change {', '.join(sorted(unknown))}")
    return clean
