"""`spendwise export`: write expenses as CSV or JSON."""

from __future__ import annotations

import sys
from pathlib import Path

from spendwise.cli.commands.common import add_filter_arguments, filter_from_args
from spendwise.services.export_service import FORMATS

HELP = "export expenses as CSV or JSON"


def register(subparsers) -> None:
    parser = subparsers.add_parser("export", help=HELP, description=HELP)
    add_filter_arguments(parser)
    parser.add_argument("--format", choices=FORMATS, default="csv")
    parser.add_argument("--output", "-o", metavar="PATH", help="file to write (default: stdout)")
    parser.set_defaults(handler=run)


def run(args, ctx) -> int:
    flt = filter_from_args(args)
    if args.output:
        count = ctx.export_service.write(Path(args.output), flt, args.format)
        print(f"Wrote {count} expenses to {args.output}", file=sys.stderr)
    else:
        sys.stdout.write(ctx.export_service.render(flt, args.format))
    return 0
