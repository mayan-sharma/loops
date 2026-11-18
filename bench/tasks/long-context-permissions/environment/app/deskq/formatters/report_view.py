"""Rendering the queue summary and workload."""

from __future__ import annotations

from deskq.formatters.dates import age, short_datetime
from deskq.formatters.table import Column, render_table
from deskq.models.enums import Priority, Status
from deskq.services.report_service import Summary


def format_summary(summary: Summary) -> str:
    lines = [f"Queue summary ({short_datetime(summary.generated_at)} UTC)", ""]
    lines.append("By status:")
    for status in Status:
        lines.append(f"  {status.label:<12}{summary.by_status.get(status, 0):>4}")
    lines.append("")
    lines.append("Active by priority:")
    for priority in reversed(Priority):
        lines.append(f"  {priority.value:<12}{summary.by_priority.get(priority, 0):>4}")
    lines.append("")
    lines.append(f"Active tickets:        {summary.active}")
    lines.append(f"Unassigned:            {summary.unassigned}")
    lines.append(f"Overdue:               {summary.overdue}")
    lines.append(f"Closed in last 7 days: {summary.closed_last_7_days}")
    if summary.oldest_active is not None:
        oldest = summary.oldest_active
        lines.append(
            f"Oldest active:         {oldest.ref} ({age(oldest.created_at, summary.generated_at)})"
        )
    return "\n".join(lines)


def format_workload(rows: list[tuple[str, int]]) -> str:
    if not rows:
        return "No active tickets."
    columns = [Column("Assignee"), Column("Active", 6, ">")]
    return render_table(columns, [[name, str(count)] for name, count in rows])
