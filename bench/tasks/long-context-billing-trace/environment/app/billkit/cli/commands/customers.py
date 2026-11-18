"""``billkit customers``: who we bill, with tier and tax status."""

from ...formatting import table

HEADERS = ["ID", "Name", "Country", "Tier", "Tax"]


def register(sub):
    p = sub.add_parser("customers", help="list customers")
    p.set_defaults(handler=run)


def run(ctx, args, out):
    rows = [[c.id, c.name, c.country, c.tier, "exempt" if c.tax_exempt else "standard"]
            for c in ctx.customers.all()]
    out.write(table(HEADERS, rows))
    return 0
