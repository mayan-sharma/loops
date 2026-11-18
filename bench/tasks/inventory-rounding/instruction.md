# Invoice totals are sometimes off by a cent

Accounting flagged a few invoices this month where our numbers don't match theirs by one cent.
Two examples (no tax on either):

- **INV-2291**: three lines of "Cable tie" (`unit_price="0.333"`, quantity 1). Each line is printed
  as `$0.33`, but the subtotal and total say `$1.00`. The lines on the page add up to `$0.99`.
- **INV-2304**: one "Sticker roll" at `unit_price="1.005"`, quantity 1. We bill `$1.00`; it should be
  `$1.01`. Same thing with a `0.125` unit price: we print `$0.12`, it should be `$0.13`.

Our money rules (please make the code follow them everywhere: `inventory.pricing`,
`render_invoice` and `lines_csv`):

1. A line total is `unit_price * quantity * (100 - discount_pct) / 100`, computed exactly and then
   rounded to 2 decimal places **half-up** (`0.005` rounds to `0.01`, `2.675` to `2.68`,
   `2.665` to `2.67`, `1.004` to `1.00`).
2. The subtotal is the sum of the **rounded** line totals, so the printed lines always add up to the
   printed subtotal.
3. Tax is `subtotal * tax_rate_pct / 100`, rounded half-up to 2 decimal places.
4. The total is `subtotal + tax`.

`line_total`, `invoice_subtotal`, `tax_amount`, `invoice_total` and `round_money` must keep
returning `Decimal` values with exactly two decimal places (an empty invoice is `Decimal("0.00")`).
`round_money(value)` should round half-up as above and accept the same inputs as
`inventory.to_decimal` (so `round_money("0.125") == Decimal("0.13")` and
`round_money(1.005) == Decimal("1.01")`).
