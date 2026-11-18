# billsplit

Split restaurant bills between friends. Amounts are handled as integer cents internally.

```python
from billsplit import Bill, allocate, split_bill

split_bill("90.00", {"ana": 1, "ben": 1, "cleo": 1})
# {'ana': '30.00', 'ben': '30.00', 'cleo': '30.00'}

bill = Bill(tip_percent=10)
bill.add_item("pizza", "24.00", ["ana", "ben"])
bill.add_item("wine", "30.00", ["ana", "ben", "cleo"])
bill.shares()        # {'ana': 2420, 'ben': 2420, 'cleo': 1100}  (cents)
bill.total_cents()   # 5940
```

## API

- `to_cents(amount)` converts a `str`, `int` or `Decimal` amount in currency units
  (`"12.34"`, `12`, `Decimal("0.50")`) to integer cents.
- `format_cents(cents)` formats cents as a plain decimal string: `1234 -> "12.34"`,
  `-5 -> "-0.05"`.
- `allocate(total_cents, weights)` splits a non-negative number of cents into one share per
  weight, in the same order as `weights`. Weights are non-negative `int`s or `Decimal`s and
  must not all be zero.
- `split_evenly(total_cents, n)` is `allocate(total_cents, [1] * n)`.
- `split_bill(total, weights_by_name)` splits an amount by weight and returns formatted shares.
- `Bill` collects items (each split evenly between the people who had it) and a tip
  (a percentage of the subtotal, rounded to the nearest cent with halves rounded up, split
  in proportion to what each person ordered). `shares()` returns cents per person, in the
  order people first appear on the bill.

## Development

Run the tests with `python -m pytest tests`.
