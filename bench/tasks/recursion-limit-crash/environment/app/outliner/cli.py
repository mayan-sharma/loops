"""``python -m outliner FILE [--format FORMAT] [--max-depth N] [--numbered]``"""

import argparse
import sys
from pathlib import Path

from .errors import OutlineError
from .parser import parse
from .render import render_flat, render_html, render_markdown, render_toc, to_outline
from .stats import render_stats
from .transform import prune

FORMATS = ("html", "md", "toc", "flat", "outline", "stats")


def build_parser():
    parser = argparse.ArgumentParser(prog="outliner", description="Render an outline file.")
    parser.add_argument("file", help="the outline file to read")
    parser.add_argument("-f", "--format", choices=FORMATS, default="html")
    parser.add_argument("--max-depth", type=int, metavar="N",
                        help="drop sections nested deeper than N levels")
    parser.add_argument("--numbered", action="store_true",
                        help="number the headings (html only)")
    return parser


def render(doc, fmt, numbered=False):
    if fmt == "html":
        return render_html(doc, numbered=numbered)
    if fmt == "md":
        return render_markdown(doc)
    if fmt == "toc":
        return render_toc(doc)
    if fmt == "flat":
        return render_flat(doc)
    if fmt == "outline":
        return to_outline(doc)
    return render_stats(doc)


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.max_depth is not None and args.max_depth < 1:
        print("error: --max-depth must be at least 1", file=sys.stderr)
        return 2
    try:
        text = Path(args.file).read_text(encoding="utf-8")
    except OSError:
        print(f"error: cannot read {args.file}", file=sys.stderr)
        return 1
    try:
        doc = parse(text)
    except OutlineError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if args.max_depth is not None:
        doc = prune(doc, args.max_depth)
    sys.stdout.write(render(doc, args.format, numbered=args.numbered))
    return 0
