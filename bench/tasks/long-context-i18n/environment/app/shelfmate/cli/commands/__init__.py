"""One module per group of commands; each has ``register(subparsers)``.

A command handler takes ``(ctx, args)`` and returns the text to print (or ``""``).
"""

from shelfmate.cli.commands import admin, books, export, loans, members, reports

COMMAND_MODULES = [books, members, loans, reports, export, admin]
