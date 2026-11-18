Feature request for `spendwise` (repo in `/app`): I'm moving to Europe and want to see my
reports in euros. Finance already drops month-end exchange rates into the data directory
as `rates.json` (see `/app/data/rates.json`), but nothing reads that file yet.

Please add a `--currency CODE` option to the `report` command.

## Rates

`rates.json` lives in the data directory, next to `expenses.json` (so `/app/data/rates.json`
by default, or `<DIR>/rates.json` with `--data-dir DIR` / `$SPENDWISE_DATA_DIR`). Each
entry under `"rates"` gives how many units of that currency 1 USD buys, and the symbol to
display:

```json
{"base": "USD", "rates": {"EUR": {"rate": 0.9352, "symbol": "€"}, "CAD": {"rate": 1.3687, "symbol": "C$"}}}
```

Read the rates from that file every time; don't hard-code them.

## Behaviour

- Without `--currency` (or with `--currency USD`), the report is exactly what it is today.
  `USD` is always accepted, even if `rates.json` doesn't list it, and a data directory
  without a `rates.json` must keep working when `--currency` isn't used.
- With `--currency CODE`, every amount in the report is shown in that currency: each
  row, the `Total` row and the "Refunds included in the total" line. This applies to both
  `--format text` and `--format markdown`, and to every `--by` grouping and `--top`.
- Each amount is converted from its own USD figure: take the row's (or the total's, or
  the refunds') USD cents, multiply by the rate, and round to the nearest cent, halves
  away from zero. Don't convert individual expenses and add them up, and don't add up the
  converted rows to get the total.
- Format converted amounts like the USD ones, with the currency's symbol from
  `rates.json` instead of `$`: symbol right before the number, thousands separators, two
  decimals, and a minus sign in front for negatives (`€1,764.28`, `-€43.01`, `C$8.80`).
- The `Currency: USD` header line (text) and `amounts in USD` (markdown) show the
  requested code instead.
- Counts, the `Share` column and the column layout don't change.
- An unknown code prints `error: unknown currency 'XYZ'` (with the code as given) to
  stderr, prints nothing to stdout, and exits with status 1, like the CLI's other user
  errors.
- Other commands (`list`, `budget`, `stats`, `export`, ...) stay in USD and are unchanged.

## Example

With the sample data in `/app/data`:

```
$ python -m spendwise report --month 2024-03 --currency EUR
Expense report: 2024-03-01 to 2024-03-31
Grouped by: category
Currency: EUR

Category            Count        Amount   Share
-----------------------------------------------
Health                  4       €843.34   47.8%
Groceries               6       €370.24   21.0%
Utilities               3       €259.48   14.7%
Dining out              5       €151.21    8.6%
Transport               5       €110.77    6.3%
Entertainment           2        €72.25    4.1%
Home & garden           1       -€43.01   -2.4%
-----------------------------------------------
Total                  26     €1,764.28  100.0%

Refunds included in the total: -€43.01
```

(The same report without `--currency` shows `Currency: USD` and `$901.78`, ...,
`$1,886.53`.)

The CLI entry point is `spendwise.cli.main.main(argv)`, which returns the exit status;
please keep the existing tests passing.
