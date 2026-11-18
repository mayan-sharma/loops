from pathlib import Path

import pytest

from cfgkit import ConfigError, load, loads


def test_hidden_loads():
    assert loads('{"a": [1, 2.5, true, null, "x"]}') == {"a": [1, 2.5, True, None, "x"]}


def test_hidden_duplicate_keys_rejected():
    with pytest.raises(ConfigError, match="duplicate key 'a'"):
        loads('{"a": 1, "a": 2}')
    with pytest.raises(ConfigError, match="duplicate key"):
        loads('{"x": {"b": 1, "b": 1}}')


@pytest.mark.parametrize("text", ['{"a": NaN}', '[Infinity]', '[-Infinity]'])
def test_hidden_constants_rejected(text):
    with pytest.raises(ConfigError, match="not allowed"):
        loads(text)


def test_hidden_invalid_json_mentions_source_and_line():
    with pytest.raises(ConfigError, match=r"^app\.json: invalid JSON at line 2"):
        loads('{\n  "a": }', source="app.json")


def test_hidden_load_file(tmp_path):
    path = tmp_path / "c.json"
    path.write_text('{"name": "crème"}', encoding="utf-8")
    assert load(path) == {"name": "crème"}
    assert load(str(path)) == {"name": "crème"}


def test_hidden_load_missing_file(tmp_path):
    with pytest.raises(ConfigError, match="cannot read"):
        load(tmp_path / "missing.json")


def test_hidden_load_example():
    cfg = load(Path.cwd() / "examples" / "worker.json")
    assert cfg["retry"] == {"attempts": 3}
