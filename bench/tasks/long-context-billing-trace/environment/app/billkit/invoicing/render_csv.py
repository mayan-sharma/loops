"""CSV export of a month's invoices, one row per invoice (amounts as plain decimals)."""

import csv
import io

COLUMNS = ["number", "customer", "country", "subtotal", "discounts", "written_off", "tax", "total"]


def _decimal(cents):
    sign = "-" if cents < 0 else ""
    whole, frac = divmod(abs(cents), 100)
    return f"{sign}{whole}.{frac:02d}"


def render_csv(invoices):
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(COLUMNS)
    for inv in invoices:
        writer.writerow([inv.number, inv.customer.id, inv.customer.country, _decimal(inv.subtotal_cents),
                         _decimal(inv.discount_cents), _decimal(inv.written_off_cents),
                         _decimal(inv.tax_cents), _decimal(inv.total_cents)])
    return buffer.getvalue()
