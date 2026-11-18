"""``import items FILE``"""

from __future__ import annotations

from pathlib import Path

from stockroom.cli.commands.common import add_action, group


def register(sub) -> None:
    actions = group(sub, "import", "bulk imports")
    p = add_action(actions, "items", cmd_items, "create or update items from a CSV file")
    p.add_argument("file")


def cmd_items(ctx, args) -> list[str]:
    result = ctx.import_service.import_items(Path(args.file))
    lines = [str(error) for error in result.rejected]
    lines.append(
        f"imported {result.file}: {len(result.created)} created, {len(result.updated)} updated, "
        f"{len(result.unchanged)} unchanged, {len(result.rejected)} rejected"
    )
    return lines
