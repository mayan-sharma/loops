"""Housekeeping and export commands: close-stale, export."""

from __future__ import annotations

from deskq.formatters import format_ticket_list


def register(sub) -> None:
    p = sub.add_parser("close-stale", help="close tickets waiting on the customer for too long")
    p.add_argument("--days", type=int, default=14)
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(handler=cmd_close_stale)

    p = sub.add_parser("export", help="export tickets as CSV or JSON")
    p.add_argument("--format", choices=["csv", "json"], default="csv")
    p.add_argument("--open-only", action="store_true")
    p.set_defaults(handler=cmd_export)


def cmd_close_stale(ctx, actor, args) -> str:
    tickets = ctx.maintenance.close_stale(actor, args.days, dry_run=args.dry_run)
    if not tickets:
        return "No stale tickets."
    verb = "Would close" if args.dry_run else "Closed"
    return f"{verb} {len(tickets)} stale ticket(s):\n" + format_ticket_list(tickets, ctx.clock.now())


def cmd_export(ctx, actor, args) -> str:
    return ctx.exports.export(actor, args.format, include_closed=not args.open_only)
