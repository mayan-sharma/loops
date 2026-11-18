"""A minimal dispatcher on top of the router, used by the internal admin service."""

from __future__ import annotations

from .routing import Match, Redirect, Router


class App:
    def __init__(self, router: Router | None = None):
        self.router = router or Router()

    def route(self, pattern: str, name: str | None = None):
        return self.router.route(pattern, name)

    def handle(self, path: str) -> tuple[int, dict[str, str], str]:
        """``(status, headers, body)`` for a GET of ``path``."""
        result = self.router.match(path)
        if isinstance(result, Match):
            return 200, {}, str(result.handler(**result.params))
        if isinstance(result, Redirect):
            return result.status, {"Location": result.location}, ""
        return 404, {}, "Not Found"
