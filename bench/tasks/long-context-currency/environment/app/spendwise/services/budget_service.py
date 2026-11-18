"""Comparing a month's spending against the category budgets."""

from __future__ import annotations

from spendwise.models.budget import BudgetLine, BudgetSummary
from spendwise.repositories.category_repository import CategoryRepository
from spendwise.repositories.expense_repository import ExpenseRepository
from spendwise.services.filters import DateRange, ExpenseFilter


class BudgetService:
    def __init__(self, expenses: ExpenseRepository, categories: CategoryRepository) -> None:
        self.expenses = expenses
        self.categories = categories

    def spent_by_category(self, month: str) -> dict[str, int]:
        flt = ExpenseFilter(dates=DateRange.for_month(month))
        spent: dict[str, int] = {}
        for expense in flt.apply(self.expenses.all()):
            spent[expense.category] = spent.get(expense.category, 0) + expense.amount_cents
        return spent

    def summary(self, month: str) -> BudgetSummary:
        spent = self.spent_by_category(month)
        lines = []
        budgeted_ids = set()
        for category in self.categories.budgeted():
            budgeted_ids.add(category.id)
            lines.append(BudgetLine(
                category_id=category.id,
                category_name=category.name,
                budget_cents=category.monthly_budget_cents or 0,
                spent_cents=spent.get(category.id, 0),
            ))
        unbudgeted = sum(cents for cid, cents in spent.items() if cid not in budgeted_ids)
        return BudgetSummary(month=month, lines=lines, unbudgeted_cents=unbudgeted)
