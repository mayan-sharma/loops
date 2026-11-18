"""The `budget` command's view of a BudgetSummary."""

from __future__ import annotations

from spendwise.formatters.money import format_money, format_percent
from spendwise.formatters.table import Column, render_table
from spendwise.models.budget import BudgetSummary

COLUMNS = [
    Column("Category", 16),
    Column("Budget", 10, "right"),
    Column("Spent", 10, "right"),
    Column("Remaining", 10, "right"),
    Column("Used", 6, "right"),
]


def render_budget(summary: BudgetSummary) -> str:
    if not summary.lines:
        return f"Budget for {summary.month}\n\nNo categories have a budget.\n"
    rows = []
    for line in summary.lines:
        flag = " !" if line.over_budget else ""
        rows.append([
            line.category_name,
            format_money(line.budget_cents),
            format_money(line.spent_cents),
            format_money(line.remaining_cents),
            format_percent(line.percent_used) + flag,
        ])
    total_budget, total_spent = summary.total_budget_cents, summary.total_spent_cents
    used = total_spent / total_budget * 100 if total_budget else 0.0
    footer = [
        "Total",
        format_money(total_budget),
        format_money(total_spent),
        format_money(total_budget - total_spent),
        format_percent(used),
    ]
    lines = [f"Budget for {summary.month}", ""] + render_table(COLUMNS, rows, footer)
    if summary.unbudgeted_cents:
        lines += ["", f"Spending outside budgeted categories: {format_money(summary.unbudgeted_cents)}"]
    over = summary.over_budget
    if over:
        lines += ["", "Over budget: " + ", ".join(line.category_name for line in over)]
    return "\n".join(lines) + "\n"
