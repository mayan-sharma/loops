import json
from pathlib import Path

import pytest

EXPECTED = [
    ("E1042", 24, "2024-11-01T22:48:10.713Z"),
    ("E1107", 12, "2024-11-01T23:31:00.962Z"),
    ("E2210", 18, "2024-11-01T22:05:52.079Z"),
    ("E3001", 20, "2024-11-01T22:47:29.258Z"),
    ("E3015", 6, "2024-11-02T00:59:43.174Z"),
    ("E4040", 11, "2024-11-01T22:03:17.250Z"),
    ("E5003", 2, "2024-11-01T23:40:35.818Z"),
]


@pytest.fixture
def report():
    path = Path.cwd() / "report.json"
    if not path.is_file():
        return {"total_errors": None, "codes": []}
    return json.loads(path.read_text(encoding="utf-8"))


def by_code(report):
    return {entry["code"]: entry for entry in report["codes"]}


def test_hidden_report_exists():
    assert (Path.cwd() / "report.json").is_file(), "report.json was not written"


def test_hidden_shape(report):
    assert isinstance(report, dict)
    assert set(report) == {"total_errors", "codes"}
    assert isinstance(report["codes"], list)
    for entry in report["codes"]:
        assert set(entry) == {"code", "count", "first_seen"}
        assert isinstance(entry["count"], int) and not isinstance(entry["count"], bool)


def test_hidden_total_errors(report):
    assert report["total_errors"] == sum(count for _, count, _ in EXPECTED)


def test_hidden_exact_set_of_codes(report):
    assert sorted(by_code(report)) == [code for code, _, _ in EXPECTED]


def test_hidden_sorted_by_code(report):
    codes = [entry["code"] for entry in report["codes"]]
    assert codes == sorted(codes)


@pytest.mark.parametrize("code,count,_first", EXPECTED)
def test_hidden_counts(report, code, count, _first):
    assert by_code(report).get(code, {}).get("count") == count


@pytest.mark.parametrize("code,_count,first", EXPECTED)
def test_hidden_first_seen(report, code, _count, first):
    assert by_code(report).get(code, {}).get("first_seen") == first


def test_hidden_code_only_in_compressed_rotation(report):
    # E5003 appears only in app.log.2.gz.
    assert by_code(report).get("E5003", {}).get("count") == 2


def test_hidden_out_of_order_line_is_earliest(report):
    # The earliest E4040 was flushed late into app.log.1.
    assert by_code(report).get("E4040", {}).get("first_seen") == "2024-11-01T22:03:17.250Z"


def test_hidden_report_matches_exactly(report):
    assert report == {
        "total_errors": 93,
        "codes": [{"code": c, "count": n, "first_seen": f} for c, n, f in EXPECTED],
    }
