"""The ``members`` listing."""

from __future__ import annotations

from typing import Sequence

from shelfmate.formatters.table import render_table
from shelfmate.services import MemberEntry
from shelfmate.utils.text import truncate

NAME_WIDTH = 24
NO_VALUE = "-"


def render_members(entries: Sequence[MemberEntry]) -> str:
    if not entries:
        return "No members registered."
    headers = ["ID", "Name", "Email", "Active loans"]
    rows = [
        [
            str(entry.member.id),
            truncate(entry.member.name, NAME_WIDTH),
            entry.member.email or NO_VALUE,
            str(entry.active_loans),
        ]
        for entry in entries
    ]
    return "\n".join(render_table(headers, rows, align="rllr"))
