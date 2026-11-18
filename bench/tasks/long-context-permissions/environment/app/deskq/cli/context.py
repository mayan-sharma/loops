"""Wiring: repositories and services for one data directory."""

from __future__ import annotations

import os
from pathlib import Path

from deskq.errors import ValidationError
from deskq.models.user import User
from deskq.repositories import (
    AuditRepository,
    CommentRepository,
    TicketRepository,
    UserRepository,
)
from deskq.services import (
    AssignmentService,
    AuditLog,
    CommentService,
    ExportService,
    MaintenanceService,
    ReportService,
    SearchService,
    TicketService,
    UserService,
)
from deskq.utils.clock import Clock

DEFAULT_DATA_DIR = Path(__file__).resolve().parents[2] / "data"


def resolve_data_dir(cli_value: str | None, environ: dict[str, str] | None = None) -> Path:
    """``--data-dir`` wins, then ``$DESKQ_DATA_DIR``, then the bundled ``data/``."""
    environ = os.environ if environ is None else environ
    if cli_value:
        return Path(cli_value)
    if environ.get("DESKQ_DATA_DIR"):
        return Path(environ["DESKQ_DATA_DIR"])
    return DEFAULT_DATA_DIR


class AppContext:
    def __init__(self, data_dir: Path, clock: Clock | None = None) -> None:
        self.data_dir = Path(data_dir)
        self.clock = clock or Clock()

        self.user_repo = UserRepository(self.data_dir)
        self.ticket_repo = TicketRepository(self.data_dir)
        self.comment_repo = CommentRepository(self.data_dir)
        self.audit_log = AuditLog(AuditRepository(self.data_dir), self.clock)

        self.tickets = TicketService(self.ticket_repo, self.comment_repo, self.audit_log, self.clock)
        self.comments = CommentService(self.ticket_repo, self.comment_repo, self.audit_log, self.clock)
        self.assignments = AssignmentService(self.ticket_repo, self.user_repo, self.audit_log, self.clock)
        self.users = UserService(self.user_repo, self.ticket_repo, self.audit_log)
        self.search = SearchService(self.ticket_repo, self.comment_repo)
        self.reports = ReportService(self.ticket_repo, self.clock)
        self.maintenance = MaintenanceService(self.ticket_repo, self.audit_log, self.clock)
        self.exports = ExportService(self.ticket_repo, self.comment_repo, self.clock)

    def actor(self, username: str) -> User:
        """The user running a command; must exist and be active."""
        user = self.user_repo.get(username)
        if not user.active:
            raise ValidationError(f"user {username!r} is deactivated")
        return user
