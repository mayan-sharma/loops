"""Plain-text and CSV output for invoices."""

from __future__ import annotations

import csv
import io
from decimal import Decimal

from .models import Invoice
from .pricing import invoice_subtotal, invoice_total, line_total, tax_amount

WIDTH = 64


def format_money(amount: Decimal, symbol: str = "$") -> str:
    """``Decimal("1234.5")`` -> ``"$1,234.50"``; negatives get a leading minus."""
    sign = "-" if amount < 0 else ""
    return f"{sign}{symbol}{abs(amount):,.2f}"


def _pct(value: Decimal) -> str:
    return f"{value.normalize():f}%"


def render_invoice(invoice: Invoice, symbol: str = "$") -> str:
    """Render the invoice as a fixed-width text block."""
    out = [f"Invoice {invoice.number}", f"Customer: {invoice.customer}", "-" * WIDTH]
    out.append(f"{'SKU':<8}{'Item':<20}{'Qty':>5}{'Unit':>11}{'Disc':>7}{'Total':>13}")
    for item in invoice.lines:
        disc = _pct(item.discount_pct) if item.discount_pct else ""
        out.append(
            f"{item.product.sku:<8}{item.product.name[:19]:<20}{item.quantity:>5}"
            f"{format_money(item.product.unit_price, symbol):>11}{disc:>7}"
            f"{format_money(line_total(item), symbol):>13}"
        )
    out.append("-" * WIDTH)
    out.append(_summary_row("Subtotal", invoice_subtotal(invoice), symbol))
    out.append(_summary_row(f"Tax ({_pct(invoice.tax_rate_pct)})", tax_amount(invoice), symbol))
    out.append(_summary_row("Total", invoice_total(invoice), symbol))
    return "\n".join(out) + "\n"


def _summary_row(label: str, amount: Decimal, symbol: str) -> str:
    money = format_money(amount, symbol)
    return f"{label + ':':<{WIDTH - len(money)}}{money}"


def lines_csv(invoice: Invoice) -> str:
    """CSV of the invoice lines: sku,name,quantity,unit_price,discount_pct,line_total."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["sku", "name", "quantity", "unit_price", "discount_pct", "line_total"])
    for item in invoice.lines:
        writer.writerow(
            [
                item.product.sku,
                item.product.name,
                item.quantity,
                f"{item.product.unit_price:.2f}",
                f"{item.discount_pct.normalize():f}",
                f"{line_total(item):.2f}",
            ]
        )
    return buf.getvalue()
