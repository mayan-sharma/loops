"""Entry point: ``python -m spendwise [--data-dir DIR] COMMAND ...``."""

from __future__ import annotations

import argparse
import sys

from spendwise import __version__
from spendwise.cli.commands import COMMANDS
from spendwise.cli.context import AppContext
from spendwise.utils.errors import SpendwiseError

DESCRIPTION = "Track expenses and see where the money goes."


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="spendwise", description=DESCRIPTION)
    parser.add_argument(
        "--data-dir",
        metavar="DIR",
        help="directory holding expenses.json and categories.json "
             "(default: $SPENDWISE_DATA_DIR, else ./data)",
    )
    parser.add_argument("--version", action="version", version=f"spendwise {__version__}")
    subparsers = parser.add_subparsers(dest="command", metavar="COMMAND")
    subparsers.required = True
    for command in COMMANDS:
        command.register(subparsers)
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the CLI and return the process exit status.

    User errors (``SpendwiseError``) are printed as ``error: <message>`` on stderr with
    status 1; argparse usage errors exit with status 2 as usual.
    """
    parser = build_parser()
    args = parser.parse_args(argv)
    ctx = AppContext.from_args(args)
    try:
        return args.handler(args, ctx) or 0
    except SpendwiseError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
