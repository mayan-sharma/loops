"""Summarise access logs: python logstats.py LOGDIR OUT"""
import gzip
import json
import re
import sys
from collections import Counter
from pathlib import Path

LINE = re.compile(
    r'(\S+) (\S+) (\S+) \[([^\]]+)\] "([A-Z]+) (/\S*) (HTTP/\S+)" (\d{3}) (\d+|-) '
    r'"([^"]*)" "([^"]*)" (\d+)'
)


def read_lines(path):
    data = path.read_bytes()
    if path.name.endswith(".gz"):
        data = gzip.decompress(data)
    for line in data.decode("utf-8", errors="replace").split("\n"):
        yield line.removesuffix("\r")


def nearest_rank(sorted_values, p):
    rank = (p * len(sorted_values) + 99) // 100
    return sorted_values[max(rank, 1) - 1]


def stats_for(logdir):
    statuses, paths, latencies = Counter(), Counter(), []
    for path in sorted(logdir.iterdir()):
        if not path.is_file() or not path.name.startswith("access.log"):
            continue
        for line in read_lines(path):
            m = LINE.fullmatch(line)
            if not m:
                continue
            statuses[m.group(8)] += 1
            paths[m.group(6).split("?", 1)[0]] += 1
            latencies.append(int(m.group(12)))
    latencies.sort()
    top = sorted(paths.items(), key=lambda kv: (-kv[1], kv[0]))[:5]
    return {
        "total_requests": len(latencies),
        "status_counts": dict(sorted(statuses.items())),
        "top_paths": [{"path": p, "count": n} for p, n in top],
        "latency_ms": {
            "p50": nearest_rank(latencies, 50) if latencies else None,
            "p95": nearest_rank(latencies, 95) if latencies else None,
        },
    }


def main(argv):
    if len(argv) != 2:
        print("usage: logstats.py LOGDIR OUT", file=sys.stderr)
        return 2
    logdir, out = Path(argv[0]), Path(argv[1])
    if not logdir.is_dir():
        print(f"logstats: not a directory: {logdir}", file=sys.stderr)
        return 2
    out.write_text(json.dumps(stats_for(logdir), indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
