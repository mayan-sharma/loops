"""Command line: ``python -m cronsched next EXPR`` and ``python -m cronsched due CRONTAB``."""

from __future__ import annotations

import argparse
import datetime as dt
import sys
from pathlib import Path

from .errors import CronError
from .jobs import Scheduler
from .schedule import next_runs

TIME_FORMAT = "%Y-%m-%d %H:%M"


def _moment(text: str) -> dt.datetime:
    try:
        return dt.datetime.strptime(text, TIME_FORMAT)
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected YYYY-MM-DD HH:MM, got {text!r}") from None


def format_run(moment: dt.datetime) -> str:
    return moment.strftime("%Y-%m-%d %H:%M %a")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="cronsched")
    sub = parser.add_subparsers(dest="command", required=True)

    nxt = sub.add_parser("next", help="show the next run times of an expression")
    nxt.add_argument("expression")
    nxt.add_argument("--after", type=_moment, help="YYYY-MM-DD HH:MM (default: now)")
    nxt.add_argument("--count", type=int, default=1)

    due = sub.add_parser("due", help="list the crontab jobs that fire at a given minute")
    due.add_argument("crontab", type=Path)
    due.add_argument("--at", type=_moment, required=True, help="YYYY-MM-DD HH:MM")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "next":
            after = args.after or dt.datetime.now().replace(second=0, microsecond=0)
            for run in next_runs(args.expression, after, args.count):
                print(format_run(run))
        else:
            scheduler = Scheduler.from_crontab(args.crontab.read_text(encoding="utf-8"))
            for job in scheduler.due(args.at):
                print(f"{job.name}\t{job.command}")
    except (CronError, ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
