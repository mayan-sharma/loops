"""``billkit balance CUSTOMER --through YYYY-MM`` and ``billkit overdue --as-of YYYY-MM-DD``."""

from ...dates import parse_date
from ...formatting import table
from ...money import format_amount
from ...services.balance_service import BalanceService
from ...services.dunning_service import DunningService

LEVELS = {1: "reminder", 2: "second notice", 3: "final notice"}


def register(sub):
    p = sub.add_parser("balance", help="a customer's open invoices and balance")
    p.add_argument("customer")
    p.add_argument("--through", required=True, help="last billing month to include, YYYY-MM")
    p.set_defaults(handler=run_balance)

    p = sub.add_parser("overdue", help="invoices past their due date")
    p.add_argument("--as-of", required=True, help="date, YYYY-MM-DD")
    p.set_defaults(handler=run_overdue)


def run_balance(ctx, args, out):
    service = BalanceService(ctx)
    items, unapplied = service.open_items(args.customer, args.through)
    rows = [[i.number, i.issued.isoformat(), i.due.isoformat(), format_amount(i.total_cents),
             format_amount(i.open_cents)] for i in items]
    out.write(table(["Invoice", "Issued", "Due", "Total", "Open"], rows, numeric={3, 4}))
    if unapplied:
        out.write(f"\nUnapplied payments {format_amount(unapplied)}\n")
    out.write(f"\nBalance {format_amount(sum(i.open_cents for i in items) - unapplied)}\n")
    return 0


def run_overdue(ctx, args, out):
    reminders = DunningService(ctx).reminders(parse_date(args.as_of))
    rows = [[r.customer_id, r.number, format_amount(r.open_cents), str(r.days_overdue), LEVELS[r.level]]
            for r in reminders]
    out.write(table(["Customer", "Invoice", "Open", "Days", "Action"], rows, numeric={2, 3}))
    out.write(f"\n{len(reminders)} overdue\n")
    return 0
