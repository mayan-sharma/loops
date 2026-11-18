The test suite for `ledgerlite` (in `/app`) won't even start since the 0.4.0 refactor
(see `CHANGELOG.md`). Running `python -m pytest` from `/app` now dies during collection
with import errors.

Please fix the package so the whole suite runs and passes.

- Don't change the tests; they describe the behaviour we want.
- Don't change public behaviour: everything importable before stays importable from the
  same place (`ledgerlite`, `ledgerlite.accounts`, `ledgerlite.transactions`,
  `ledgerlite.ledger`, `ledgerlite.money`, `ledgerlite.reports`,
  `ledgerlite.reports.formatting`, `ledgerlite.importers`, ...), and the classes keep
  their validation (for example, `Account.add_posting` still rejects anything that is not
  a `Posting`).
- Every module should import cleanly on its own, whichever one a script happens to
  import first.
