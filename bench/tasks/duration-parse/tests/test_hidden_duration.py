import pytest


def parse(text):
    from knobs import parse_duration

    return parse_duration(text)


def fmt(seconds):
    from knobs import format_duration

    return format_duration(seconds)


@pytest.mark.parametrize(
    "text, seconds",
    [
        ("45s", 45),
        ("1h30m", 5400),
        ("1h 30m", 5400),
        ("1d 2h 3m 4s", 93784),
        ("1d2h3m4s", 93784),
        (" 2d 4h ", 187200),
        ("1d30s", 86430),
        ("90m", 5400),
        ("36h", 129600),
        ("0s", 0),
        ("0h0m", 0),
        ("05m", 300),
        ("2h\t15m", 8100),
        ("1h   1s", 3601),
        ("400d", 34560000),
    ],
)
def test_hidden_parse_valid(text, seconds):
    assert parse(text) == seconds


def test_hidden_module_and_export():
    import knobs
    from knobs import duration

    assert knobs.parse_duration is duration.parse_duration
    assert knobs.format_duration is duration.format_duration


def error_message(text):
    with pytest.raises(ValueError) as info:
        parse(text)
    return str(info.value)


@pytest.mark.parametrize("text", ["", "   ", "\t\n"])
def test_hidden_empty(text):
    assert error_message(text) == "empty duration"


@pytest.mark.parametrize("text", ["-5m", " -1h30m", "-0s", "-x"])
def test_hidden_negative(text):
    assert error_message(text) == "negative durations are not supported"


@pytest.mark.parametrize(
    "text",
    ["1.5h", "5", "h", "1H", "1h30", "1 h", "+5m", "5x", "1w", "1h,30m", "1h-30m", "m5", "abc", "1hh"],
)
def test_hidden_invalid(text):
    assert error_message(text) == f"invalid duration: {text!r}"


def test_hidden_invalid_message_uses_original_text():
    assert error_message(" 5x ") == "invalid duration: ' 5x '"


@pytest.mark.parametrize(
    "text, message",
    [
        ("1h2h", "duplicate unit 'h' in '1h2h'"),
        ("5s 5s", "duplicate unit 's' in '5s 5s'"),
        ("1d1h1d", "duplicate unit 'd' in '1d1h1d'"),
        ("1h30m1h", "duplicate unit 'h' in '1h30m1h'"),
        ("30m1h", "units out of order in '30m1h'"),
        ("1s1d", "units out of order in '1s1d'"),
        ("1h1d1h", "units out of order in '1h1d1h'"),
        ("1m1h1m", "units out of order in '1m1h1m'"),
        (" 2m 1h ", "units out of order in ' 2m 1h '"),
    ],
)
def test_hidden_unit_rules(text, message):
    assert error_message(text) == message


def test_hidden_parse_type_error():
    for bad in (90, None, b"1h"):
        with pytest.raises(TypeError):
            parse(bad)


@pytest.mark.parametrize(
    "seconds, text",
    [
        (0, "0s"),
        (45, "45s"),
        (60, "1m"),
        (5400, "1h30m"),
        (3600, "1h"),
        (3601, "1h1s"),
        (86405, "1d5s"),
        (93784, "1d2h3m4s"),
        (864000, "10d"),
        (86399, "23h59m59s"),
        (90000, "1d1h"),
    ],
)
def test_hidden_format(seconds, text):
    assert fmt(seconds) == text


def test_hidden_format_errors():
    with pytest.raises(ValueError) as info:
        fmt(-1)
    assert str(info.value) == "negative durations are not supported"
    for bad in (1.5, "60", True, None):
        with pytest.raises(TypeError):
            fmt(bad)


def test_hidden_round_trip():
    for n in list(range(0, 4000, 7)) + [86399, 86400, 86401, 10**7 + 3, 123456789]:
        assert parse(fmt(n)) == n


def test_hidden_settings_accept_duration_strings():
    from knobs import Settings

    s = Settings.from_dict({"request_timeout": "1m30s", "retry_delay": "2s"})
    assert s.request_timeout == 90
    assert s.retry_delay == 2
    assert isinstance(s.request_timeout, int)
    assert Settings.from_dict({"request_timeout": " 1h "}).request_timeout == 3600


def test_hidden_settings_keep_int_seconds():
    from knobs import Settings

    assert Settings.from_dict({"request_timeout": 45, "retry_delay": 0}) == Settings(45, 0)


@pytest.mark.parametrize(
    "key, value, message",
    [
        ("request_timeout", "5x", "request_timeout: invalid duration: '5x'"),
        ("retry_delay", "", "retry_delay: empty duration"),
        ("retry_delay", "-1s", "retry_delay: negative durations are not supported"),
        ("request_timeout", "1m1m", "request_timeout: duplicate unit 'm' in '1m1m'"),
        ("request_timeout", "1s1m", "request_timeout: units out of order in '1s1m'"),
    ],
)
def test_hidden_settings_duration_errors(key, value, message):
    from knobs import ConfigError, Settings

    with pytest.raises(ConfigError) as info:
        Settings.from_dict({key: value})
    assert str(info.value) == message
