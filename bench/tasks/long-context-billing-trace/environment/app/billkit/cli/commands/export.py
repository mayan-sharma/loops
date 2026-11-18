"""``billkit export --month YYYY-MM [--out FILE]``: the month's invoices as CSV."""

from pathlib import Path

from ...invoicing import render_csv
from ...services import InvoiceService


def register(sub):
    p = sub.add_parser("export", help="export a month's invoices as CSV")
    p.add_argument("--month", required=True, help="billing month, YYYY-MM")
    p.add_argument("--out", help="write to this file instead of stdout")
    p.set_defaults(handler=run)


def run(ctx, args, out):
    text = render_csv(InvoiceService(ctx).build_all(args.month))
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        out.write(f"wrote {args.out}\n")
    else:
        out.write(text)
    return 0
