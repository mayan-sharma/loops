"""Reproducible .tar.gz backups with a SHA-256 manifest.

python backup.py create SRC ARCHIVE [--exclude GLOB ...]
python backup.py verify ARCHIVE
"""
import argparse
import fnmatch
import gzip
import hashlib
import io
import os
import stat
import sys
import tarfile

MANIFEST = "MANIFEST.sha256"


def excluded(rel, name, patterns):
    return any(fnmatch.fnmatchcase(rel, p) or fnmatch.fnmatchcase(name, p) for p in patterns)


def collect(src, patterns):
    """(member name, absolute path) for every regular file to archive, unsorted."""
    found = []

    def walk(directory, prefix):
        with os.scandir(directory) as entries:
            for entry in entries:
                rel = prefix + entry.name
                if entry.is_symlink() or excluded(rel, entry.name, patterns):
                    continue
                if entry.is_dir(follow_symlinks=False):
                    walk(entry.path, rel + "/")
                elif entry.is_file(follow_symlinks=False):
                    found.append((rel, entry.path))

    walk(src, "")
    return found


def tarinfo(name, size, mode):
    info = tarfile.TarInfo(name)
    info.size = size
    info.mode = mode
    info.mtime = 0
    info.uid = info.gid = 0
    info.uname = info.gname = ""
    info.type = tarfile.REGTYPE
    return info


def create(src, archive, patterns):
    if not os.path.isdir(src):
        print(f"backup: not a directory: {src}", file=sys.stderr)
        return 2
    files = sorted(collect(src, patterns))
    manifest = []
    with open(archive, "wb") as raw, \
            gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as gz, \
            tarfile.open(fileobj=gz, mode="w", format=tarfile.PAX_FORMAT) as tar:
        for name, path in files:
            with open(path, "rb") as fh:
                data = fh.read()
            mode = stat.S_IMODE(os.stat(path).st_mode)
            tar.addfile(tarinfo(name, len(data), mode), io.BytesIO(data))
            manifest.append(f"{hashlib.sha256(data).hexdigest()}  {name}\n")
        body = "".join(manifest).encode("utf-8")
        tar.addfile(tarinfo(MANIFEST, len(body), 0o644), io.BytesIO(body))
    print(f"archived {len(files)} files")
    return 0


def verify(archive):
    try:
        with tarfile.open(archive, "r:gz") as tar:
            contents = {}
            for member in tar.getmembers():
                if member.isfile():
                    contents[member.name] = tar.extractfile(member).read()
    except (OSError, EOFError, tarfile.TarError) as exc:
        print(f"backup: cannot read {archive}: {exc}", file=sys.stderr)
        return 2
    if MANIFEST not in contents:
        print("NO MANIFEST")
        return 1
    listed = {}
    for line in contents.pop(MANIFEST).decode("utf-8").splitlines():
        digest, _, name = line.partition("  ")
        listed[name] = digest
    problems = []
    for name, digest in listed.items():
        if name not in contents:
            problems.append((name, "MISSING"))
        elif hashlib.sha256(contents[name]).hexdigest() != digest:
            problems.append((name, "MISMATCH"))
    problems += [(name, "EXTRA") for name in contents if name not in listed]
    if not problems:
        print("OK")
        return 0
    for name, kind in sorted(problems):
        print(f"{kind} {name}")
    return 1


def main(argv):
    parser = argparse.ArgumentParser(prog="backup.py")
    sub = parser.add_subparsers(dest="command", required=True)
    c = sub.add_parser("create")
    c.add_argument("src")
    c.add_argument("archive")
    c.add_argument("--exclude", action="append", default=[], metavar="GLOB")
    v = sub.add_parser("verify")
    v.add_argument("archive")
    args = parser.parse_args(argv)
    if args.command == "create":
        return create(args.src, args.archive, args.exclude)
    return verify(args.archive)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
