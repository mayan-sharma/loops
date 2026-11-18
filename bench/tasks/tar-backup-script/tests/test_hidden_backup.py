import gzip
import hashlib
import io
import os
import shutil
import stat
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

SCRIPT = Path.cwd() / "backup.py"
MANIFEST = "MANIFEST.sha256"
LINUX = sys.platform.startswith("linux")

SITE_MEMBERS = [
    ".htaccess",
    "about.html",
    "blog-index.html",
    "blog/2024-10-01-new-glazes.html",
    "blog/2024-11-02-kiln-repair.html",
    "blog/drafts/winter-market.md",
    "css/main.css",
    "img/logo.svg",
    "index.html",
    "js/app.js",
    "js/vendor/tiny-router.min.js",
    MANIFEST,
]


def run(*args):
    assert SCRIPT.is_file(), "backup.py was not written"
    return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)],
                          capture_output=True, text=True, encoding="utf-8", cwd=Path.cwd())


def build(root: Path, files: dict):
    for rel, content in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
    return root


def create(src, archive, *excludes):
    args = ["create", src, archive]
    for pattern in excludes:
        args += ["--exclude", pattern]
    proc = run(*args)
    assert proc.returncode == 0, proc.stderr
    return proc


def members(archive):
    with tarfile.open(archive, "r:gz") as tar:
        return tar.getmembers()


def contents(archive):
    with tarfile.open(archive, "r:gz") as tar:
        return {m.name: tar.extractfile(m).read() for m in tar.getmembers() if m.isfile()}


def manifest_for(files):
    return "".join(f"{hashlib.sha256(data).hexdigest()}  {name}\n" for name, data in files).encode()


def rewrite(archive, out, drop=(), replace=None, add=None):
    """A copy of `archive` with members dropped, replaced or added (other tool's metadata)."""
    replace, add = replace or {}, add or {}
    with tarfile.open(archive, "r:gz") as src, tarfile.open(out, "w:gz") as dst:
        for m in src.getmembers():
            if m.name in drop:
                continue
            data = replace.get(m.name, src.extractfile(m).read())
            m.size = len(data)
            dst.addfile(m, io.BytesIO(data))
        for name, data in add.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            dst.addfile(info, io.BytesIO(data))
    return out


SAMPLE = {
    "a-b.txt": "dash\n",
    "a/x.txt": "x\n",
    "a/y/z.txt": "deep\n",
    "B.txt": "upper\n",
    ".hidden": "dot\n",
    "café.txt": "unicode name\n",
    "empty.bin": b"",
    "data.bin": bytes(range(256)) * 8,
}
SAMPLE_ORDER = [".hidden", "B.txt", "a-b.txt", "a/x.txt", "a/y/z.txt", "café.txt", "data.bin", "empty.bin"]


@pytest.fixture
def sample(tmp_path):
    return build(tmp_path / "src", SAMPLE)


# --- tonight's backup of /app/site

@pytest.fixture
def site_archive():
    path = Path.cwd() / "backups" / "site.tar.gz"
    assert path.is_file(), "backups/site.tar.gz was not written"
    return path


def test_hidden_site_archive_members(site_archive):
    assert [m.name for m in members(site_archive)] == SITE_MEMBERS


def test_hidden_site_archive_contents(site_archive):
    files = contents(site_archive)
    site = Path.cwd() / "site"
    for name in SITE_MEMBERS[:-1]:
        assert files[name] == (site / name).read_bytes(), name


def test_hidden_site_archive_manifest(site_archive):
    site = Path.cwd() / "site"
    expected = manifest_for((n, (site / n).read_bytes()) for n in SITE_MEMBERS[:-1])
    assert contents(site_archive)[MANIFEST] == expected


def test_hidden_site_archive_verifies(site_archive):
    proc = run("verify", site_archive)
    assert (proc.returncode, proc.stdout) == (0, "OK\n")


def test_hidden_site_archive_is_reproducible(site_archive, tmp_path):
    again = tmp_path / "again.tar.gz"
    create(Path.cwd() / "site", again, "*.tmp", "cache")
    assert again.read_bytes() == site_archive.read_bytes()


# --- create

def test_hidden_create_output_line(sample, tmp_path):
    proc = create(sample, tmp_path / "out.tar.gz")
    assert proc.stdout == f"archived {len(SAMPLE)} files\n"


def test_hidden_member_order(sample, tmp_path):
    archive = tmp_path / "out.tar.gz"
    create(sample, archive)
    assert [m.name for m in members(archive)] == SAMPLE_ORDER + [MANIFEST]


def test_hidden_contents_round_trip(sample, tmp_path):
    archive = tmp_path / "out.tar.gz"
    create(sample, archive)
    files = contents(archive)
    for rel, content in SAMPLE.items():
        expected = content if isinstance(content, bytes) else content.encode("utf-8")
        assert files[rel] == expected


def test_hidden_no_directory_entries(sample, tmp_path):
    archive = tmp_path / "out.tar.gz"
    create(sample, archive)
    assert all(m.type == tarfile.REGTYPE for m in members(archive))


def test_hidden_normalised_metadata(sample, tmp_path):
    archive = tmp_path / "out.tar.gz"
    create(sample, archive)
    for m in members(archive):
        assert (m.mtime, m.uid, m.gid, m.uname, m.gname) == (0, 0, 0, "", ""), m.name


def test_hidden_modes_preserved(sample, tmp_path):
    if LINUX:
        os.chmod(sample / "a/x.txt", 0o755)
        os.chmod(sample / "B.txt", 0o600)
        os.chmod(sample / "data.bin", 0o640)
    archive = tmp_path / "out.tar.gz"
    create(sample, archive)
    by_name = {m.name: m for m in members(archive)}
    for rel in SAMPLE:
        assert by_name[rel].mode == stat.S_IMODE(os.stat(sample / rel).st_mode), rel
    assert by_name[MANIFEST].mode == 0o644
    if LINUX:
        assert by_name["a/x.txt"].mode == 0o755
        assert by_name["B.txt"].mode == 0o600
        assert by_name["data.bin"].mode == 0o640


def test_hidden_manifest(sample, tmp_path):
    archive = tmp_path / "out.tar.gz"
    create(sample, archive)
    files = contents(archive)
    assert members(archive)[-1].name == MANIFEST
    assert files[MANIFEST] == manifest_for((n, files[n]) for n in SAMPLE_ORDER)


def test_hidden_gzip_header_is_stable(sample, tmp_path):
    archive = tmp_path / "named-archive.tar.gz"
    create(sample, archive)
    header = archive.read_bytes()[:10]
    assert header[:3] == b"\x1f\x8b\x08"
    assert header[3] & 0x08 == 0, "gzip header stores a file name"
    assert header[4:8] == b"\x00\x00\x00\x00", "gzip header stores an mtime"


def test_hidden_byte_identical_across_copies_and_names(sample, tmp_path):
    copy = tmp_path / "copy"
    shutil.copytree(sample, copy)
    for i, path in enumerate(sorted(p for p in copy.rglob("*") if p.is_file())):
        os.utime(path, (1_600_000_000 + i * 977, 1_500_000_000 + i * 3_331))
    if LINUX and hasattr(os, "geteuid") and os.geteuid() == 0:
        os.chown(copy / "a/x.txt", 1234, 4321)
    first, second = tmp_path / "first.tar.gz", tmp_path / "other-name.tar.gz"
    create(sample, first)
    create(copy, second)
    create(copy, tmp_path / "third.tar.gz")
    assert first.read_bytes() == second.read_bytes()
    assert second.read_bytes() == (tmp_path / "third.tar.gz").read_bytes()


def test_hidden_different_content_gives_different_archive(sample, tmp_path):
    first, second = tmp_path / "1.tar.gz", tmp_path / "2.tar.gz"
    create(sample, first)
    (sample / "a/x.txt").write_bytes(b"changed\n")
    create(sample, second)
    assert first.read_bytes() != second.read_bytes()


@pytest.mark.parametrize("patterns,expected", [
    (["*.txt"], [".hidden", "data.bin", "empty.bin"]),
    (["a"], [".hidden", "B.txt", "a-b.txt", "café.txt", "data.bin", "empty.bin"]),
    (["a/y"], [".hidden", "B.txt", "a-b.txt", "a/x.txt", "café.txt", "data.bin", "empty.bin"]),
    (["a/*"], [".hidden", "B.txt", "a-b.txt", "café.txt", "data.bin", "empty.bin"]),
    (["z.txt", ".*"], ["B.txt", "a-b.txt", "a/x.txt", "café.txt", "data.bin", "empty.bin"]),
    (["*.bin", "b.txt"], [".hidden", "B.txt", "a-b.txt", "a/x.txt", "a/y/z.txt", "café.txt"]),
    (["y"], [".hidden", "B.txt", "a-b.txt", "a/x.txt", "café.txt", "data.bin", "empty.bin"]),
])
def test_hidden_excludes(sample, tmp_path, patterns, expected):
    archive = tmp_path / "out.tar.gz"
    proc = create(sample, archive, *patterns)
    assert [m.name for m in members(archive)] == expected + [MANIFEST]
    assert proc.stdout == f"archived {len(expected)} files\n"
    files = contents(archive)
    assert files[MANIFEST] == manifest_for((n, files[n]) for n in expected)


def symlink_or_skip(target, link, is_dir=False):
    try:
        os.symlink(target, link, target_is_directory=is_dir)
    except (OSError, NotImplementedError) as exc:
        if LINUX:
            raise
        pytest.skip(f"cannot create symlinks here: {exc}")


def test_hidden_symlinks_are_skipped(sample, tmp_path):
    outside = build(tmp_path / "outside", {"secret.txt": "outside\n"})
    symlink_or_skip(sample / "a/x.txt", sample / "link-to-file")
    symlink_or_skip(outside, sample / "link-to-dir", is_dir=True)
    symlink_or_skip(sample / "missing", sample / "broken-link")
    archive = tmp_path / "out.tar.gz"
    create(sample, archive)
    assert [m.name for m in members(archive)] == SAMPLE_ORDER + [MANIFEST]


def test_hidden_empty_source(tmp_path):
    src = tmp_path / "empty"
    (src / "only" / "dirs").mkdir(parents=True)
    archive = tmp_path / "out.tar.gz"
    proc = create(src, archive)
    assert proc.stdout == "archived 0 files\n"
    ms = members(archive)
    assert [m.name for m in ms] == [MANIFEST]
    assert ms[0].size == 0
    assert run("verify", archive).stdout == "OK\n"


def test_hidden_create_missing_source(tmp_path):
    archive = tmp_path / "out.tar.gz"
    proc = run("create", tmp_path / "nope", archive)
    assert proc.returncode == 2
    assert proc.stderr.strip()


def test_hidden_create_source_is_a_file(tmp_path):
    (tmp_path / "file.txt").write_text("x", encoding="utf-8")
    proc = run("create", tmp_path / "file.txt", tmp_path / "out.tar.gz")
    assert proc.returncode == 2


# --- verify

@pytest.fixture
def good_archive(sample, tmp_path):
    archive = tmp_path / "good.tar.gz"
    create(sample, archive)
    return archive


def test_hidden_verify_ok(good_archive):
    proc = run("verify", good_archive)
    assert (proc.returncode, proc.stdout) == (0, "OK\n")


def test_hidden_verify_mismatch(good_archive, tmp_path):
    bad = rewrite(good_archive, tmp_path / "bad.tar.gz", replace={"a/x.txt": b"tampered\n"})
    proc = run("verify", bad)
    assert (proc.returncode, proc.stdout) == (1, "MISMATCH a/x.txt\n")


def test_hidden_verify_missing(good_archive, tmp_path):
    bad = rewrite(good_archive, tmp_path / "bad.tar.gz", drop={"data.bin"})
    proc = run("verify", bad)
    assert (proc.returncode, proc.stdout) == (1, "MISSING data.bin\n")


def test_hidden_verify_extra(good_archive, tmp_path):
    bad = rewrite(good_archive, tmp_path / "bad.tar.gz", add={"zz/new.txt": b"new\n"})
    proc = run("verify", bad)
    assert (proc.returncode, proc.stdout) == (1, "EXTRA zz/new.txt\n")


def test_hidden_verify_reports_all_problems_sorted(good_archive, tmp_path):
    bad = rewrite(good_archive, tmp_path / "bad.tar.gz", drop={"B.txt"},
                  replace={"a/y/z.txt": b"z\n", ".hidden": b""},
                  add={"a/new.txt": b"n\n", "0-first.txt": b"0\n"})
    proc = run("verify", bad)
    assert proc.returncode == 1
    assert proc.stdout == ("MISMATCH .hidden\n"
                           "EXTRA 0-first.txt\n"
                           "MISSING B.txt\n"
                           "EXTRA a/new.txt\n"
                           "MISMATCH a/y/z.txt\n")


def test_hidden_verify_no_manifest(good_archive, tmp_path):
    bad = rewrite(good_archive, tmp_path / "bad.tar.gz", drop={MANIFEST})
    proc = run("verify", bad)
    assert (proc.returncode, proc.stdout) == (1, "NO MANIFEST\n")


def test_hidden_verify_archive_from_another_tool(tmp_path):
    files = [("docs/readme.md", b"# hi\n"), ("bin/run.sh", b"#!/bin/sh\necho hi\n")]
    archive = tmp_path / "other.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        for name, data in files + [(MANIFEST, manifest_for(files))]:
            info = tarfile.TarInfo(name)
            info.size, info.mtime, info.uid, info.uname = len(data), 1_700_000_000, 1000, "ops"
            tar.addfile(info, io.BytesIO(data))
    proc = run("verify", archive)
    assert (proc.returncode, proc.stdout) == (0, "OK\n")


def test_hidden_verify_missing_archive(tmp_path):
    proc = run("verify", tmp_path / "nope.tar.gz")
    assert proc.returncode == 2
    assert proc.stdout == ""
    assert proc.stderr.strip()


def test_hidden_verify_garbage_archive(tmp_path):
    junk = tmp_path / "junk.tar.gz"
    junk.write_bytes(b"this is not a tarball\n" * 20)
    proc = run("verify", junk)
    assert proc.returncode == 2
    assert proc.stdout == ""
