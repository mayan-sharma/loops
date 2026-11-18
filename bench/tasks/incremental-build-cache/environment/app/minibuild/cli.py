"""``python -m minibuild [--dir DIR] build|status [TARGET ...]`` and ``... clean``."""

import argparse
import sys

from . import builder
from .errors import BuildError, ConfigError
from .project import load_project


def build_parser():
    parser = argparse.ArgumentParser(prog="minibuild", description="A tiny incremental build tool.")
    parser.add_argument("--dir", default=".", help="project directory (default: current directory)")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("build", help="bring targets up to date")
    p.add_argument("targets", nargs="*")
    p = sub.add_parser("status", help="show which targets are stale")
    p.add_argument("targets", nargs="*")
    sub.add_parser("clean", help="delete all outputs and the cache")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        project = load_project(args.dir)
        if args.command == "build":
            builder.build(project, args.targets)
        elif args.command == "status":
            builder.status(project, args.targets)
        else:
            builder.clean(project)
    except ConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except BuildError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0
