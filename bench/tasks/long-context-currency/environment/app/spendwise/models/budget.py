"""Monthly budget status per category."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class BudgetLine:
    category_id: str
    category_name: str
    budget_cents: int
    spent_cents: int

    @property
    def remaining_cents(self) -> int:
        return self.budget_cents - self.spent_cents

    @property
    def over_budget(self) -> bool:
        return self.spent_cents > self.budget_cents

    @property
    def percent_used(self) -> float:
        if self.budget_cents == 0:
            return 0.0 if self.spent_cents <= 0 else 100.0
        return self.spent_cents / self.budget_cents * 100


@dataclass(frozen=True)
class BudgetSummary:
    month: str
    lines: list[BudgetLine] = field(default_factory=list)
    unbudgeted_cents: int = 0  # spending in categories without a budget

    @property
    def total_budget_cents(self) -> int:
        return sum(line.budget_cents for line in self.lines)

    @property
    def total_spent_cents(self) -> int:
        return sum(line.spent_cents for line in self.lines)

    @property
    def over_budget(self) -> list[BudgetLine]:
        return [line for line in self.lines if line.over_budget]
