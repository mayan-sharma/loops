"""Invoices: charge lines, discount lines, tax, totals (all in cents)."""

from dataclasses import dataclass, field

LINE_KINDS = ("subscription", "usage", "one_off")


@dataclass
class InvoiceLine:
    kind: str  # one of LINE_KINDS
    description: str
    amount_cents: int


@dataclass
class DiscountLine:
    """A discount, stored as a positive amount and shown as a negative one."""

    key: str  # "coupon" or "loyalty"
    description: str
    amount_cents: int


@dataclass
class Invoice:
    number: str
    customer: object
    year: int
    month: int
    currency: str = "EUR"
    lines: list = field(default_factory=list)
    discounts: list = field(default_factory=list)
    coupon_code: str = ""
    tax_label: str = ""
    tax_cents: int = 0
    written_off_cents: int = 0
    notes: list = field(default_factory=list)

    # --- amounts -----------------------------------------------------------------------

    def amount_for(self, *kinds):
        return sum(line.amount_cents for line in self.lines if line.kind in kinds)

    @property
    def subtotal_cents(self):
        return sum(line.amount_cents for line in self.lines)

    @property
    def discount_cents(self):
        return sum(d.amount_cents for d in self.discounts)

    @property
    def net_cents(self):
        """What tax is charged on: subtotal minus discounts minus any write-off."""
        return self.subtotal_cents - self.discount_cents - self.written_off_cents

    @property
    def total_cents(self):
        return self.net_cents + self.tax_cents

    # --- discounts ---------------------------------------------------------------------

    def discount(self, key):
        return next((d for d in self.discounts if d.key == key), None)

    def add_discount(self, key, description, amount_cents):
        if amount_cents <= 0:
            return None
        line = DiscountLine(key, description, amount_cents)
        self.discounts.append(line)
        return line

    def add_to_discount(self, key, description, amount_cents):
        """Increase the discount ``key`` (creating it if needed)."""
        existing = self.discount(key)
        if existing is None:
            return self.add_discount(key, description, amount_cents)
        existing.amount_cents += amount_cents
        return existing

    def amount_after_coupon(self, *kinds):
        """The lines of ``kinds`` minus the coupon discount (never below zero)."""
        coupon = self.discount("coupon")
        return max(0, self.amount_for(*kinds) - (coupon.amount_cents if coupon else 0))

    @property
    def period_label(self):
        return f"{self.year:04d}-{self.month:02d}"
