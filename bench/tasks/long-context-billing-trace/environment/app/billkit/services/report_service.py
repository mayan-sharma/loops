"""The month-end summary that finance reconciles against the payment provider."""

from dataclasses import dataclass

from .invoice_service import InvoiceService


@dataclass(frozen=True)
class SummaryRow:
    number: str
    customer_id: str
    customer_name: str
    subtotal_cents: int
    discount_cents: int
    tax_cents: int
    total_cents: int


class ReportService:
    def __init__(self, ctx, invoices=None):
        self.ctx = ctx
        self.invoices = invoices or InvoiceService(ctx)

    def summary(self, month_text):
        rows = [
            SummaryRow(inv.number, inv.customer.id, inv.customer.name, inv.subtotal_cents,
                       inv.discount_cents + inv.written_off_cents, inv.tax_cents, inv.total_cents)
            for inv in self.invoices.build_all(month_text)
        ]
        return rows

    @staticmethod
    def totals(rows):
        return {
            "subtotal_cents": sum(r.subtotal_cents for r in rows),
            "discount_cents": sum(r.discount_cents for r in rows),
            "tax_cents": sum(r.tax_cents for r in rows),
            "total_cents": sum(r.total_cents for r in rows),
        }
