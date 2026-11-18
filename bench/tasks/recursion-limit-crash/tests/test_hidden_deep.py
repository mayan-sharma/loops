"""Deep documents: every traversal must work far beyond the default recursion limit.

Each case runs in a fresh interpreter (default recursion limit) so a RecursionError or a
crash fails only that case.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parent
DEEP = 20_000


def run_case(case, builder, n, **kwargs):
    code = (
        "import sys; sys.path.insert(0, sys.argv[1]); import deep_reference; "
        f"deep_reference.main({case!r}, {builder!r}, {n}, **{kwargs!r})"
    )
    env = dict(os.environ, PYTHONPATH=str(Path.cwd()), PYTHONDONTWRITEBYTECODE="1")
    proc = subprocess.run([sys.executable, "-c", code, str(TESTS)], cwd=Path.cwd(), env=env,
                          capture_output=True, text=True, timeout=240)
    assert proc.returncode == 0, proc.stderr[-3000:]
    result = json.loads(proc.stdout.strip().splitlines()[-1])
    assert result["ok"]
    assert result["limit_after"] == result["limit_before"], "the recursion limit was changed"


@pytest.mark.parametrize("builder", ["chain", "zigzag"])
def test_hidden_deep_render_html(builder):
    run_case("html", builder, DEEP)


def test_hidden_deep_render_html_numbered():
    run_case("html", "zigzag", 3000, numbered=True)


def test_hidden_deep_render_markdown():
    run_case("markdown", "zigzag", DEEP)


def test_hidden_deep_flatten():
    run_case("flat", "zigzag", DEEP)


def test_hidden_deep_stats():
    run_case("stats", "zigzag", DEEP)


def test_hidden_deep_anchors():
    run_case("anchors", "zigzag", DEEP)


def test_hidden_deep_section_numbers():
    run_case("numbers", "zigzag", 3000)


def test_hidden_deep_toc():
    run_case("toc", "zigzag", 3000)


def test_hidden_deep_toc_max_depth():
    run_case("toc", "zigzag", DEEP, max_depth=1200)


def test_hidden_deep_outline_round_trip():
    run_case("outline", "zigzag", 3000)


@pytest.mark.parametrize("builder", ["chain", "zigzag"])
def test_hidden_deep_walk_count_height_find(builder):
    run_case("model", builder, DEEP)


def test_hidden_deep_clone_and_equality():
    run_case("clone_eq", "zigzag", DEEP)


def test_hidden_deep_prune():
    run_case("prune", "zigzag", DEEP, max_depth=15_000)


def test_hidden_deep_strip_bodies():
    run_case("strip", "chain", DEEP)


# --- parsing and the CLI on a deep outline file ------------------------------------------

def test_hidden_deep_parse():
    run_case("parse_file", "deep_file", 3000)


def run_parse_error(tmp_path, text):
    path = tmp_path / "bad.outline"
    path.write_text(text, encoding="utf-8")
    code = (
        "import sys; from pathlib import Path; from outliner import parse, OutlineError\n"
        "try:\n"
        "    parse(Path(sys.argv[1]).read_text(encoding='utf-8'))\n"
        "except OutlineError as exc:\n"
        "    print(exc)\n"
    )
    env = dict(os.environ, PYTHONPATH=str(Path.cwd()), PYTHONDONTWRITEBYTECODE="1")
    proc = subprocess.run([sys.executable, "-c", code, str(path)], cwd=Path.cwd(), env=env,
                          capture_output=True, text=True, timeout=240)
    assert proc.returncode == 0, proc.stderr[-3000:]
    return proc.stdout.strip()


def deep_lines(depth):
    return [("  " * d) + f"Level {d}" for d in range(depth)]


def test_hidden_deep_parse_error_jump(tmp_path):
    lines = deep_lines(3000) + ["  " * 3002 + "Too deep"]
    assert run_parse_error(tmp_path, "\n".join(lines) + "\n") == \
        "line 3001: indentation jumps from level 2999 to level 3002"


def test_hidden_deep_parse_error_body(tmp_path):
    lines = deep_lines(3000) + ["  " * 2999 + "| misplaced body"]
    assert run_parse_error(tmp_path, "\n".join(lines) + "\n") == \
        "line 3001: body text must be indented one level below its section (level 3000)"


@pytest.mark.parametrize("fmt", ["html", "md", "toc", "flat", "outline", "stats"])
def test_hidden_deep_cli(tmp_path, fmt):
    run_case("cli", "deep_file", 2500, fmt=fmt, path=str(tmp_path / "deep.outline"))


def test_hidden_deep_cli_max_depth(tmp_path):
    run_case("cli", "deep_file", 2500, fmt="flat", path=str(tmp_path / "deep.outline"), max_depth=2000)


def test_hidden_recursion_limit_untouched():
    package = Path.cwd() / "outliner"
    offenders = [p.relative_to(Path.cwd()).as_posix() for p in package.rglob("*.py")
                 if "setrecursionlimit" in p.read_text(encoding="utf-8")
                 or "stack_size" in p.read_text(encoding="utf-8")]
    assert offenders == []
