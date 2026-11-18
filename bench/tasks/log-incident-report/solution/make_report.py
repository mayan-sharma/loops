"""Summarise ERROR lines from the rotated logs into report.json."""
import gzip
import json
import re
import sys
from datetime import datetime
from pathlib import Path

LINE = re.compile(
    r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z) (DEBUG|INFO |WARN |ERROR) \[[a-z]+\] (.*)$"
)
CODE = re.compile(r"^(E\d{4}) ")


def lines(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            yield line.rstrip("\r\n")


def main(app):
    logs = app / "logs"
    stats = {}
    for name in ("app.log", "app.log.1", "app.log.2.gz", "app.log.3.gz"):
        for line in lines(logs / name):
            m = LINE.match(line)
            if not m or m.group(2) != "ERROR":
                continue
            try:
                datetime.strptime(m.group(1), "%Y-%m-%dT%H:%M:%S.%fZ")
            except ValueError:
                continue
            c = CODE.match(m.group(3))
            if not c:
                continue
            code, stamp = c.group(1), m.group(1)
            count, first = stats.get(code, (0, stamp))
            stats[code] = (count + 1, min(first, stamp))
    report = {
        "total_errors": sum(c for c, _ in stats.values()),
        "codes": [
            {"code": k, "count": v[0], "first_seen": v[1]} for k, v in sorted(stats.items())
        ],
    }
    (app / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path.cwd())
