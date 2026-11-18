"""Wiring: one place that builds repositories and services for a data directory."""

from __future__ import annotations

from functools import cached_property
from pathlib import Path

from spendwise.repositories.category_repository import CategoryRepository
from spendwise.repositories.expense_repository import ExpenseRepository
from spendwise.repositories.rate_repository import RateRepository
from spendwise.services.budget_service import BudgetService
from spendwise.services.expense_service import ExpenseService
from spendwise.services.export_service import ExportService
from spendwise.services.import_service import ImportService
from spendwise.services.report_service import ReportService
from spendwise.utils.config import Settings, load_settings


class AppContext:
    """Lazily constructed collaborators for the CLI commands."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    @classmethod
    def from_args(cls, args) -> "AppContext":
        return cls(load_settings(getattr(args, "data_dir", None)))

    @property
    def data_dir(self) -> Path:
        return self.settings.data_dir

    @cached_property
    def expense_repo(self) -> ExpenseRepository:
        return ExpenseRepository(self.data_dir)

    @cached_property
    def category_repo(self) -> CategoryRepository:
        return CategoryRepository(self.data_dir)

    @cached_property
    def rate_repo(self) -> RateRepository:
        return RateRepository(self.data_dir)

    @cached_property
    def expense_service(self) -> ExpenseService:
        return ExpenseService(self.expense_repo, self.category_repo)

    @cached_property
    def report_service(self) -> ReportService:
        return ReportService(self.expense_repo, self.category_repo)

    @cached_property
    def budget_service(self) -> BudgetService:
        return BudgetService(self.expense_repo, self.category_repo)

    @cached_property
    def export_service(self) -> ExportService:
        return ExportService(self.expense_repo, self.category_repo)

    @cached_property
    def import_service(self) -> ImportService:
        return ImportService(self.expense_repo, self.category_repo)

    def category_names(self) -> dict[str, str]:
        return {c.id: c.name for c in self.category_repo.all()}
