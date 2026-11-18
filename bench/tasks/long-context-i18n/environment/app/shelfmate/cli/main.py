"""``python -m shelfmate [--data-dir DIR] [--today YYYY-MM-DD] COMMAND ...``

Exit status: 0 on success, 1 for an error in the request or the data (the message is
printed to stderr as ``error: ...``), 2 for a usage error.
"""

from __future__ import annotations

import argparse
import os
import sys
from typing import Mapping

from shelfmate.cli.commands import COMMAND_MODULES
from shelfmate.cli.context import AppContext
from shelfmate.errors import ShelfmateError
from shelfmate.utils.config import resolve_data_dir, resolve_today

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="shelfmate",
                                     description="Loans desk for a small community library.")
    parser.add_argument("--data-dir", help="directory with books.json, members.json, loans.json")
    parser.add_argument("--today", metavar="YYYY-MM-DD",
                        help="the date to work with (default: $SHELFMATE_TODAY or the system date)")
    sub = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")
    for module in COMMAND_MODULES:
        module.register(sub)
    return parser


def main(argv: list[str] | None = None, environ: Mapping[str, str] | None = None) -> int:
    environ = os.environ if environ is None else environ
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:  # argparse already printed the usage message
        return exc.code if isinstance(exc.code, int) else EXIT_USAGE

    try:
        ctx = AppContext(resolve_data_dir(args.data_dir, environ),
                         resolve_today(args.today, environ))
        output = args.handler(ctx, args)
    except ShelfmateError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_ERROR

    if output:
        print(output)
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
