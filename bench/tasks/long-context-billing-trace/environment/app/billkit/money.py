"""Money helpers. All amounts are integer cents; intermediate maths uses Fractions so that
rounding happens exactly once, at the end, half away from zero."""

from decimal import Decimal
from fractions import Fraction


def to_fraction(value):
    """Exact Fraction for an int, a Decimal, a Fraction or a decimal string/float (``"8.1"``)."""
    if isinstance(value, Fraction):
        return value
    if isinstance(value, int):
        return Fraction(value)
    return Fraction(Decimal(str(value)))


def round_half_up(value):
    """Round a Fraction (or int) to the nearest integer, halves away from zero."""
    value = to_fraction(value)
    if value < 0:
        return -round_half_up(-value)
    whole, rest = divmod(value.numerator, value.denominator)
    return whole + (1 if 2 * rest >= value.denominator else 0)


def percent_of(cents, percent):
    """``percent`` % of ``cents``, rounded to a whole cent."""
    return round_half_up(Fraction(cents) * to_fraction(percent) / 100)


def format_percent(percent):
    """``20`` -> ``"20%"``, ``8.1`` -> ``"8.1%"``."""
    text = format(Decimal(str(percent)).normalize(), "f")
    return f"{text}%"


def format_amount(cents):
    """``123456`` -> ``"1,234.56"``, ``-500`` -> ``"-5.00"``."""
    sign = "-" if cents < 0 else ""
    whole, frac = divmod(abs(cents), 100)
    return f"{sign}{whole:,}.{frac:02d}"


def format_money(cents, currency="EUR"):
    """``format_amount`` with the currency code: ``"EUR 1,234.56"``."""
    return f"{currency} {format_amount(cents)}"
