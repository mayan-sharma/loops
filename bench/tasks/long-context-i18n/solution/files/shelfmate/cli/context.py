"""Everything a command needs, wired together once per invocation."""

from __future__ import annotations

import datetime as dt
from functools import cached_property
from pathlib import Path

from shelfmate.i18n import ENGLISH, Translator
from shelfmate.repositories import BookRepository, JsonStore, LoanRepository, MemberRepository
from shelfmate.services import CatalogService, LoanService, MemberService, ReportService
from shelfmate.utils.config import Settings


class AppContext:
    def __init__(self, data_dir: Path, today: dt.date, settings: Settings | None = None,
                 translator: Translator = ENGLISH):
        self.data_dir = Path(data_dir)
        self.today = today
        self.settings = settings or Settings()
        self.t = translator

    # --- repositories -----------------------------------------------------------------

    @cached_property
    def book_repo(self) -> BookRepository:
        return BookRepository(JsonStore(self.data_dir / "books.json", "books"))

    @cached_property
    def member_repo(self) -> MemberRepository:
        return MemberRepository(JsonStore(self.data_dir / "members.json", "members"))

    @cached_property
    def loan_repo(self) -> LoanRepository:
        return LoanRepository(JsonStore(self.data_dir / "loans.json", "loans"))

    # --- services ---------------------------------------------------------------------

    @cached_property
    def catalog(self) -> CatalogService:
        return CatalogService(self.book_repo, self.loan_repo)

    @cached_property
    def members(self) -> MemberService:
        return MemberService(self.member_repo, self.loan_repo)

    @cached_property
    def loans(self) -> LoanService:
        return LoanService(self.loan_repo, self.catalog, self.members, self.settings, self.today)

    @cached_property
    def reports(self) -> ReportService:
        return ReportService(self.book_repo, self.member_repo, self.loan_repo, self.today)
