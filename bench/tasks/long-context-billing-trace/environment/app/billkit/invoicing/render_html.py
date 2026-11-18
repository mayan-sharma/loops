"""HTML invoices for the customer portal (same content as the text invoice)."""

from html import escape

from ..dates import month_bounds
from ..money import format_amount


def _row(label, cents, cls=""):
    attr = f' class="{cls}"' if cls else ""
    return f"<tr{attr}><td>{escape(label)}</td><td class=\"amount\">{format_amount(cents)}</td></tr>"


def render_invoice_html(invoice, seller):
    first, last = month_bounds(invoice.year, invoice.month)
    customer = invoice.customer
    rows = [_row(line.description, line.amount_cents) for line in invoice.lines]
    rows += [_row(f"Discount: {d.description}", -d.amount_cents, "discount") for d in invoice.discounts]
    if invoice.written_off_cents:
        rows.append(_row("Small balance written off", -invoice.written_off_cents, "discount"))
    totals = [
        _row("Subtotal", invoice.subtotal_cents, "subtotal"),
        _row("Discounts", -invoice.discount_cents, "subtotal"),
        _row(invoice.tax_label, invoice.tax_cents, "subtotal"),
        _row("Total", invoice.total_cents, "total"),
    ]
    return "\n".join([
        "<!DOCTYPE html>",
        f"<html><head><meta charset=\"utf-8\"><title>Invoice {escape(invoice.number)}</title></head><body>",
        f"<h1>Invoice {escape(invoice.number)}</h1>",
        f"<p class=\"seller\">{escape(seller)}</p>",
        f"<p>Bill to: {escape(customer.name)} ({escape(customer.id)})<br>",
        f"Period: {first.isoformat()} to {last.isoformat()}<br>Currency: {escape(invoice.currency)}</p>",
        "<table>",
        "<tr><th>Description</th><th>Amount</th></tr>",
        *rows,
        *totals,
        "</table>",
        "</body></html>",
    ]) + "\n"
