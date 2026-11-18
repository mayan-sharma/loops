"""Money arithmetic for invoices.

Every public function returns a ``Decimal`` with exactly two decimal places.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from .models import Invoice, LineItem, to_decimal

CENT = Decimal("0.01")
HUNDRED = Decimal("100")


def round_money(amount) -> Decimal:
    """Round an amount to whole cents, half-up (0.005 -> 0.01)."""
    return to_decimal(amount).quantize(CENT, rounding=ROUND_HALF_UP)


def _line_amount(item: LineItem) -> Decimal:
    gross = item.product.unit_price * item.quantity
    return gross * (HUNDRED - item.discount_pct) / HUNDRED


def line_total(item: LineItem) -> Decimal:
    """Price of one invoice line after its discount."""
    return round_money(_line_amount(item))


def invoice_subtotal(invoice: Invoice) -> Decimal:
    """Sum of the rounded line totals, before tax."""
    return sum((line_total(item) for item in invoice.lines), Decimal("0.00"))


def tax_amount(invoice: Invoice) -> Decimal:
    """Tax charged on the subtotal."""
    return round_money(invoice_subtotal(invoice) * invoice.tax_rate_pct / HUNDRED)


def invoice_total(invoice: Invoice) -> Decimal:
    """Subtotal plus tax."""
    return invoice_subtotal(invoice) + tax_amount(invoice)
