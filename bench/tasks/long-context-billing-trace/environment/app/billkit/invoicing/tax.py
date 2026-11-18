"""Tax on the invoice's net amount, by the customer's country."""

from ..money import format_percent, percent_of, to_fraction


def tax_rate_for(ctx, customer):
    if customer.tax_exempt:
        return to_fraction(0)
    return ctx.tax_rates.rate_for(customer.country)


def apply_tax(ctx, invoice):
    """Sets ``tax_cents`` and ``tax_label``: the country's rate on ``net_cents``, rounded
    to the cent; tax-exempt customers pay none."""
    customer = invoice.customer
    if customer.tax_exempt:
        invoice.tax_label = "Tax exempt"
        invoice.tax_cents = 0
        return invoice
    rate = tax_rate_for(ctx, customer)
    invoice.tax_label = f"Tax {customer.country} {format_percent(_plain(rate))}"
    invoice.tax_cents = percent_of(max(0, invoice.net_cents), rate)
    return invoice


def _plain(rate):
    """Fraction -> a short decimal string for display (rates have at most 2 decimals)."""
    rate = to_fraction(rate)
    if rate.denominator == 1:
        return rate.numerator
    return f"{float(rate):.2f}".rstrip("0").rstrip(".")
