"""Import a bank statement CSV (date,description,amount) into a ledger.

Each row becomes a transaction between the bank account and a counter account.
Rows are matched to counter accounts by keyword rules; unmatched rows go to the
suspense account so a human can reclassify them later.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field

from ledgerlite.money import Money


@dataclass
class ImportResult:
    imported: int = 0
    skipped: list[tuple[int, str]] = field(default_factory=list)  # (line number, reason)
    to_suspense: int = 0


def _clean_description(text: str) -> str:
    from ledgerlite.reports.formatting import squash_whitespace

    return squash_whitespace(text).upper()


def _counter_account(description: str, rules: dict[str, str], suspense: str) -> str:
    for keyword, account in rules.items():
        if keyword.upper() in description:
            return account
    return suspense


def import_bank_csv(
    ledger,
    source,
    bank_account: str,
    suspense_account: str = "equity:suspense",
    rules: dict[str, str] | None = None,
) -> ImportResult:
    """Import rows from `source` (a path or a CSV string with a header row).

    Positive amounts are money coming into the bank account. Rows that cannot be
    parsed are skipped and reported in `ImportResult.skipped`; good rows are still
    imported.
    """
    rules = rules or {}
    if isinstance(source, str) and "\n" in source:
        handle = io.StringIO(source)
    else:
        handle = open(source, newline="", encoding="utf-8")
    result = ImportResult()
    currency = ledger.account(bank_account).currency
    with handle:
        reader = csv.DictReader(handle)
        missing = {"date", "description", "amount"} - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"CSV is missing columns: {', '.join(sorted(missing))}")
        for row in reader:
            line_no = reader.line_num
            try:
                amount = Money.parse(row["amount"], currency)
            except ValueError as exc:
                result.skipped.append((line_no, str(exc)))
                continue
            if amount.is_zero():
                result.skipped.append((line_no, "zero amount"))
                continue
            description = _clean_description(row["description"])
            counter = _counter_account(description, rules, suspense_account)
            try:
                ledger.record(
                    row["date"].strip(),
                    description,
                    [(bank_account, amount), (counter, -amount)],
                )
            except (ValueError, KeyError) as exc:
                result.skipped.append((line_no, str(exc)))
                continue
            result.imported += 1
            if counter == suspense_account:
                result.to_suspense += 1
    return result
