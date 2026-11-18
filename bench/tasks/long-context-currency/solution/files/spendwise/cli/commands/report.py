"""`spendwise report`: spending grouped by category, month or merchant."""

from __future__ import annotations

from spendwise.cli.commands.common import add_filter_arguments, filter_from_args, positive_int
from spendwise.formatters.markdown_report import render_report_markdown
from spendwise.formatters.text_report import render_report
from spendwise.models.report import GROUPINGS

HELP = "summarise spending by category, month or merchant"

RENDERERS = {"text": render_report, "markdown": render_report_markdown}


def register(subparsers) -> None:
    parser = subparsers.add_parser("report", help=HELP, description=HELP)
    add_filter_arguments(parser)
    parser.add_argument("--by", choices=GROUPINGS, default="category", help="grouping (default: category)")
    parser.add_argument("--top", type=positive_int, metavar="N",
                        help="show the N largest groups and fold the rest into 'Other'")
    parser.add_argument("--format", choices=sorted(RENDERERS), default="text",
                        help="output format (default: text)")
    parser.add_argument("--currency", metavar="CODE", default="USD",
                        help="show amounts in this currency, using data/rates.json (default: USD)")
    parser.set_defaults(handler=run)


def run(args, ctx) -> int:
    currency = ctx.rate_repo.get(args.currency)
    flt = filter_from_args(args)
    report = ctx.report_service.build_report(flt, group_by=args.by, top=args.top)
    if report is None:
        print(f"No expenses found ({flt.describe()}).")
        return 0
    print(RENDERERS[args.format](report, currency), end="")
    return 0
