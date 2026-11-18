import subprocess
import sys
from pathlib import Path

import pytest

from notifier import DotenvError, Settings, load_dotenv, parse_dotenv

BS = "\\"  # one backslash

PRODUCTION = {
    "APP_ENV": "production",
    "APP_NAME": "notifier",
    "SMTP_HOST": "smtp.mail.internal",
    "SMTP_PORT": "2525",
    "SMTP_FROM": "Ops Alerts <alerts@ops.example.com>",
    "SMTP_PASSWORD": "s3cr3t#42" + BS + "n!",
    "SLACK_WEBHOOK": "https://hooks.example.com/services/T0001/B0002#ops-alerts",
    "SLACK_CHANNEL": "#ops-alerts",
    "DIGEST_SUBJECT": 'Daily digest: "prod" #${DIGEST_DAY}',
    "DIGEST_FOOTER": "Sent by notifier\nReply STOP to unsubscribe",
    "DIGEST_TEMPLATE": "templates" + BS + "digest.html",
    "RETRY_BACKOFF": "2.5",
    "RETRY_LIMIT": "5",
    "MAINTENANCE_NOTE": "",
    "LOG_LEVEL": "info",
}


# --- the production file

def test_hidden_production_env_parses_exactly():
    assert load_dotenv(Path.cwd() / ".env.production") == PRODUCTION


def test_hidden_production_settings():
    settings = Settings.from_env(load_dotenv(Path.cwd() / ".env.production"))
    assert settings.app_env == "production"
    assert settings.smtp_port == 2525
    assert settings.retry_backoff == 2.5
    assert settings.slack_webhook.endswith("#ops-alerts")
    assert settings.digest_subject == 'Daily digest: "prod" #${DIGEST_DAY}'


def test_hidden_service_check_starts():
    proc = subprocess.run([sys.executable, "-m", "notifier", "--env", ".env.production", "--check"],
                          cwd=Path.cwd(), capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == "config ok: 15 keys, env=production, smtp=smtp.mail.internal:2525\n"


# --- blank and comment lines

@pytest.mark.parametrize("text", [
    "   \nA=1\n",
    "\t\nA=1\n",
    "  # indented comment\nA=1\n",
    "\t# tab-indented comment\nA=1\n",
    "A=1\n   \n\t \n",
    "#A=2\nA=1\n",
])
def test_hidden_blank_and_comment_lines(text):
    assert parse_dotenv(text) == {"A": "1"}


def test_hidden_indented_assignment():
    assert parse_dotenv("   A=1\n\tB=2\n") == {"A": "1", "B": "2"}


# --- export

@pytest.mark.parametrize("text,expected", [
    ("export A=1\n", {"A": "1"}),
    ("export\tA=1\n", {"A": "1"}),
    ("export    A = 1\n", {"A": "1"}),
    ("  export A=1\n", {"A": "1"}),
    ('export A="x y"\n', {"A": "x y"}),
    ("EXPORT_DIR=/srv/out\n", {"EXPORT_DIR": "/srv/out"}),
    ("exporter=yes\n", {"exporter": "yes"}),
])
def test_hidden_export_prefix(text, expected):
    assert parse_dotenv(text) == expected


# --- unquoted values and comments
# The .env lines are raw strings: what you see is exactly what is in the file.

@pytest.mark.parametrize("line,value", [
    (r"A=https://example.com/#top", "https://example.com/#top"),
    (r"A=https://example.com/#top # docs", "https://example.com/#top"),
    (r"A=#ff0000", "#ff0000"),
    ("A=value\t# tab before comment", "value"),
    (r"A=  padded value   ", "padded value"),
    (r"A=one two  three", "one two  three"),
    (r"A=it's", "it's"),
    (r'A=say "hi"', 'say "hi"'),
    (r"A=C:\temp\new", "C:" + BS + "temp" + BS + "new"),
    (r"A=$HOME/bin", "$HOME/bin"),
    (r"A=a=b=c", "a=b=c"),
    (r"A=", ""),
    (r"A=   ", ""),
])
def test_hidden_unquoted_values(line, value):
    assert parse_dotenv(line + "\n") == {"A": value}


# --- single quotes: literal

@pytest.mark.parametrize("line,value", [
    (r"A='hello world'", "hello world"),
    (r"A='with # hash'", "with # hash"),
    (r"A='with # hash' # and a comment", "with # hash"),
    (r"A='no\nescape'", "no" + BS + "nescape"),
    (r"A='back\\slash'", "back" + BS + BS + "slash"),
    (r"A='say \"hi\"'", "say " + BS + '"hi' + BS + '"'),
    (r"A='${NOT_EXPANDED}'", "${NOT_EXPANDED}"),
    (r"A=''", ""),
    (r"A='  keep spaces  '", "  keep spaces  "),
    (r"A = 'spaced'  ", "spaced"),
])
def test_hidden_single_quoted_values(line, value):
    assert parse_dotenv(line + "\n") == {"A": value}


# --- double quotes: escapes

@pytest.mark.parametrize("line,value", [
    (r'A="with # hash"', "with # hash"),
    (r'A="with # hash" # and a comment', "with # hash"),
    (r'A="x"# comment right after', "x"),
    (r'A="line1\nline2"', "line1\nline2"),
    (r'A="col1\tcol2"', "col1\tcol2"),
    (r'A="say \"hi\""', 'say "hi"'),
    (r'A="back\\slash"', "back" + BS + "slash"),
    (r'A="\\n"', BS + "n"),
    (r'A="keep \d and \x"', "keep " + BS + "d and " + BS + "x"),
    (r'''A="it's"''', "it's"),
    (r'A=""', ""),
    (r'A="  keep spaces  "', "  keep spaces  "),
    ('A="Zürich €"', "Zürich €"),
])
def test_hidden_double_quoted_values(line, value):
    assert parse_dotenv(line + "\n") == {"A": value}


def test_hidden_crlf_with_quotes_and_comments():
    text = "export A='x # y'\r\n  # note\r\nB=\"1" + BS + "n2\" # c\r\n"
    assert parse_dotenv(text) == {"A": "x # y", "B": "1\n2"}


def test_hidden_last_assignment_wins_across_forms():
    assert parse_dotenv("A=1\nexport A='2'\nA=\"3\"\n") == {"A": "3"}


# --- errors

@pytest.mark.parametrize("text,lineno", [
    ("A=1\nB='unterminated\n", 2),
    ('A="unterminated\n', 1),
    ('A="escaped quote at end' + BS + '"\n', 1),
    ("A=1\n\nB='x' trailing\n", 3),
    ('A="x" y\n', 1),
    ("  # ok\n   \nNOPE\n", 3),
    ("MY KEY=1\n", 1),
    ("export 9LIVES=1\n", 1),
])
def test_hidden_errors(text, lineno):
    with pytest.raises(DotenvError) as info:
        parse_dotenv(text)
    assert info.value.lineno == lineno
    assert str(info.value).startswith(f"line {lineno}: ")
