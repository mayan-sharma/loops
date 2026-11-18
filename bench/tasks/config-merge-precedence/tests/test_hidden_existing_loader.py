import json

import pytest

from appconfig import DEFAULTS, ConfigError, get, load_config


def write(tmp_path, data):
    path = tmp_path / "config.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_hidden_defaults_only():
    config = load_config(env={})
    assert config == DEFAULTS
    assert config is not DEFAULTS


def test_hidden_file_overrides_top_level(tmp_path):
    config = load_config(write(tmp_path, {"log_level": "debug", "workers": 8}), env={})
    assert config["log_level"] == "debug"
    assert config["workers"] == 8
    assert config["debug"] is False


def test_hidden_env_overrides_file(tmp_path):
    path = write(tmp_path, {"log_level": "debug"})
    config = load_config(path, env={"APP_LOG_LEVEL": "warning"})
    assert config["log_level"] == "warning"


def test_hidden_env_int_and_float():
    config = load_config(env={"APP_WORKERS": "16"})
    assert config["workers"] == 16


def test_hidden_unknown_env_key_stays_string():
    config = load_config(env={"APP_REGION": "eu-west-1"})
    assert config["region"] == "eu-west-1"


def test_hidden_other_variables_ignored():
    config = load_config(env={"HOME": "/root", "APPLE": "1", "APP_": "x"})
    assert config == DEFAULTS


def test_hidden_bad_int_raises():
    with pytest.raises(ConfigError, match="APP_WORKERS"):
        load_config(env={"APP_WORKERS": "lots"})


def test_hidden_bad_file(tmp_path):
    path = tmp_path / "config.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(ConfigError):
        load_config(path, env={})
    with pytest.raises(ConfigError):
        load_config(tmp_path / "missing.json", env={})
    with pytest.raises(ConfigError):
        load_config(write(tmp_path, [1, 2]), env={})


def test_hidden_get():
    config = load_config(env={})
    assert get(config, "database.pool.size") == 5
    assert get(config, "nope.nothing", None) is None
    with pytest.raises(KeyError):
        get(config, "server.missing")
