"""Argument helpers shared by the command modules."""

from __future__ import annotations

import argparse


def positive_int(text: str) -> int:
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a number: '{text}'") from None
    if value < 1:
        raise argparse.ArgumentTypeError(f"must be at least 1: '{text}'")
    return value


def add_isbn_and_member(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("isbn", metavar="ISBN")
    parser.add_argument("member_id", metavar="MEMBER_ID", type=positive_int)
