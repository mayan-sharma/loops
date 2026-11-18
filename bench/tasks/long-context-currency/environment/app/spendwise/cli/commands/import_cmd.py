"""`spendwise import`: load expenses from a bank CSV export."""

from __future__ import annotations

from pathlib import Path

from spendwise.formatters.money import format_count, format_money
from spendwise.utils.errors import ValidationError

HELP = "import expenses from a bank CSV export"


def register(subparsers) -> None:
    parser = subparsers.add_parser("import", help=HELP, description=HELP)
    parser.add_argument("path", help="CSV file with date, amount and merchant columns")
    parser.add_argument("--category", default="uncategorized",
                        help="category for rows without a category column")
    parser.add_argument("--positive-spending", action="store_true",
                        help="the file lists spending as positive numbers")
    parser.add_argument("--dry-run", action="store_true", help="check the file but save nothing")
    parser.set_defaults(handler=run)


def run(args, ctx) -> int:
    path = Path(args.path)
    if not path.is_file():
        raise ValidationError(f"no such file: {path}")
    report = ctx.import_service.run(
        path.read_text(encoding="utf-8-sig"),
        dry_run=args.dry_run,
        default_category=args.category.lower(),
        spending_is_positive=args.positive_spending,
    )
    total = sum(e.amount_cents for e in report.imported)
    verb = "Would import" if args.dry_run else "Imported"
    print(f"{verb} {format_count(len(report.imported), 'expense')} totalling {format_money(total)}")
    for line, reason in report.rejected:
        print(f"  line {line}: {reason}")
    return 0 if report.ok else 4
