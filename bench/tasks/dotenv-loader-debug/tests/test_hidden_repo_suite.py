"""The repository's own tests (tests/test_dotenv.py), which must keep passing."""

import pytest

from notifier import DotenvError, Settings, SettingsError, load_dotenv, parse_dotenv


def test_hidden_simple_assignments():
    assert parse_dotenv("A=1\nB=two\n") == {"A": "1", "B": "two"}


def test_hidden_whitespace_around_equals():
    assert parse_dotenv("NAME = notifier\n") == {"NAME": "notifier"}


def test_hidden_trailing_comment_on_unquoted_value():
    assert parse_dotenv("LEVEL=info # default\n") == {"LEVEL": "info"}


def test_hidden_double_quoted_value():
    assert parse_dotenv('GREETING="hello world"\n') == {"GREETING": "hello world"}


def test_hidden_empty_value():
    assert parse_dotenv("EMPTY=\n") == {"EMPTY": ""}


def test_hidden_last_assignment_wins():
    assert parse_dotenv("A=1\nA=2\n") == {"A": "2"}


def test_hidden_crlf_line_endings():
    assert parse_dotenv("A=1\r\nB=2\r\n") == {"A": "1", "B": "2"}


def test_hidden_comment_lines_are_skipped():
    assert parse_dotenv("# a comment\nA=1\n\n# another\n") == {"A": "1"}


def test_hidden_missing_equals_is_an_error():
    with pytest.raises(DotenvError) as info:
        parse_dotenv("A=1\nJUST_A_WORD\n")
    assert info.value.lineno == 2
    assert str(info.value).startswith("line 2: ")


def test_hidden_invalid_key_is_an_error():
    with pytest.raises(DotenvError) as info:
        parse_dotenv("1ABC=x\n")
    assert info.value.lineno == 1


def test_hidden_load_dotenv_reads_utf8(tmp_path):
    path = tmp_path / ".env"
    path.write_bytes("CITY=Zürich\n".encode("utf-8"))
    assert load_dotenv(path) == {"CITY": "Zürich"}


def test_hidden_settings_from_env():
    settings = Settings.from_env({
        "APP_ENV": "staging", "SMTP_HOST": "mail", "SMTP_PORT": "25",
        "SMTP_FROM": "a@b.c", "SLACK_WEBHOOK": "https://hooks/x", "RETRY_BACKOFF": "0.5",
    })
    assert settings.smtp_port == 25
    assert settings.retry_backoff == 0.5
    assert settings.digest_subject == "Daily digest"


def test_hidden_settings_require_keys():
    with pytest.raises(SettingsError, match="SMTP_HOST"):
        Settings.from_env({"APP_ENV": "x", "SMTP_PORT": "25", "SMTP_FROM": "a",
                           "SLACK_WEBHOOK": "https://h"})
