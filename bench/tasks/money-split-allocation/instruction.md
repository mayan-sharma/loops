# Split amounts don't add up to the bill (a cent gained or lost)

People keep reporting that the shares `billsplit` computes don't add up to what was paid:

```python
>>> from billsplit import allocate, split_bill, to_cents
>>> allocate(1000, [1, 1, 1])          # $10.00 between three people
[333, 333, 333]                        # one cent short
>>> allocate(200, [1, 1, 1])
[67, 67, 67]                           # one cent too many
>>> to_cents("19.99")
1998                                   # the bill itself is already a cent short
```

The shares of a split must always add up to the exact total. Please fix it, following these
rules:

**`to_cents(amount)` must be exact.** It accepts a `str`, `int` or `Decimal` amount in currency
units, as today, and returns the exact number of cents: `"19.99" -> 1999`, `"0.29" -> 29`,
`"12.5" -> 1250`, `12 -> 1200`, `"-4.35" -> -435`. An amount with more than two decimal places
that is not a whole number of cents (`"12.345"`, `"0.001"`) must raise `ValueError` instead of
being silently cut off; trailing zeros are fine (`"1.500" -> 150`). Text that is not a number
keeps raising `ValueError`, and other types (including `float`) keep raising `TypeError`.

**`allocate(total_cents, weights)` works in integer cents, with largest remainders.** Compute
the exact (unrounded) portion of every share, `total_cents * weight / sum(weights)`, with exact
arithmetic (no floats; weights may be `int`s or `Decimal`s). Every share first gets the floor of
its portion. The cents left over (`total_cents` minus the sum of the floors) are then handed out
one cent each to the shares with the largest fractional remainders. When remainders are equal,
the share that comes first in `weights` gets the cent first. The result is one `int` per weight,
in the same order as `weights`, and always sums to `total_cents`.

Examples:

```python
allocate(1000, [1, 1, 1])   == [334, 333, 333]
allocate(200, [1, 1, 1])    == [67, 67, 66]
allocate(2, [1, 1, 1])      == [1, 1, 0]
allocate(10, [1, 3])        == [3, 7]      # 2.5 and 7.5: equal remainders, first share wins
allocate(101, [3, 1])       == [76, 25]
allocate(7, [Decimal("0.5"), Decimal("0.25"), Decimal("0.25")]) == [3, 2, 2]
allocate(5, [0, 1, 1])      == [0, 3, 2]
```

The argument checks stay as they are (negative total, no weights, a negative weight, or all
weights zero raise `ValueError`; a non-`int` total raises `TypeError`). `split_evenly`,
`split_bill` and `Bill` should simply pick up the fix, so for example
`split_bill("10.00", {"ana": 1, "ben": 1, "cleo": 1})` gives
`{"ana": "3.34", "ben": "3.33", "cleo": "3.33"}`, and a `Bill`'s `shares()` always add up to its
`total_cents()`. Nothing else about the public API should change.
