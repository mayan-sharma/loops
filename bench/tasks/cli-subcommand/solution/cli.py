"""Command-line interface: ``todo [--store PATH] <command> ...``."""

from __future__ import annotations

import argparse
import os
import re
import sys
from datetime import date
from pathlib import Path

from .models import Item
from .store import Store, StoreError

DEFAULT_STORE = "todo.json"
ARCHIVE_NAME = "archive.json"


def today() -> date:
    return date.today()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="todo", description="A tiny todo list.")
    parser.add_argument(
        "--store",
        default=os.environ.get("TODO_STORE", DEFAULT_STORE),
        metavar="PATH",
        help="JSON file holding the items (default: %(default)s)",
    )
    sub = parser.add_subparsers(dest="command", required=True, metavar="command")

    add = sub.add_parser("add", help="add an item")
    add.add_argument("title", nargs="+", help="item title")
    add.set_defaults(func=cmd_add)

    lst = sub.add_parser("list", help="show items")
    lst.add_argument("--pending", action="store_true", help="hide completed items")
    lst.set_defaults(func=cmd_list)

    done = sub.add_parser("done", help="mark an item as completed")
    done.add_argument("id", type=int, help="item id")
    done.set_defaults(func=cmd_done)

    archive = sub.add_parser("archive", help="move old completed items to archive.json")
    archive.add_argument(
        "--before",
        required=True,
        type=parse_date,
        metavar="YYYY-MM-DD",
        help="archive items completed before this date",
    )
    archive.set_defaults(func=cmd_archive)

    return parser


def parse_date(text: str) -> date:
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        try:
            return date.fromisoformat(text)
        except ValueError:
            pass
    raise argparse.ArgumentTypeError(f"invalid date {text!r}, expected YYYY-MM-DD")


def cmd_add(store: Store, args: argparse.Namespace) -> int:
    title = " ".join(args.title).strip()
    if not title:
        print("error: title cannot be empty", file=sys.stderr)
        return 1
    items = store.load()
    item = Item(id=Store.next_id(items), title=title, created=today().isoformat())
    items.append(item)
    store.save(items)
    print(f"Added {item.id}: {item.title}")
    return 0


def format_item(item: Item) -> str:
    mark = "x" if item.done else " "
    line = f"{item.id:>3} [{mark}] {item.title}"
    if item.done and item.completed:
        line += f" (done {item.completed})"
    return line


def cmd_list(store: Store, args: argparse.Namespace) -> int:
    items = [item for item in store.load() if not (args.pending and item.done)]
    if not items:
        print("No items.")
        return 0
    for item in items:
        print(format_item(item))
    return 0


def cmd_done(store: Store, args: argparse.Namespace) -> int:
    items = store.load()
    for item in items:
        if item.id == args.id:
            if item.done:
                print(f"Item {item.id} is already done.")
                return 0
            item.mark_done(today())
            store.save(items)
            print(f"Completed {item.id}: {item.title}")
            return 0
    print(f"error: no item with id {args.id}", file=sys.stderr)
    return 1


def cmd_archive(store: Store, args: argparse.Namespace) -> int:
    items = store.load()
    keep: list[Item] = []
    moved: list[Item] = []
    for item in items:
        completed = item.completed_date() if item.done else None
        if completed is not None and completed < args.before:
            moved.append(item)
        else:
            keep.append(item)
    if moved:
        archive = Store(Path(store.path).parent / ARCHIVE_NAME)
        archive.save(archive.load() + moved)
        store.save(keep)
    print(f"Archived {len(moved)} item(s).")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    store = Store(args.store)
    try:
        return args.func(store, args)
    except StoreError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
