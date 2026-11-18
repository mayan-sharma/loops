# spendwise

A small personal expense tracker with a command-line interface.

```
python -m spendwise add 54.20 "Whole Foods" -c groceries -d 2024-03-02
python -m spendwise list --month 2024-03 --sort amount
python -m spendwise report --from 2024-03-01 --to 2024-03-31 --by category
python -m spendwise report --by month --format markdown
python -m spendwise budget --month 2024-03
python -m spendwise stats
python -m spendwise export --format csv -o march.csv --month 2024-03
python -m spendwise import bank-statement.csv --category groceries
```

Data lives in a directory (default `./data`, or `$SPENDWISE_DATA_DIR`, or
`--data-dir DIR` before the command):

- `expenses.json`: every expense, amounts stored as integer US-dollar cents.
- `categories.json`: categories, with optional monthly budgets in cents.
- `rates.json`: month-end exchange rates from the finance team (per 1 USD, with the
  currency's display symbol).

## Layout

```
spendwise/
  cli/            argument parsing (main.py) and one module per command (commands/)
  services/       use cases: reports, budgets, stats, import/export, filters
  repositories/   JSON-file persistence
  models/         dataclasses passed between the layers
  formatters/     text, markdown and CSV rendering
  utils/          dates, amounts, configuration, errors
```

All money is handled as integer cents; only the formatters turn it into strings.

## Development

```
python -m pytest
```
