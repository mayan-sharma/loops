"""How requests reach the API. Tests swap in a fake transport."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Protocol

from .errors import ConnectionFailed


@dataclass
class Response:
    status: int
    body: Any = field(default_factory=dict)


class Transport(Protocol):
    def request(self, method: str, path: str, body: Any = None) -> Response:
        """Send one request. Raises ConnectionFailed if no response arrives."""


class HttpTransport:
    """JSON over HTTPS using urllib."""

    def __init__(self, base_url: str, token: str, timeout: float = 10.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.timeout = timeout

    def request(self, method: str, path: str, body: Any = None) -> Response:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(
            self.base_url + path,
            data=data,
            method=method,
            headers={
                "Authorization": f"Bearer {self.token}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return Response(resp.status, _decode(resp.read()))
        except urllib.error.HTTPError as exc:
            return Response(exc.code, _decode(exc.read()))
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ConnectionFailed(str(exc)) from exc


def _decode(raw: bytes) -> Any:
    if not raw:
        return {}
    try:
        return json.loads(raw)
    except ValueError:
        return {"error": raw.decode("utf-8", "replace")}
