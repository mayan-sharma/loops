# Changelog

## 0.4.0 (unreleased)

- Refactor: split the old `ledgerlite/core.py` into `accounts.py` and `transactions.py`.
- Refactor: moved the text helpers from `ledgerlite/formatting.py` into the reports
  package (`ledgerlite/reports/formatting.py`), since only reports use them.
- Accounts can now list their own postings (`Account.postings()`).

## 0.3.2

- CSV importer accepts amounts with thousands separators (`1,234.50`).

## 0.3.0

- Trial balance report.
- Account statements with running balance.
