import copy
import json

import pytest

from appconfig import DEFAULTS, ConfigError, load_config

PRISTINE = copy.deepcopy(DEFAULTS)


def write(tmp_path, data, name="config.json"):
    path = tmp_path / name
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_hidden_file_nested_key_keeps_sibling_defaults(tmp_path):
    cfg = load_config(write(tmp_path, {"database": {"url": "postgresql://db/prod"}}), env={})
    assert cfg["database"] == {
        "url": "postgresql://db/prod",
        "echo": False,
        "pool": {"size": 5, "timeout": 10.0, "recycle": True},
    }
    assert cfg["server"] == PRISTINE["server"]


def test_hidden_file_deeply_nested_key(tmp_path):
    cfg = load_config(write(tmp_path, {"database": {"pool": {"size": 20}}}), env={})
    assert cfg["database"]["pool"] == {"size": 20, "timeout": 10.0, "recycle": True}
    assert cfg["database"]["url"] == "sqlite:///app.db"


def test_hidden_env_nested_key_keeps_siblings():
    cfg = load_config(env={"APP_SERVER__PORT": "9000"})
    assert cfg["server"] == {"host": "127.0.0.1", "port": 9000, "timeout": 30.0, "tls": False}


def test_hidden_env_deep_key_keeps_file_and_default_siblings(tmp_path):
    path = write(tmp_path, {"database": {"url": "postgresql://db/prod", "pool": {"timeout": 2.5}}})
    cfg = load_config(path, env={"APP_DATABASE__POOL__SIZE": "50"})
    assert cfg["database"] == {
        "url": "postgresql://db/prod",
        "echo": False,
        "pool": {"size": 50, "timeout": 2.5, "recycle": True},
    }


def test_hidden_three_layer_precedence(tmp_path):
    path = write(
        tmp_path,
        {"server": {"host": "0.0.0.0", "port": 8000}, "features": {"max_upload_mb": 100}},
    )
    env = {"APP_SERVER__PORT": "9001", "APP_FEATURES__BETA_UI": "true"}
    cfg = load_config(path, env=env)
    assert cfg["server"] == {"host": "0.0.0.0", "port": 9001, "timeout": 30.0, "tls": False}
    assert cfg["features"] == {"beta_ui": True, "max_upload_mb": 100}


def test_hidden_file_adds_new_nested_keys(tmp_path):
    cfg = load_config(write(tmp_path, {"server": {"cors": {"origins": "*"}}}), env={})
    assert cfg["server"]["cors"] == {"origins": "*"}
    assert cfg["server"]["port"] == 8080


def test_hidden_defaults_not_mutated(tmp_path):
    path = write(tmp_path, {"database": {"pool": {"size": 99}}, "server": {"port": 1}})
    load_config(path, env={"APP_DATABASE__POOL__TIMEOUT": "1.5", "APP_SERVER__TLS": "yes"})
    assert DEFAULTS == PRISTINE
    cfg = load_config(env={})
    assert cfg == PRISTINE


def test_hidden_loads_are_independent(tmp_path):
    first = load_config(write(tmp_path, {"database": {"pool": {"size": 7}}}), env={})
    first["database"]["pool"]["size"] = 1234
    first["server"]["host"] = "mutated"
    second = load_config(env={})
    assert second["database"]["pool"]["size"] == 5
    assert second["server"]["host"] == "127.0.0.1"


@pytest.mark.parametrize("raw", ["false", "False", "FALSE", "0", "no", "No", "off", " false ", "OFF"])
def test_hidden_env_false_values(raw):
    cfg = load_config(env={"APP_DEBUG": raw})
    assert cfg["debug"] is False


@pytest.mark.parametrize("raw", ["true", "True", "TRUE", "1", "yes", "YES", "on", " On "])
def test_hidden_env_true_values(raw):
    cfg = load_config(env={"APP_DEBUG": raw})
    assert cfg["debug"] is True


def test_hidden_nested_bool_false(tmp_path):
    path = write(tmp_path, {"database": {"pool": {"recycle": True}, "echo": True}})
    cfg = load_config(path, env={"APP_DATABASE__POOL__RECYCLE": "0", "APP_DATABASE__ECHO": "off"})
    assert cfg["database"]["pool"]["recycle"] is False
    assert cfg["database"]["echo"] is False
    assert cfg["database"]["pool"]["size"] == 5


@pytest.mark.parametrize("raw", ["maybe", "", "2", "truthy", "n"])
def test_hidden_invalid_bool_raises(raw):
    with pytest.raises(ConfigError, match="APP_DEBUG"):
        load_config(env={"APP_DEBUG": raw})


def test_hidden_invalid_nested_bool_names_variable():
    with pytest.raises(ConfigError, match="APP_SERVER__TLS"):
        load_config(env={"APP_SERVER__TLS": "sometimes"})


def test_hidden_other_coercions_unchanged():
    cfg = load_config(
        env={
            "APP_WORKERS": "12",
            "APP_SERVER__TIMEOUT": "2.5",
            "APP_LOG_LEVEL": "warning",
            "APP_SENTRY_DSN": "https://key@sentry.example/1",
            "APP_FEATURES__COLOR": "blue",
        }
    )
    assert cfg["workers"] == 12 and isinstance(cfg["workers"], int)
    assert cfg["server"]["timeout"] == 2.5 and isinstance(cfg["server"]["timeout"], float)
    assert cfg["log_level"] == "warning"
    assert cfg["sentry_dsn"] == "https://key@sentry.example/1"
    assert cfg["features"] == {"beta_ui": False, "max_upload_mb": 25, "color": "blue"}
