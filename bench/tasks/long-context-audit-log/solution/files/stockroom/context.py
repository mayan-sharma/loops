"""The application context: settings, clock, actor, repositories and services for one
data directory.

Services get the context and take everything they need from it, so there is one place
that decides what "now" is and who is doing the work::

    ctx = AppContext(load_settings(data_dir), clock=FixedClock(moment), actor="maria")
    ctx.item_service.create("BOLT-M8", "Hex bolt M8x40", "0.12")

The CLI builds the context from ``--data-dir``, ``$STOCKROOM_NOW`` (clock) and
``--actor`` / ``$STOCKROOM_ACTOR`` (actor, default ``system``).
"""

from __future__ import annotations

from pathlib import Path

from stockroom.audit import AuditLog
from stockroom.clock import Clock, SystemClock, format_timestamp
from stockroom.config import Settings, load_settings
from stockroom.errors import ValidationError
from stockroom.repositories import (
    ItemRepository,
    JsonStore,
    LocationRepository,
    ReservationRepository,
    StockRepository,
)
from stockroom.services import (
    ImportService,
    ItemService,
    LocationService,
    ReportService,
    ReservationService,
    StockService,
    TransferService,
)

DEFAULT_ACTOR = "system"


def clean_actor(actor: str | None) -> str:
    """The name of whoever runs the command: one word, at most 40 characters."""
    name = (actor or "").strip()
    if not name or len(name.split()) != 1 or len(name) > 40:
        raise ValidationError(f"invalid actor {actor!r} (one word, at most 40 characters)")
    return name


class AppContext:
    def __init__(self, settings: Settings, clock: Clock | None = None,
                 actor: str = DEFAULT_ACTOR) -> None:
        self.settings = settings
        self.clock = clock or SystemClock()
        # Who is doing the work; recorded in every audit entry.
        self.actor = clean_actor(actor)
        self.audit = AuditLog(settings.audit_log_path)

        self.items = ItemRepository(JsonStore(settings.items_path, "items"))
        self.locations = LocationRepository(JsonStore(settings.locations_path, "locations"))
        self.stock = StockRepository(JsonStore(settings.stock_path, "stock"))
        self.reservations = ReservationRepository(
            JsonStore(settings.reservations_path, "reservations")
        )

        self.item_service = ItemService(self)
        self.location_service = LocationService(self)
        self.stock_service = StockService(self)
        self.transfer_service = TransferService(self)
        self.import_service = ImportService(self)
        self.reservation_service = ReservationService(self)
        self.report_service = ReportService(self)

    @classmethod
    def for_data_dir(cls, data_dir: Path, clock: Clock | None = None,
                     actor: str = DEFAULT_ACTOR) -> "AppContext":
        return cls(load_settings(Path(data_dir)), clock=clock, actor=actor)

    def timestamp(self) -> str:
        """Now, as stored in the data files: ``2024-05-01T09:30:00Z``."""
        return format_timestamp(self.clock.now())

    def record(self, action: str, entity: str, entity_id: str, before: dict | None,
               after: dict | None, timestamp: str | None = None) -> None:
        """Append one entry to the audit trail (after the change has been saved)."""
        self.audit.append(timestamp or self.timestamp(), self.actor, action, entity,
                          entity_id, before, after)
