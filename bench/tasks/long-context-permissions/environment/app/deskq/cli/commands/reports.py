"""Report command."""

from __future__ import annotations

from deskq.formatters import format_summary


def register(sub) -> None:
    p = sub.add_parser("report", help="queue health summary")
    p.set_defaults(handler=cmd_report)


def cmd_report(ctx, actor, args) -> str:
    return format_summary(ctx.reports.summary(actor))
