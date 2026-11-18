"""``python -m sitegen SRC OUT``: build every markdown file in SRC into OUT."""

from __future__ import annotations

import argparse
import sys

from .site import build_site


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sitegen", description=__doc__)
    parser.add_argument("src", help="directory of .md files")
    parser.add_argument("out", help="output directory")
    args = parser.parse_args(argv)
    try:
        written = build_site(args.src, args.out)
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"Wrote {len(written)} page(s) to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
