"""``python -m deskq [--data-dir DIR] [--as USER] COMMAND ...``

Exit status: 0 on success, 1 for an error in the request or the data (the message is
printed to stderr as ``error: ...``), 2 for a usage error, 3 when the user's role does
not allow the command.
"""

from __future__ import annotations

import argparse
import os
import sys

from deskq.cli.commands import COMMAND_MODULES
from deskq.cli.context import AppContext, resolve_data_dir
from deskq.errors import DeskqError, PermissionDenied
from deskq.utils.clock import clock_from_env

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2
EXIT_PERMISSION = 3


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="deskq", description="A small helpdesk.")
    parser.add_argument("--data-dir", help="directory with users.json, tickets.json, ...")
    parser.add_argument("--as", dest="actor", metavar="USER",
                        help="the user running the command (default: $DESKQ_USER)")
    sub = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")
    for module in COMMAND_MODULES:
        module.register(sub)
    return parser


def main(argv: list[str] | None = None, environ: dict[str, str] | None = None) -> int:
    environ = os.environ if environ is None else environ
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:  # argparse already printed the usage message
        return exc.code if isinstance(exc.code, int) else EXIT_USAGE

    username = args.actor or environ.get("DESKQ_USER")
    if not username:
        print("error: no user given (use --as USER or set DESKQ_USER)", file=sys.stderr)
        return EXIT_USAGE

    try:
        ctx = AppContext(resolve_data_dir(args.data_dir, environ), clock_from_env(environ))
        actor = ctx.actor(username)
        output = args.handler(ctx, actor, args)
    except PermissionDenied as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_PERMISSION
    except DeskqError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_ERROR

    if output:
        print(output)
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
