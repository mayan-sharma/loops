"""Customer statements: a customer's invoices over a range of months."""

from dataclasses import dataclass

from ..dates import month_label, parse_month
from ..errors import ValidationError
from .invoice_service import InvoiceService


@dataclass(frozen=True)
class StatementLine:
    month: str
    number: str
    total_cents: int


def iter_months(first, last):
    year, month = first
    while (year, month) <= last:
        yield year, month
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)


class StatementService:
    def __init__(self, ctx, invoices=None):
        self.ctx = ctx
        self.invoices = invoices or InvoiceService(ctx)

    def statement(self, customer_id, first_month, last_month):
        first, last = parse_month(first_month), parse_month(last_month)
        if last < first:
            raise ValidationError("the statement range ends before it starts")
        self.ctx.customers.get(customer_id)
        lines = []
        for year, month in iter_months(first, last):
            label = month_label(year, month)
            invoice = self.invoices.build(customer_id, label)
            if invoice is not None:
                lines.append(StatementLine(label, invoice.number, invoice.total_cents))
        return lines
