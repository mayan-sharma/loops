import gzip
import json
import random
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest

SCRIPT = Path.cwd() / "logstats.py"

EXPECTED_APP = {
    "total_requests": 1903,
    "status_counts": {"200": 1607, "302": 42, "304": 78, "400": 38, "401": 12,
                      "403": 9, "404": 72, "500": 33, "502": 12},
    "top_paths": [
        {"path": "/api/orders", "count": 412},
        {"path": "/api/products", "count": 377},
        {"path": "/healthz", "count": 301},
        {"path": "/api/cart", "count": 188},
        {"path": "/login", "count": 150},
    ],
    "latency_ms": {"p50": 30, "p95": 168},
}

KEYS = {"total_requests", "status_counts", "top_paths", "latency_ms"}


def line(path="/", status=200, latency=10, method="GET", ua="curl/8.4.0", size="512"):
    return (f'203.0.113.7 - - [02/Nov/2024:03:51:35 +0000] "{method} {path} HTTP/1.1" '
            f'{status} {size} "-" "{ua}" {latency}')


def write(logdir: Path, name: str, lines, gz=False, newline="\n"):
    logdir.mkdir(parents=True, exist_ok=True)
    data = b"".join((l.encode("utf-8") if isinstance(l, str) else l) + newline.encode()
                    for l in lines)
    if gz:
        data = gzip.compress(data, mtime=0)
    (logdir / name).write_bytes(data)


def run(*args):
    assert SCRIPT.is_file(), "logstats.py was not written"
    return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)],
                          capture_output=True, text=True, cwd=Path.cwd())


def stats(logdir: Path, tmp_path: Path):
    out = tmp_path / "out.json"
    proc = run(logdir, out)
    assert proc.returncode == 0, proc.stderr
    return json.loads(out.read_text(encoding="utf-8"))


# --- /app/stats.json

@pytest.fixture
def app_stats():
    path = Path.cwd() / "stats.json"
    assert path.is_file(), "stats.json was not written"
    return json.loads(path.read_text(encoding="utf-8"))


def test_hidden_app_stats_shape(app_stats):
    assert set(app_stats) == KEYS
    assert set(app_stats["latency_ms"]) == {"p50", "p95"}
    for entry in app_stats["top_paths"]:
        assert set(entry) == {"path", "count"}


def test_hidden_app_total_requests(app_stats):
    assert app_stats["total_requests"] == EXPECTED_APP["total_requests"]


def test_hidden_app_status_counts(app_stats):
    assert app_stats["status_counts"] == EXPECTED_APP["status_counts"]


def test_hidden_app_top_paths(app_stats):
    assert app_stats["top_paths"] == EXPECTED_APP["top_paths"]


def test_hidden_app_latency(app_stats):
    assert app_stats["latency_ms"] == EXPECTED_APP["latency_ms"]


def test_hidden_app_stats_exact(app_stats):
    assert app_stats == EXPECTED_APP


def test_hidden_script_reproduces_app_stats(tmp_path):
    assert stats(Path.cwd() / "logs", tmp_path) == EXPECTED_APP


# --- the script on other log directories

def test_hidden_tie_rule_and_query_strings(tmp_path):
    logs = tmp_path / "logs"
    lines = ([line("/b")] * 3 + [line("/a?x=1")] * 2 + [line("/a")] + [line("/zeta")] * 3
             + [line("/c?page=2")] * 2 + [line("/d")] * 2 + [line("/e")] * 2 + [line("/f")])
    write(logs, "access.log", lines)
    result = stats(logs, tmp_path)
    assert result["top_paths"] == [
        {"path": "/a", "count": 3},
        {"path": "/b", "count": 3},
        {"path": "/zeta", "count": 3},
        {"path": "/c", "count": 2},
        {"path": "/d", "count": 2},
    ]


def test_hidden_fewer_than_five_paths(tmp_path):
    logs = tmp_path / "logs"
    write(logs, "access.log", [line("/x"), line("/y"), line("/x?q=1")])
    result = stats(logs, tmp_path)
    assert result["top_paths"] == [{"path": "/x", "count": 2}, {"path": "/y", "count": 1}]


def test_hidden_status_counts_are_strings(tmp_path):
    logs = tmp_path / "logs"
    write(logs, "access.log", [line(status=200), line(status=404), line(status=200),
                               line(status=503)])
    assert stats(logs, tmp_path)["status_counts"] == {"200": 2, "404": 1, "503": 1}


@pytest.mark.parametrize("latencies,p50,p95", [
    ([7], 7, 7),
    ([50, 10, 40, 30, 20, 70, 60], 40, 70),
    (list(range(20, 0, -1)), 10, 19),
    (list(range(1, 11)), 5, 10),
    ([5, 5, 5, 100], 5, 100),
    (list(range(1, 101)), 50, 95),
    (list(range(1, 102)), 51, 96),
])
def test_hidden_nearest_rank_percentiles(tmp_path, latencies, p50, p95):
    logs = tmp_path / "logs"
    write(logs, "access.log", [line(latency=v) for v in latencies])
    result = stats(logs, tmp_path)
    assert result["latency_ms"] == {"p50": p50, "p95": p95}
    assert result["total_requests"] == len(latencies)


def test_hidden_reads_plain_and_gzip_rotations_only(tmp_path):
    logs = tmp_path / "logs"
    write(logs, "access.log", [line("/now")])
    write(logs, "access.log.1", [line("/yesterday")] * 2)
    write(logs, "access.log.2.gz", [line("/older")] * 3, gz=True)
    write(logs, "access.log.7.gz", [line("/oldest")] * 4, gz=True)
    # Not access logs: must be ignored even though the lines are well-formed.
    write(logs, "error.log", [line("/error-log")] * 9)
    write(logs, "old-access.log", [line("/old-access")] * 9)
    write(logs, "notes.txt", [line("/notes")] * 9)
    result = stats(logs, tmp_path)
    assert result["total_requests"] == 10
    assert result["top_paths"] == [
        {"path": "/oldest", "count": 4},
        {"path": "/older", "count": 3},
        {"path": "/yesterday", "count": 2},
        {"path": "/now", "count": 1},
    ]


MALFORMED = [
    '203.0.113.9 - - [02/Nov/2024:03:51:35 +0000] "GET /login HTTP/1.1" 200 512 "-" "curl/8.4.0"',
    '203.0.113.9 - - [02/Nov/2024:03:51:35 +0000] "GET /login HTTP/1.1" 200 512 "-" "curl/8.4.0" -',
    '198.51.100.7 - - [02/Nov/2024:03:51:35 +0000] "-" 408 0 "-" "-" 0',
    '198.51.100.8 - - [02/Nov/2024:03:51:35 +0000] "\\x16\\x03\\x01" 400 157 "-" "-" 1',
    '203.0.113.4 - - [02/Nov/2024:03:51:35 +0000] "get /a HTTP/1.1" 200 90 "-" "curl/8.4.0" 12',
    '203.0.113.4 - - [02/Nov/2024:03:51:35 +0000] "GET /a" 200 90 "-" "curl/8.4.0" 12',
    '203.0.113.4 - - [02/Nov/2024:03:51:35 +0000] "GET /a FTP/1.0" 200 90 "-" "curl/8.4.0" 12',
    '203.0.113.4 - - [02/Nov/2024:03:51:35 +0000] "GET a HTTP/1.1" 200 90 "-" "curl/8.4.0" 12',
    '203.0.113.4 - - [02/Nov/2024:03:51:35 +0000] "GET /a HTTP/1.1" 20 90 "-" "curl/8.4.0" 12',
    '203.0.113.4 - - [02/Nov/2024:03:51:35 +0000] "GET /a HTTP/1.1" 2000 90 "-" "curl/8.4.0" 12',
    '203.0.113.4 - - [02/Nov/2024:03:51:35 +0000] "GET /a HTTP/1.1" 200 x "-" "curl/8.4.0" 12',
    '203.0.113.4 - - [02/Nov/2024:03:51:35 +0000] "GET /a HTTP/1.1" 200 90 "-" "curl/8.4.0" 12 extra',
    '203.0.113.4 - - [02/Nov/2024:03:51:35 +0000] "GET /a HTTP/1.1" 200 90 "-" "curl/8.4.0" 12.5',
    '203.0.113.4 - - [02/Nov/2024:03:51:35 +0000] "GET /a HTTP/1.1" 200 90 "-" "curl/8.4.0"  12',
    '203.0.113.4 - - 02/Nov/2024:03:51:35 +0000 "GET /a HTTP/1.1" 200 90 "-" "curl/8.4.0" 12',
    '203.0.113.4 - - [] "GET /a HTTP/1.1" 200 90 "-" "curl/8.4.0" 12',
    '203.0.113.4 - [02/Nov/2024:03:51:35 +0000] "GET /a HTTP/1.1" 200 90 "-" "curl/8.4.0" 12',
    '203.0.113.11 - - [02/Nov/2024:03:51:35 +0000] "GET /api/products?page=3 HTT',
    "-- logrotate: reopened log file --",
    "",
    "   ",
]


@pytest.mark.parametrize("bad", MALFORMED, ids=[f"malformed{i}" for i in range(len(MALFORMED))])
def test_hidden_malformed_lines_are_skipped(tmp_path, bad):
    logs = tmp_path / "logs"
    write(logs, "access.log", [line("/ok", latency=5), bad, line("/ok", latency=9)])
    result = stats(logs, tmp_path)
    assert result["total_requests"] == 2
    assert result["status_counts"] == {"200": 2}
    assert result["top_paths"] == [{"path": "/ok", "count": 2}]


def test_hidden_optional_fields(tmp_path):
    logs = tmp_path / "logs"
    write(logs, "access.log", [
        line("/a", size="-", status=304),
        '10.0.0.1 ident bob [x] "DELETE /a/b HTTP/2.0" 204 0 "" "" 3',
    ])
    result = stats(logs, tmp_path)
    assert result["total_requests"] == 2
    assert result["status_counts"] == {"304": 1, "204": 1}


def test_hidden_invalid_utf8_is_replaced_not_fatal(tmp_path):
    logs = tmp_path / "logs"
    bad_ua = line("/u", latency=4).encode().replace(b"curl/8.4.0", b"curl\xff\xfe/8 \xc3(")
    write(logs, "access.log", [bad_ua, line("/u", latency=6)])
    write(logs, "access.log.1.gz", [bad_ua], gz=True)
    result = stats(logs, tmp_path)
    assert result["total_requests"] == 3
    assert result["top_paths"] == [{"path": "/u", "count": 3}]


def test_hidden_crlf_line_endings(tmp_path):
    logs = tmp_path / "logs"
    write(logs, "access.log", [line("/w", latency=3), line("/w", latency=8)], newline="\r\n")
    result = stats(logs, tmp_path)
    assert result["total_requests"] == 2
    assert result["latency_ms"] == {"p50": 3, "p95": 8}


def test_hidden_empty_logs(tmp_path):
    logs = tmp_path / "logs"
    write(logs, "access.log", [])
    write(logs, "access.log.1.gz", ["garbage"], gz=True)
    assert stats(logs, tmp_path) == {
        "total_requests": 0,
        "status_counts": {},
        "top_paths": [],
        "latency_ms": {"p50": None, "p95": None},
    }


def test_hidden_missing_logdir(tmp_path):
    out = tmp_path / "out.json"
    proc = run(tmp_path / "nope", out)
    assert proc.returncode == 2
    assert proc.stderr.strip()
    assert not out.exists()


def test_hidden_larger_random_log(tmp_path):
    rng = random.Random(7)
    logs = tmp_path / "logs"
    paths = [f"/p{i}" for i in range(12)]
    expected_paths, expected_status, lats = Counter(), Counter(), []
    for name, gz in (("access.log", False), ("access.log.1", False), ("access.log.2.gz", True)):
        lines = []
        for _ in range(rng.randint(150, 250)):
            if rng.random() < 0.1:
                lines.append(line("/junk", latency=1)[:-3])  # cut the latency off
                continue
            p, s, lat = rng.choice(paths[: rng.randint(1, 12)]), rng.choice([200, 201, 404, 500]), rng.randint(1, 900)
            target = p + (f"?n={rng.randint(0, 5)}" if rng.random() < 0.3 else "")
            lines.append(line(target, status=s, latency=lat))
            expected_paths[p] += 1
            expected_status[str(s)] += 1
            lats.append(lat)
        write(logs, name, lines, gz=gz)
    lats.sort()
    n = len(lats)
    top = sorted(expected_paths.items(), key=lambda kv: (-kv[1], kv[0]))[:5]
    assert stats(logs, tmp_path) == {
        "total_requests": n,
        "status_counts": dict(expected_status),
        "top_paths": [{"path": p, "count": c} for p, c in top],
        "latency_ms": {"p50": lats[(50 * n + 99) // 100 - 1], "p95": lats[(95 * n + 99) // 100 - 1]},
    }
