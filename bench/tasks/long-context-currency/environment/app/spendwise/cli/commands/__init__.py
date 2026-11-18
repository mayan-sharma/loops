"""CLI subcommands. Each module has ``register(subparsers)`` and ``run(args, ctx)``."""

from spendwise.cli.commands import (
    add,
    budget,
    categories,
    edit,
    export,
    import_cmd,
    list_cmd,
    report,
    stats,
)

COMMANDS = [add, edit, list_cmd, report, stats, budget, export, import_cmd, categories]

__all__ = ["COMMANDS"]
