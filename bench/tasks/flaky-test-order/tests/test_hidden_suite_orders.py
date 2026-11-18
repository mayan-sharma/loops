"""The repository's test suite, run in separate pytest processes in fixed orders."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SUITE = Path(__file__).resolve().parent / "suite"
FILES = ["digest", "dispatcher", "events", "pipeline", "templates"]

REVERSE_ITEMS = """
def pytest_collection_modifyitems(items):
    items.reverse()
"""

SORT_ITEMS_BY_NAME = """
def pytest_collection_modifyitems(items):
    items.sort(key=lambda item: (item.name, item.nodeid))
"""


def run_suite(tmp_path, order, conftest=None):
    work = tmp_path / "suite"
    work.mkdir()
    for name in FILES:
        shutil.copy(SUITE / f"case_{name}.py", work / f"case_{name}.py")
    (work / "pytest.ini").write_text("[pytest]\npython_files = case_*.py\n", encoding="utf-8")
    if conftest:
        (work / "conftest.py").write_text(conftest, encoding="utf-8")
    env = dict(os.environ, PYTHONPATH=str(Path.cwd()), PYTHONDONTWRITEBYTECODE="1")
    cmd = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-p", "no:randomly",
           "-c", str(work / "pytest.ini"), "--rootdir", str(work),
           *[f"case_{name}.py" for name in order]]
    proc = subprocess.run(cmd, cwd=work, env=env, capture_output=True, text=True, timeout=120)
    return proc.returncode, proc.stdout + proc.stderr


@pytest.mark.parametrize("name", FILES)
def test_hidden_each_file_alone(tmp_path, name):
    code, output = run_suite(tmp_path, [name])
    assert code == 0, output


@pytest.mark.parametrize(
    "order",
    [
        ["digest", "dispatcher", "events", "pipeline", "templates"],
        ["templates", "pipeline", "events", "dispatcher", "digest"],
        ["templates", "dispatcher", "digest", "events", "pipeline"],
        ["pipeline", "digest", "templates", "dispatcher", "events"],
        ["events", "templates", "dispatcher", "pipeline", "digest"],
    ],
    ids=["default", "reversed", "order3", "order4", "order5"],
)
def test_hidden_file_orders(tmp_path, order):
    code, output = run_suite(tmp_path, order)
    assert code == 0, output


def test_hidden_every_test_reversed(tmp_path):
    code, output = run_suite(tmp_path, FILES, conftest=REVERSE_ITEMS)
    assert code == 0, output


def test_hidden_tests_interleaved_by_name(tmp_path):
    code, output = run_suite(tmp_path, FILES, conftest=SORT_ITEMS_BY_NAME)
    assert code == 0, output
