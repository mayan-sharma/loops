#!/usr/bin/env python3
"""Report the largest directories under ROOT by the total size of the files beneath them."""

import argparse
import fnmatch
import os
import sys


def load_patterns(path):
    patterns = []
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line and not line.startswith("#"):
                patterns.append(line)
    return patterns


def is_excluded(rel, name, patterns):
    return any(fnmatch.fnmatchcase(rel, p) or fnmatch.fnmatchcase(name, p) for p in patterns)


def directory_sizes(root, patterns):
    totals = {}

    def walk(path, rel):
        total = 0
        with os.scandir(path) as entries:
            for entry in entries:
                child = entry.name if rel == "." else f"{rel}/{entry.name}"
                if is_excluded(child, entry.name, patterns) or entry.is_symlink():
                    continue
                if entry.is_dir(follow_symlinks=False):
                    total += walk(entry.path, child)
                elif entry.is_file(follow_symlinks=False):
                    total += entry.stat(follow_symlinks=False).st_size
        totals[rel] = total
        return total

    walk(root, ".")
    return totals


def positive_int(text):
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return value


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root")
    parser.add_argument("--top", type=positive_int, default=10)
    parser.add_argument("--exclude-file")
    args = parser.parse_args(argv)

    if not os.path.isdir(args.root):
        print(f"du_report: error: not a directory: {args.root}", file=sys.stderr)
        return 2
    patterns = []
    if args.exclude_file:
        try:
            patterns = load_patterns(args.exclude_file)
        except OSError as exc:
            print(f"du_report: error: cannot read exclude file: {exc}", file=sys.stderr)
            return 2

    totals = directory_sizes(args.root, patterns)
    ranked = sorted(totals.items(), key=lambda item: (-item[1], item[0]))
    for rel, size in ranked[: args.top]:
        print(f"{size:>12}  {rel}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
