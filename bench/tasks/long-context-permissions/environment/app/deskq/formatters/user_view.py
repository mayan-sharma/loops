"""Rendering users."""

from __future__ import annotations

from deskq.formatters.table import Column, render_table
from deskq.models.user import User


def format_user_list(users: list[User]) -> str:
    if not users:
        return "No users."
    columns = [Column("Username"), Column("Name"), Column("Role"), Column("Active")]
    rows = [[u.username, u.display_name, u.role.value, "yes" if u.active else "no"] for u in users]
    return render_table(columns, rows)


def format_user(user: User) -> str:
    state = "" if user.active else ", deactivated"
    return f"{user.username} ({user.display_name}, {user.role.value}{state})"
