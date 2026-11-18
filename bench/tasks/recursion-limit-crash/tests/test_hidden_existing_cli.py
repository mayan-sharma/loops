"""Copied from tests/test_cli.py in the repository."""

from pathlib import Path

from outliner.cli import main

EXAMPLE = Path.cwd() / "examples" / "handbook.outline"


def test_hidden_toc_command(capsys):
    assert main([str(EXAMPLE), "--format", "toc", "--max-depth", "1"]) == 0
    assert capsys.readouterr().out == "1 Introduction\n2 How we work\n3 Appendix\n"


def test_hidden_stats_command(capsys):
    assert main([str(EXAMPLE), "-f", "stats"]) == 0
    assert capsys.readouterr().out == "sections: 20\nmax depth: 4\nleaves: 12\nwords: 51\n"


def test_hidden_parse_error(tmp_path, capsys):
    bad = tmp_path / "bad.outline"
    bad.write_text("A\n     B\n", encoding="utf-8")
    assert main([str(bad)]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == "error: line 2: indentation must be a multiple of 2 spaces\n"


def test_hidden_missing_file(tmp_path, capsys):
    assert main([str(tmp_path / "nope.outline")]) == 1
    assert capsys.readouterr().err.startswith("error: cannot read ")
