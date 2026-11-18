"""``billkit invoice CUSTOMER --month YYYY-MM``: print one invoice."""

from ...errors import NotFoundError
from ...invoicing import render_invoice, render_invoice_html
from ...services import InvoiceService


def register(sub):
    p = sub.add_parser("invoice", help="print a customer's invoice for a month")
    p.add_argument("customer", help="customer id, e.g. c-hartmann")
    p.add_argument("--month", required=True, help="billing month, YYYY-MM")
    p.add_argument("--format", choices=["text", "html"], default="text")
    p.set_defaults(handler=run)


def run(ctx, args, out):
    invoice = InvoiceService(ctx).build(args.customer, args.month)
    if invoice is None:
        raise NotFoundError(f"nothing to bill for {args.customer} in {args.month}")
    render = render_invoice_html if args.format == "html" else render_invoice
    out.write(render(invoice, ctx.settings.seller))
    return 0
