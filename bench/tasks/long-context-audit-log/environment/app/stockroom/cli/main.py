"""``python -m stockroom [--data-dir DIR] [--actor NAME] COMMAND ACTION ...``

Exit status: 0 on success, 1 for an error in the request or the data (the message is
printed to stderr as ``error: ...`` and nothing is printed to stdout), 2 for a usage
error.

Environment: ``$STOCKROOM_DATA_DIR`` (data directory, ``--data-dir`` wins),
``$STOCKROOM_ACTOR`` (who is running the command, ``--actor`` wins, default
``system``), ``$STOCKROOM_NOW`` (pins the clock, e.g. ``2024-05-01T09:30:00Z``).
"""

from __future__ import annotations

import argparse
import os
import sys

from stockroom.cli.commands import COMMAND_MODULES
from stockroom.clock import clock_from_env
from stockroom.config import load_settings, resolve_data_dir
from stockroom.context import DEFAULT_ACTOR, AppContext
from stockroom.errors import StockroomError

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2
ACTOR_ENV = "STOCKROOM_ACTOR"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="stockroom", description="Warehouse inventory.")
    parser.add_argument("--data-dir", help="directory with items.json, locations.json, stock.json")
    parser.add_argument("--actor", metavar="NAME",
                        help=f"who is running the command (default: ${ACTOR_ENV} or {DEFAULT_ACTOR})")
    sub = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")
    for module in COMMAND_MODULES:
        module.register(sub)
    return parser


def build_context(args: argparse.Namespace, environ) -> AppContext:
    settings = load_settings(resolve_data_dir(args.data_dir, environ))
    actor = args.actor or environ.get(ACTOR_ENV) or DEFAULT_ACTOR
    return AppContext(settings, clock=clock_from_env(environ), actor=actor)


def main(argv: list[str] | None = None, environ: dict[str, str] | None = None) -> int:
    environ = os.environ if environ is None else environ
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:  # argparse already printed the usage message
        return exc.code if isinstance(exc.code, int) else EXIT_USAGE

    try:
        ctx = build_context(args, environ)
        lines = args.handler(ctx, args)
    except StockroomError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_ERROR

    for line in lines:
        print(line)
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
