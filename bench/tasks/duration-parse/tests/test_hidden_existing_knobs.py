import pytest

from knobs import ConfigError, Settings, format_size, parse_bool, parse_size


@pytest.mark.parametrize("text", ["true", "Yes", " ON ", "1"])
def test_hidden_parse_bool_true(text):
    assert parse_bool(text) is True


@pytest.mark.parametrize("text", ["false", "NO", "off", "0"])
def test_hidden_parse_bool_false(text):
    assert parse_bool(text) is False


def test_hidden_parse_bool_invalid():
    with pytest.raises(ValueError, match="invalid boolean: 'maybe'"):
        parse_bool("maybe")


def test_hidden_parse_size():
    assert parse_size("512") == 512
    assert parse_size("512B") == 512
    assert parse_size("64K") == 65536
    assert parse_size(" 10M ") == 10 * 1024**2
    assert parse_size("2G") == 2 * 1024**3


@pytest.mark.parametrize(
    "text, message",
    [("", "empty size"), ("-5K", "negative sizes are not supported"), ("10Q", "invalid size: '10Q'")],
)
def test_hidden_parse_size_errors(text, message):
    with pytest.raises(ValueError) as info:
        parse_size(text)
    assert str(info.value) == message


def test_hidden_format_size():
    assert format_size(512) == "512B"
    assert format_size(1536) == "1.5K"
    assert format_size(10 * 1024**2) == "10M"


def test_hidden_settings_defaults():
    s = Settings.from_dict({})
    assert (s.request_timeout, s.retry_delay, s.max_upload, s.debug) == (30, 5, 10 * 1024**2, False)


def test_hidden_settings_from_dict():
    s = Settings.from_dict({"request_timeout": 10, "retry_delay": 0, "max_upload": "25M", "debug": "on"})
    assert s == Settings(request_timeout=10, retry_delay=0, max_upload=25 * 1024**2, debug=True)


def test_hidden_settings_errors():
    with pytest.raises(ConfigError, match="^colour: unknown setting$"):
        Settings.from_dict({"colour": "blue"})
    with pytest.raises(ConfigError, match=r"^max_upload: invalid size: '10Q'$"):
        Settings.from_dict({"max_upload": "10Q"})
    with pytest.raises(ConfigError, match="^request_timeout: must not be negative$"):
        Settings.from_dict({"request_timeout": -1})
    with pytest.raises(ConfigError):
        Settings.from_dict({"retry_delay": True})
