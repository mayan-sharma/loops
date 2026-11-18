"""Helpers shared by the command modules."""

from __future__ import annotations

import argparse
from typing import Callable

Handler = Callable[..., list[str]]


def add_action(actions, name: str, handler: Handler, help: str) -> argparse.ArgumentParser:
    parser = actions.add_parser(name, help=help, description=help)
    parser.set_defaults(handler=handler)
    return parser


def group(sub, name: str, help: str):
    """A command with actions of its own (``item add``, ``item list``, ...)."""
    parser = sub.add_parser(name, help=help, description=help)
    return parser.add_subparsers(dest="action", required=True, metavar="ACTION")


def plural(count: int, word: str) -> str:
    return f"{count} {word}" if count == 1 else f"{count} {word}s"
