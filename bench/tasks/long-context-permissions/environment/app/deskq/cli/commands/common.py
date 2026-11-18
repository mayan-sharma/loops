"""Helpers shared by the command modules."""

from __future__ import annotations

import argparse

from deskq.errors import ValidationError


def ticket_id(text: str) -> int:
    """Accept ``12`` or ``#12``."""
    value = text.strip().lstrip("#")
    if not value.isdigit() or int(value) == 0:
        raise argparse.ArgumentTypeError(f"invalid ticket id {text!r}")
    return int(value)


def add_ticket_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("ticket", type=ticket_id, help="ticket id, e.g. 12 or #12")


def require_text(value: str, what: str) -> str:
    if not value or not value.strip():
        raise ValidationError(f"{what} must not be empty")
    return value
