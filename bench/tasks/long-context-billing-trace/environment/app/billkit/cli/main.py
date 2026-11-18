"""Command-line entry point: ``python -m billkit [--data-dir DIR] COMMAND ...``."""

import argparse
import sys

from ..config import load_settings
from ..context import AppContext
from ..errors import BillkitError
from .commands import COMMANDS


def build_parser():
    parser = argparse.ArgumentParser(prog="billkit", description="Subscription billing.")
    parser.add_argument("--data-dir", help="data directory (default: $BILLKIT_DATA_DIR or ./data)")
    sub = parser.add_subparsers(dest="command", required=True)
    for command in COMMANDS:
        command.register(sub)
    return parser


def main(argv=None, out=None, err=None):
    out = out or sys.stdout
    err = err or sys.stderr
    args = build_parser().parse_args(argv)
    ctx = AppContext(load_settings(args.data_dir))
    try:
        return args.handler(ctx, args, out)
    except BillkitError as exc:
        err.write(f"error: {exc}\n")
        return 1
