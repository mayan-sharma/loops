"""Plain-text invoices (the PDF service renders this text in a monospace font)."""

from __future__ import annotations

from .models import Invoice
from .money import format_cents
from .tax import TaxRules, compute_tax, format_rate

DESC_WIDTH = 22
QTY_WIDTH = 5
UNIT_WIDTH = 14
AMOUNT_WIDTH = 12
LABEL_WIDTH = DESC_WIDTH + QTY_WIDTH + UNIT_WIDTH   # summary labels end above "Unit price"


def summary_row(label: str, cents: int) -> str:
    """A right-aligned summary row such as ``Subtotal``."""
    return f"{label:>{LABEL_WIDTH}}{format_cents(cents):>{AMOUNT_WIDTH}}"


def render_text(invoice: Invoice, rules: TaxRules | None = None) -> str:
    rows = [
        f"Invoice {invoice.number}",
        f"Region: {invoice.region}",
        "",
        f"{'Description':<{DESC_WIDTH}}{'Qty':>{QTY_WIDTH}}{'Unit price':>{UNIT_WIDTH}}"
        f"{'Amount':>{AMOUNT_WIDTH}}",
    ]
    for line in invoice.lines:
        rows.append(f"{line.description[:DESC_WIDTH]:<{DESC_WIDTH}}{line.quantity:>{QTY_WIDTH}}"
                    f"{format_cents(line.unit_price):>{UNIT_WIDTH}}"
                    f"{format_cents(line.net):>{AMOUNT_WIDTH}}")
    rows.append("")
    rows.append(summary_row("Subtotal", invoice.subtotal))
    total = invoice.subtotal
    if rules is not None:
        summary = compute_tax(invoice, rules)
        for band in summary.bands:
            rows.append(summary_row(f"Tax {format_rate(band.rate)} on {format_cents(band.net)}",
                                    band.tax))
        total += summary.total_tax
    rows.append(summary_row("Total", total))
    return "\n".join(rows) + "\n"
