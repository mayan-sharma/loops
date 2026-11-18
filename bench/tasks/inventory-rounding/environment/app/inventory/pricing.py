"""Money arithmetic for invoices.

Every public function returns a ``Decimal`` with exactly two decimal places.
"""

from __future__ import annotations

from decimal import Decimal

from .models import Invoice, LineItem

CENT = Decimal("0.01")


def round_money(amount) -> Decimal:
    """Round an amount to whole cents."""
    return Decimal(amount).quantize(CENT)


def _line_amount(item: LineItem) -> float:
    gross = float(item.product.unit_price) * item.quantity
    return gross * (1 - float(item.discount_pct) / 100)


def line_total(item: LineItem) -> Decimal:
    """Price of one invoice line after its discount."""
    return round_money(_line_amount(item))


def invoice_subtotal(invoice: Invoice) -> Decimal:
    """Sum of all lines, before tax."""
    return round_money(sum(_line_amount(item) for item in invoice.lines))


def tax_amount(invoice: Invoice) -> Decimal:
    """Tax charged on the subtotal."""
    subtotal = float(invoice_subtotal(invoice))
    return round_money(subtotal * float(invoice.tax_rate_pct) / 100)


def invoice_total(invoice: Invoice) -> Decimal:
    """Subtotal plus tax."""
    return invoice_subtotal(invoice) + tax_amount(invoice)
