import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path.cwd() / "du_report.py"

SAMPLE_TOP5 = (
    "      115316  .\n"
    "       34600  logs\n"
    "       29000  build\n"
    "       24800  logs/archive\n"
    "       23446  src\n"
)

SAMPLE_EXCLUDED = (
    "       54516  .\n"
    "       23446  src\n"
    "       15360  src/vendor\n"
    "       14546  docs\n"
    "        9800  logs\n"
    "        7700  docs/api\n"
    "        5180  assets\n"
    "        4096  src/utils\n"
    "        1280  assets/icons\n"
    "           0  logs/archive\n"
)


def run(*args, cwd=None):
    assert SCRIPT.is_file(), "du_report.py was not written"
    proc = subprocess.run([sys.executable, str(SCRIPT), *map(str, args)],
                          capture_output=True, text=True, cwd=cwd or Path.cwd())
    return proc.returncode, proc.stdout, proc.stderr


def build(root: Path, files: dict[str, int], dirs=()):
    root.mkdir(parents=True, exist_ok=True)
    for rel, size in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x" * size)
    for rel in dirs:
        (root / rel).mkdir(parents=True, exist_ok=True)
    return root


def lines(*pairs):
    return "".join(f"{size:>12}  {path}\n" for size, path in pairs)


def symlink_or_skip(target: Path, link: Path, is_dir=False):
    try:
        os.symlink(target, link, target_is_directory=is_dir)
    except (OSError, NotImplementedError) as exc:  # e.g. Windows without the privilege
        if sys.platform.startswith("linux"):
            raise
        pytest.skip(f"cannot create symlinks here: {exc}")


def test_hidden_script_exists():
    assert SCRIPT.is_file(), "du_report.py was not written"


def test_hidden_sample_top5():
    assert run("sample", "--top", "5")[:2] == (0, SAMPLE_TOP5)


def test_hidden_sample_with_exclude_file():
    code, out, _ = run("sample", "--exclude-file", "sample-exclude.txt")
    assert (code, out) == (0, SAMPLE_EXCLUDED)


def test_hidden_absolute_root_from_another_directory(tmp_path):
    code, out, _ = run(Path.cwd() / "sample", "--top", "5", cwd=tmp_path)
    assert (code, out) == (0, SAMPLE_TOP5)


def test_hidden_recursive_totals_and_root(tmp_path):
    root = build(tmp_path / "r", {"a.txt": 10, "x/b.txt": 200, "x/y/c.txt": 3000,
                                  "x/y/z/d.txt": 40000, "w/e.txt": 5})
    code, out, _ = run(root)
    assert code == 0
    assert out == lines((43215, "."), (43200, "x"), (43000, "x/y"), (40000, "x/y/z"), (5, "w"))


def test_hidden_ties_sorted_by_path(tmp_path):
    root = build(tmp_path / "r", {"b/f": 100, "a/f": 100, "a-c/f": 100, "c/d/f": 100})
    code, out, _ = run(root)
    assert code == 0
    assert out == lines((400, "."), (100, "a"), (100, "a-c"), (100, "b"), (100, "c"),
                        (100, "c/d"))


def test_hidden_default_top_is_ten(tmp_path):
    files = {f"d{i:02d}/f": 1000 - i for i in range(15)}
    root = build(tmp_path / "r", files)
    code, out, _ = run(root)
    assert code == 0
    got = out.splitlines()
    assert len(got) == 10
    assert got[0] == f"{sum(files.values()):>12}  ."
    assert got[1:] == [f"{1000 - i:>12}  d{i:02d}" for i in range(9)]


def test_hidden_top_larger_than_directory_count(tmp_path):
    root = build(tmp_path / "r", {"a/f": 7, "b/f": 3})
    assert run(root, "--top", "50")[:2] == (0, lines((10, "."), (7, "a"), (3, "b")))


def test_hidden_top_one(tmp_path):
    root = build(tmp_path / "r", {"a/f": 7, "b/f": 3})
    assert run(root, "--top", "1")[:2] == (0, lines((10, ".")))


def test_hidden_empty_directories_listed_with_zero(tmp_path):
    root = build(tmp_path / "r", {"a/f": 5}, dirs=["empty", "a/inner", "z/zz"])
    code, out, _ = run(root)
    assert code == 0
    assert out == lines((5, "."), (5, "a"), (0, "a/inner"), (0, "empty"), (0, "z"), (0, "z/zz"))


def test_hidden_empty_files_count_zero(tmp_path):
    root = build(tmp_path / "r", {"a/empty": 0, "b/one": 1})
    assert run(root)[1] == lines((1, "."), (1, "b"), (0, "a"))


def test_hidden_hidden_entries_are_counted(tmp_path):
    root = build(tmp_path / "r", {".git/objects/pack": 900, ".env": 20, "src/.keep": 1})
    code, out, _ = run(root)
    assert code == 0
    assert out == lines((921, "."), (900, ".git"), (900, ".git/objects"), (1, "src"))


def test_hidden_exclude_by_name_at_any_depth(tmp_path):
    root = build(tmp_path / "r", {"a/x.log": 100, "a/b/y.log": 1000, "a/b/keep.txt": 1,
                                  "node_modules/p/i.js": 5000, "a/node_modules/q.js": 7000})
    excl = tmp_path / "excl.txt"
    excl.write_text("*.log\nnode_modules\n", encoding="utf-8")
    code, out, _ = run(root, "--exclude-file", excl)
    assert code == 0
    assert out == lines((1, "."), (1, "a"), (1, "a/b"))


def test_hidden_exclude_by_relative_path_only_matches_that_path(tmp_path):
    root = build(tmp_path / "r", {"docs/api/a.md": 300, "src/api/b.py": 50, "docs/c.md": 7})
    excl = tmp_path / "excl.txt"
    excl.write_text("docs/api\n", encoding="utf-8")
    code, out, _ = run(root, "--exclude-file", excl)
    assert code == 0
    assert out == lines((57, "."), (50, "src"), (50, "src/api"), (7, "docs"))


def test_hidden_star_matches_slash_in_relative_path(tmp_path):
    root = build(tmp_path / "r", {"src/a.tmp": 10, "src/deep/er/b.tmp": 20, "src/c.py": 3,
                                  "other/d.tmp": 40})
    excl = tmp_path / "excl.txt"
    excl.write_text("src/*.tmp\n", encoding="utf-8")
    code, out, _ = run(root, "--exclude-file", excl)
    assert code == 0
    assert out == lines((43, "."), (40, "other"), (3, "src"), (0, "src/deep"), (0, "src/deep/er"))


def test_hidden_matching_is_case_sensitive(tmp_path):
    root = build(tmp_path / "r", {"a/BIG.LOG": 100, "a/small.log": 1})
    excl = tmp_path / "excl.txt"
    excl.write_text("*.log\n", encoding="utf-8")
    assert run(root, "--exclude-file", excl)[1] == lines((100, "."), (100, "a"))


def test_hidden_exclude_file_comments_blanks_and_whitespace(tmp_path):
    root = build(tmp_path / "r", {"cache/x": 500, "keep/y": 5, "#notes/z": 9})
    excl = tmp_path / "excl.txt"
    excl.write_text("# a comment\n\n   \n   cache   \n# keep\n", encoding="utf-8")
    code, out, _ = run(root, "--exclude-file", excl)
    assert code == 0
    assert out == lines((14, "."), (9, "#notes"), (5, "keep"))


def test_hidden_excluded_directory_contents_not_listed(tmp_path):
    root = build(tmp_path / "r", {"build/a/b/c": 10000, "src/m": 1})
    excl = tmp_path / "excl.txt"
    excl.write_text("build\n", encoding="utf-8")
    code, out, _ = run(root, "--top", "100", "--exclude-file", excl)
    assert code == 0
    assert out == lines((1, "."), (1, "src"))


def test_hidden_symlink_to_file_not_counted(tmp_path):
    outside = build(tmp_path / "outside", {"big.bin": 50000})
    root = build(tmp_path / "r", {"a/real": 10})
    symlink_or_skip(outside / "big.bin", root / "a" / "link.bin")
    code, out, _ = run(root)
    assert code == 0
    assert out == lines((10, "."), (10, "a"))


def test_hidden_symlink_to_directory_not_followed_or_listed(tmp_path):
    outside = build(tmp_path / "outside", {"sub/big.bin": 50000})
    root = build(tmp_path / "r", {"a/real": 10})
    symlink_or_skip(outside, root / "a" / "linked", is_dir=True)
    symlink_or_skip(root / "a", root / "loop", is_dir=True)
    code, out, _ = run(root)
    assert code == 0
    assert out == lines((10, "."), (10, "a"))


def test_hidden_broken_symlink_ignored(tmp_path):
    root = build(tmp_path / "r", {"a/real": 10})
    symlink_or_skip(tmp_path / "missing", root / "a" / "dangling")
    assert run(root)[:2] == (0, lines((10, "."), (10, "a")))


def test_hidden_missing_root_is_an_error(tmp_path):
    code, out, err = run(tmp_path / "nope")
    assert code == 2
    assert out == ""
    assert err.strip()


def test_hidden_root_that_is_a_file_is_an_error(tmp_path):
    f = tmp_path / "file.txt"
    f.write_text("hi", encoding="utf-8")
    code, out, _ = run(f)
    assert (code, out) == (2, "")


@pytest.mark.parametrize("bad", ["0", "-3", "ten"])
def test_hidden_bad_top_is_an_error(tmp_path, bad):
    root = build(tmp_path / "r", {"a/f": 1})
    code, out, _ = run(root, "--top", bad)
    assert (code, out) == (2, "")


def test_hidden_missing_exclude_file_is_an_error(tmp_path):
    root = build(tmp_path / "r", {"a/f": 1})
    code, out, _ = run(root, "--exclude-file", tmp_path / "missing.txt")
    assert (code, out) == (2, "")
