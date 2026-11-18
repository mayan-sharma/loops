# Apply per-region tax to invoices

Invoices currently have no tax at all. Finance maintains a JSON rules file per region (see
`config/tax_rules.example.json`) and we need `invoicer` to use it. Please add a module
`invoicer/tax.py` and show the tax on rendered invoices.

## Rules file

```json
{
  "regions": {
    "DE": {"rate": "19", "reduced_rate": "7", "reduced": ["books", "food"], "exempt": ["medical"]},
    "US-OR": {"rate": "0"}
  }
}
```

- The top level is an object with a `"regions"` object mapping a region code to its rules
  (an object). Anything else is an error.
- `rate` (required) and `reduced_rate` (optional) are **percentages written as JSON strings**
  of digits with an optional fractional part: `"19"`, `"5.5"`, `"0"`. Anything else (a JSON
  number, `"-5"`, `"19%"`, `""`, ...) is an error. Rates are exact decimals; never go through
  `float`.
- `reduced` and `exempt` (optional, default empty) are lists of category names (strings);
  anything else is an error.
- It is an error if `reduced` is non-empty but there is no `reduced_rate`, or if a category is
  listed in both `reduced` and `exempt`.

A line's rate is chosen by its `category` (exact, case-sensitive match): `0` if the category is
exempt, the `reduced_rate` if it is reduced, otherwise the region's `rate`.

## API (`invoicer.tax`)

- `class TaxRuleError(ValueError)`: raised for every problem with rules. Errors about one
  region's rules, and the unknown-region error below, must include the region code in the
  message.
- `load_rules(path) -> TaxRules`: reads a rules file (`str` or `pathlib.Path`). A file that is
  not valid JSON raises `TaxRuleError` too.
- `TaxRules.from_dict(data) -> TaxRules`: the same from already-parsed JSON data.
- `TaxRules.rate_for(region: str, category: str) -> decimal.Decimal`: the rate in percent, e.g.
  `Decimal("19")`. A region that is not in the rules raises `TaxRuleError`.
- `compute_tax(invoice, rules) -> TaxSummary` (raises `TaxRuleError` for an unknown region,
  even when the invoice has no lines).
- `format_rate(rate: Decimal) -> str`: the rate as shown on invoices: plain decimal notation
  without trailing zeros or exponent, followed by `%`: `"19%"`, `"5.5%"`, `"0%"`, `"10%"`
  (also for `Decimal("10.00")`).
- Frozen dataclasses with exactly these fields, in this order:
  - `TaxSummary(lines: list[int], bands: list[TaxBand], total_tax: int)`
  - `TaxBand(rate: Decimal, net: int, tax: int)`

## Computing tax

All amounts are integer cents.

- Tax is computed **per line**: `line.net * rate / 100`, rounded to a whole cent with half-up
  rounding, where halves round away from zero (`decimal.ROUND_HALF_UP`): `47.5 -> 48`,
  `-47.5 -> -48`. Discount lines (negative `net`) get negative tax.
- `TaxSummary.lines` is the tax of each invoice line, in line order.
- `TaxSummary.bands` has one `TaxBand` per distinct rate used by at least one line (rates equal
  as decimals are the same band, so `"7"` and `"7.0"` share one). A band's `net` is the sum of its
  lines' `net` and its `tax` is the sum of its lines' (already rounded) tax: never round the
  band total again. Bands are ordered by rate, **highest first**; exempt lines are in the 0 band.
- `total_tax` is the sum of all line taxes.

## Rendering

`render_text(invoice, rules=None)`: with no rules the output stays exactly as today. With
rules, one summary row per band is inserted between `Subtotal` and `Total`, in band order, and
`Total` becomes subtotal plus `total_tax`. A band row uses the existing `summary_row` helper,
with the label `Tax {format_rate(rate)} on {format_cents(band net)}` and the band's tax as the
amount. For example, with the DE rules above:

```python
inv = Invoice("INV-1002", "DE", [
    LineItem("Widget", 3, 1999),
    LineItem("Field guide", 1, 2450, category="books"),
    LineItem("Bandages", 2, 395, category="medical"),
    LineItem("Loyalty discount", 1, -500),
])
```

```
Invoice INV-1002
Region: DE

Description             Qty    Unit price      Amount
Widget                    3         19.99       59.97
Field guide               1         24.50       24.50
Bandages                  2          3.95        7.90
Loyalty discount          1         -5.00       -5.00

                                 Subtotal       87.37
                         Tax 19% on 54.97       10.44
                          Tax 7% on 24.50        1.72
                           Tax 0% on 7.90        0.00
                                    Total       99.53
```

The rest of the package (`money`, `models`, `invoice_from_dict`) must keep working as it does.
