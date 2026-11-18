"""``billkit summary --month YYYY-MM``: one row per invoice plus totals."""

from ...formatting import money_cells, table
from ...money import format_amount
from ...services import ReportService

HEADERS = ["Invoice", "Customer", "Subtotal", "Discounts", "Tax", "Total"]


def register(sub):
    p = sub.add_parser("summary", help="all invoices of a month")
    p.add_argument("--month", required=True, help="billing month, YYYY-MM")
    p.set_defaults(handler=run)


def run(ctx, args, out):
    service = ReportService(ctx)
    rows = service.summary(args.month)
    cells = [[r.number, r.customer_name, *money_cells(r.subtotal_cents, -r.discount_cents, r.tax_cents,
                                                      r.total_cents)] for r in rows]
    out.write(f"Invoices for {args.month} ({ctx.settings.currency})\n\n")
    out.write(table(HEADERS, cells, numeric={2, 3, 4, 5}))
    totals = service.totals(rows)
    out.write(f"\n{len(rows)} invoices, total {format_amount(totals['total_cents'])}\n")
    return 0
