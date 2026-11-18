"""The `list` command's table of individual expenses."""

from __future__ import annotations

from spendwise.formatters.money import format_count, format_money
from spendwise.formatters.table import Column, render_table
from spendwise.models.expense import Expense

COLUMNS = [
    Column("ID", 3, "right"),
    Column("Date", 10),
    Column("Category", 14),
    Column("Merchant", 24),
    Column("Amount", 10, "right"),
]


def render_listing(expenses: list[Expense], category_names: dict[str, str], show_notes: bool = False) -> str:
    rows = []
    for expense in expenses:
        merchant = expense.merchant
        if show_notes and expense.note:
            merchant = f"{merchant} ({expense.note})"
        rows.append([
            str(expense.id),
            expense.date.isoformat(),
            category_names.get(expense.category, expense.category),
            merchant,
            format_money(expense.amount_cents),
        ])
    lines = render_table(COLUMNS, rows)
    total = sum(e.amount_cents for e in expenses)
    lines.append("")
    lines.append(f"{format_count(len(expenses), 'expense')}, total {format_money(total)}")
    return "\n".join(lines) + "\n"
