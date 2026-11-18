"""A small client for the carrier's parcel API."""

from __future__ import annotations

import random
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

from .backoff import retry
from .errors import ConnectionFailed, TransientError, error_for
from .transport import Response, Transport


@dataclass
class TrackingEvent:
    timestamp: str
    status: str
    location: str


class ParcelClient:
    def __init__(self, transport: Transport, *, sleep=time.sleep, rng=None) -> None:
        self.transport = transport
        self.sleep = sleep
        self.rng = rng if rng is not None else random.Random()

    def _call(self, method: str, path: str, body: Any = None) -> Any:
        response: Response = self.transport.request(method, path, body)
        if response.status >= 400:
            message = ""
            if isinstance(response.body, dict):
                message = str(response.body.get("error", ""))
            raise error_for(response.status, message)
        return response.body

    def get_shipment(self, shipment_id: str) -> dict:
        return self._call("GET", f"/shipments/{quote(shipment_id)}")

    def create_shipment(self, recipient: dict, parcels: list[dict]) -> dict:
        """Book a shipment. Not idempotent: every successful call books a new one."""
        return self._call("POST", "/shipments", {"recipient": recipient, "parcels": parcels})

    def track(self, tracking_number: str) -> list[TrackingEvent]:
        """Tracking events for a parcel, oldest first."""
        fetch = retry(
            attempts=4,
            base_delay=0.5,
            factor=2.0,
            max_delay=4.0,
            jitter=True,
            retry_on=(TransientError, ConnectionFailed),
            sleep=self.sleep,
            rng=self.rng,
        )(self._call)
        body = fetch("GET", f"/tracking/{quote(tracking_number)}")
        return [TrackingEvent(e["timestamp"], e["status"], e["location"]) for e in body["events"]]
