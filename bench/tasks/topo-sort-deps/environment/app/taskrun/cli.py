"""Command-line interface."""

import argparse
import subprocess
import sys

from .errors import TaskError
from .spec import Spec


def shell_execute(cmd: str) -> int:
    return subprocess.run(cmd, shell=True).returncode


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="taskrun")
    parser.add_argument("-f", "--file", default="tasks.json", help="tasks file (default: tasks.json)")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list", help="list tasks")
    run = sub.add_parser("run", help="run tasks")
    run.add_argument("targets", nargs="+", metavar="TARGET")
    run.add_argument("--dry-run", action="store_true", help="print what would run")
    return parser


def cmd_list(spec: Spec, args) -> int:
    for name in spec.names():
        print(f"{name}: {spec[name].cmd}")
    return 0


def cmd_run(spec: Spec, args, execute) -> int:
    for target in args.targets:
        if target not in spec:
            raise TaskError(f"unknown task {target!r}")
    order = list(dict.fromkeys(args.targets))
    for name in order:
        task = spec[name]
        if args.dry_run:
            print(f"would run {name}: {task.cmd}")
            continue
        print(f"running {name}: {task.cmd}", flush=True)
        code = execute(task.cmd)
        if code != 0:
            print(f"error: task {name!r} failed with exit code {code}", file=sys.stderr)
            return 1
    return 0


def main(argv=None, execute=None) -> int:
    args = build_parser().parse_args(argv)
    execute = execute or shell_execute
    try:
        spec = Spec.from_file(args.file)
        if args.command == "list":
            return cmd_list(spec, args)
        return cmd_run(spec, args, execute)
    except TaskError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
