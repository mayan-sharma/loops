"""``billkit mrr --month``, ``billkit statement CUSTOMER --from --to`` and ``billkit check``."""

from ...formatting import money_cells, table
from ...money import format_amount
from ...services.forecast_service import ForecastService
from ...services.statement_service import StatementService
from ...validation import check_data


def register(sub):
    p = sub.add_parser("mrr", help="monthly recurring revenue on the first of a month")
    p.add_argument("--month", required=True)
    p.set_defaults(handler=run_mrr)

    p = sub.add_parser("statement", help="a customer's invoices over a range of months")
    p.add_argument("customer")
    p.add_argument("--from", dest="first", required=True, help="first month, YYYY-MM")
    p.add_argument("--to", dest="last", required=True, help="last month, YYYY-MM")
    p.set_defaults(handler=run_statement)

    p = sub.add_parser("check", help="check the data directory for inconsistencies")
    p.set_defaults(handler=run_check)


def run_mrr(ctx, args, out):
    rows = ForecastService(ctx).mrr(args.month)
    cells = [[r.subscription_id, r.customer_id, r.plan, str(r.seats), *money_cells(r.fee_cents, -r.coupon_cents,
                                                                                  r.mrr_cents)] for r in rows]
    out.write(table(["Subscription", "Customer", "Plan", "Seats", "Fee", "Coupon", "MRR"], cells,
                    numeric={3, 4, 5, 6}))
    out.write(f"\nMRR {format_amount(sum(r.mrr_cents for r in rows))}\n")
    return 0


def run_statement(ctx, args, out):
    lines = StatementService(ctx).statement(args.customer, args.first, args.last)
    cells = [[line.month, line.number, format_amount(line.total_cents)] for line in lines]
    out.write(table(["Month", "Invoice", "Total"], cells, numeric={2}))
    out.write(f"\nTotal {format_amount(sum(line.total_cents for line in lines))}\n")
    return 0


def run_check(ctx, args, out):
    problems = check_data(ctx)
    for problem in problems:
        out.write(f"{problem}\n")
    out.write("ok\n" if not problems else f"{len(problems)} problem(s)\n")
    return 0 if not problems else 1
