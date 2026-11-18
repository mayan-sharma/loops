from intervaltools.batch import run
from intervaltools.io import read_intervals, write_intervals


def test_batch_end_to_end(tmp_path):
    write_intervals(tmp_path / "res.csv", [(100, 200), (150, 300), (500, 600)])
    write_intervals(tmp_path / "maint.csv", [(290, 310), (601, 700), (0, 100)])
    stats = run(tmp_path / "res.csv", tmp_path / "maint.csv", tmp_path / "out")
    assert stats["busy_windows"] == 2
    assert stats["conflicts"] == 2
    assert read_intervals(tmp_path / "out" / "busy.csv") == [(100, 300), (500, 600)]
    lines = (tmp_path / "out" / "conflicts.csv").read_text(encoding="utf-8").split()
    assert lines == ["reservation,maintenance", "0,2", "1,0"]
