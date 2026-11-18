# ledgerlite

A tiny double-entry bookkeeping library used by the finance team's scripts.

```python
from ledgerlite import Ledger, Money

ledger = Ledger("ACME")
ledger.open_account("assets:bank", kind="asset")
ledger.open_account("income:sales", kind="income")
ledger.record("2024-03-01", "Invoice 1001", [
    ("assets:bank", Money.parse("120.00")),
    ("income:sales", Money.parse("-120.00")),
])
print(ledger.balance("assets:bank"))  # 120.00 USD
```

Run the tests with `python -m pytest`.

## Layout

- `ledgerlite/money.py`: `Money`, a fixed-point amount with a currency.
- `ledgerlite/accounts.py`: `Account` and the account-kind rules.
- `ledgerlite/transactions.py`: `Transaction` and `Posting`, balanced entries.
- `ledgerlite/ledger.py`: `Ledger`, the facade that ties them together.
- `ledgerlite/reports/`: trial balance and account statements, plus the text
  formatting helpers they share (`reports/formatting.py`).
- `ledgerlite/importers/`: CSV bank-statement import.
