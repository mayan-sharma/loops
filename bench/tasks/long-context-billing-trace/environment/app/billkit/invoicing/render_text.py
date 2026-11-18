"""Plain-text invoices, as emailed to customers."""

from ..dates import month_bounds
from ..money import format_amount

WIDTH = 72
AMOUNT_WIDTH = 14


def _row(label, cents):
    return f"{label:<{WIDTH - AMOUNT_WIDTH}}{format_amount(cents):>{AMOUNT_WIDTH}}"


def render_invoice(invoice, seller):
    first, last = month_bounds(invoice.year, invoice.month)
    customer = invoice.customer
    out = [
        f"INVOICE {invoice.number}",
        seller,
        f"Bill to: {customer.name} ({customer.id})",
        f"Period: {first.isoformat()} to {last.isoformat()}",
        f"Currency: {invoice.currency}",
        "",
        f"{'Description':<{WIDTH - AMOUNT_WIDTH}}{'Amount':>{AMOUNT_WIDTH}}",
        "-" * WIDTH,
    ]
    out += [_row(line.description, line.amount_cents) for line in invoice.lines]
    out += [_row(f"Discount: {d.description}", -d.amount_cents) for d in invoice.discounts]
    if invoice.written_off_cents:
        out.append(_row("Small balance written off", -invoice.written_off_cents))
    out += [
        "-" * WIDTH,
        _row("Subtotal", invoice.subtotal_cents),
        _row("Discounts", -invoice.discount_cents),
        _row(invoice.tax_label, invoice.tax_cents),
        _row("Total", invoice.total_cents),
    ]
    return "\n".join(out) + "\n"
