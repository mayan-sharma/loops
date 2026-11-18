"""python -m importer INCOMING_DIR OUT_FILE

Reads every *.csv file directly inside INCOMING_DIR (in file-name order), turns each
row into a customer record and writes all records, sorted by id, to OUT_FILE as JSON.
"""

import json
import sys
from pathlib import Path

from .normalize import normalize_row
from .reader import read_rows


def import_dir(incoming):
    files = sorted(p for p in Path(incoming).iterdir() if p.is_file() and p.suffix == ".csv")
    records = []
    for path in files:
        for row in read_rows(path):
            record = normalize_row(row, path.name)
            if record is not None:
                records.append(record)
    records.sort(key=lambda r: r["id"])
    return records, len(files)


def write_json(records, out):
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes((json.dumps(records, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def main(argv):
    if len(argv) != 2:
        print("usage: python -m importer INCOMING_DIR OUT_FILE", file=sys.stderr)
        return 2
    records, nfiles = import_dir(argv[0])
    write_json(records, argv[1])
    print(f"imported {len(records)} customers from {nfiles} files")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
