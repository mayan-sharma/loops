"""CSV and JSON exports of expenses (amounts in USD, no symbols)."""

from __future__ import annotations

import csv
import io
import json

from spendwise.formatters.money import format_plain
from spendwise.models.expense import Expense

CSV_COLUMNS = ["id", "date", "amount_usd", "category", "category_name", "merchant", "note", "tags"]


def expenses_to_csv(expenses: list[Expense], category_names: dict[str, str]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(CSV_COLUMNS)
    for e in expenses:
        writer.writerow([
            e.id,
            e.date.isoformat(),
            format_plain(e.amount_cents),
            e.category,
            category_names.get(e.category, e.category),
            e.merchant,
            e.note,
            ";".join(e.tags),
        ])
    return buf.getvalue()


def expenses_to_json(expenses: list[Expense], category_names: dict[str, str]) -> str:
    records = []
    for e in expenses:
        record = e.to_dict()
        record["amount_usd"] = format_plain(e.amount_cents)
        record["category_name"] = category_names.get(e.category, e.category)
        records.append(record)
    return json.dumps(records, indent=2, ensure_ascii=False) + "\n"
