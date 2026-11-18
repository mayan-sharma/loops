"""Monthly invoicing: which customers are billed, their invoice numbers, the invoices."""

from ..dates import month_label, parse_month
from ..invoicing import InvoiceBuilder, invoice_number


class InvoiceService:
    def __init__(self, ctx, builder=None):
        self.ctx = ctx
        self.builder = builder or InvoiceBuilder(ctx)

    def billable_customers(self, year, month):
        """Customers (in customers.json order) with at least one charge line in the month."""
        result = []
        for customer in self.ctx.customers.all():
            _, lines = self.builder.charge_lines(customer, year, month)
            if lines:
                result.append(customer)
        return result

    def build(self, customer_id, month_text):
        """The invoice of ``customer_id`` for ``"YYYY-MM"``; None if nothing is billable."""
        year, month = parse_month(month_text)
        customer = self.ctx.customers.get(customer_id)
        billable = self.billable_customers(year, month)
        ids = [c.id for c in billable]
        if customer.id not in ids:
            return None
        return self.builder.build(customer, year, month, invoice_number(year, month, ids.index(customer.id) + 1))

    def build_all(self, month_text):
        year, month = parse_month(month_text)
        return [self.builder.build(customer, year, month, invoice_number(year, month, seq))
                for seq, customer in enumerate(self.billable_customers(year, month), 1)]

    @staticmethod
    def label(year, month):
        return month_label(year, month)
