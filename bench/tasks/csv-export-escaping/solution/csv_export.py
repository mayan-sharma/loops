"""CSV exports for the finance team.

``render_*`` build the file contents as a string; ``export_*`` write them to a path.
"""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

from .formatting import format_date, format_money, format_quantity
from .models import Customer, Order

CUSTOMER_HEADER = [
    "customer_id",
    "name",
    "email",
    "country",
    "orders",
    "total",
    "last_order",
    "notes",
]

ORDER_LINE_HEADER = [
    "order_id",
    "placed",
    "customer",
    "sku",
    "description",
    "quantity",
    "unit_price",
    "line_total",
]


def _cell(value: object) -> str:
    if value is None:
        return ""
    return str(value)


def _quote(text: str) -> str:
    """RFC 4180: quote only fields that need it, doubling any quotes inside."""
    if any(ch in text for ch in ',"\r\n'):
        return '"' + text.replace('"', '""') + '"'
    return text


def _line(fields: Iterable[object]) -> str:
    return ",".join(_quote(_cell(f)) for f in fields) + "\r\n"


def render_customers(customers: Iterable[Customer]) -> str:
    """One row per customer, in the order given."""
    out = [_line(CUSTOMER_HEADER)]
    for c in customers:
        out.append(
            _line(
                [
                    c.id,
                    c.name,
                    c.email,
                    c.country,
                    c.order_count,
                    format_money(c.total),
                    format_date(c.last_order),
                    c.notes,
                ]
            )
        )
    return "".join(out)


def render_order_lines(orders: Iterable[Order]) -> str:
    """One row per order line, orders in the order given."""
    out = [_line(ORDER_LINE_HEADER)]
    for order in orders:
        for line in order.lines:
            out.append(
                _line(
                    [
                        order.id,
                        format_date(order.placed),
                        order.customer_name,
                        line.sku,
                        line.description,
                        format_quantity(line.quantity),
                        format_money(line.unit_price),
                        format_money(line.total),
                    ]
                )
            )
    return "".join(out)


def _write(text: str, path: str | Path) -> None:
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def export_customers(customers: Iterable[Customer], path: str | Path) -> None:
    _write(render_customers(customers), path)


def export_order_lines(orders: Iterable[Order], path: str | Path) -> None:
    _write(render_order_lines(orders), path)
