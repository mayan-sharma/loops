import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

EXPECTED = json.loads((Path(__file__).parent / "expected_users_v2.json").read_text(encoding="utf-8"))

NEW_EXPORT = (
    "user_id,full_name,email,signup_date,plan,city\n"
    '7,  Ines Duarte ,Ines.Duarte@Example.com ,2023-12-31,PRO,"Lisbon, PT"\n'
    "3,Ines D.,ines.duarte@example.com,01/05/2024,free,\n"
    '12,"Kim, ""KJ"" Jae",kj@example.com,5 Feb 2020, Team ,Seoul\n'
    "\n"
    "11,Ola Berg,ola@example.com,02/03/2021,free,Oslo\n"
    ",,,,,\n"
    "4,Ola Berg-Lund,  OLA@EXAMPLE.COM,3 Feb 2021,pro,Bergen\n"
    "9,Zed,zed@example.com,12 Dec 2019,free,\n"
    "5,Amy Ng,amy@example.com,10/11/2022,team,Perth\n"
    "8,Amy Ng,AMY@example.com,2022-10-11,pro,Perth\n"
    "2,Amy N,amy@example.com,2021-01-01,free,Darwin\n"
    "\n"
)

NEW_EXPECTED = {
    "schema_version": 2,
    "users": [
        {"email": "amy@example.com", "name": "Amy Ng", "plan": "pro",
         "signup_date": "2022-10-11", "city": "Perth", "legacy_ids": [2, 5, 8]},
        {"email": "ines.duarte@example.com", "name": "Ines D.", "plan": "free",
         "signup_date": "2024-01-05", "city": None, "legacy_ids": [3, 7]},
        {"email": "kj@example.com", "name": 'Kim, "KJ" Jae', "plan": "team",
         "signup_date": "2020-02-05", "city": "Seoul", "legacy_ids": [12]},
        {"email": "ola@example.com", "name": "Ola Berg-Lund", "plan": "pro",
         "signup_date": "2021-02-03", "city": "Bergen", "legacy_ids": [4, 11]},
        {"email": "zed@example.com", "name": "Zed", "plan": "free",
         "signup_date": "2019-12-12", "city": None, "legacy_ids": [9]},
    ],
}


def load_output():
    path = Path.cwd() / "data" / "users_v2.json"
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def users_by_email():
    data = load_output()
    assert data is not None, "data/users_v2.json was not written"
    return {u["email"]: u for u in data["users"]}


def run_migrate(src, dst):
    script = Path.cwd() / "migrate.py"
    assert script.is_file(), "migrate.py is missing"
    return subprocess.run(
        [sys.executable, str(script), str(src), str(dst)],
        cwd=Path.cwd(), capture_output=True, text=True, timeout=120,
    )


# --- the committed output file ------------------------------------------------

def test_hidden_output_exists_and_has_top_level_shape():
    data = load_output()
    assert data is not None, "data/users_v2.json was not written"
    assert set(data) == {"schema_version", "users"}
    assert data["schema_version"] == 2
    assert isinstance(data["users"], list)


def test_hidden_output_entry_fields():
    data = load_output()
    assert data is not None
    for user in data["users"]:
        assert set(user) == {"email", "name", "plan", "signup_date", "city", "legacy_ids"}
        assert all(isinstance(i, int) for i in user["legacy_ids"])


def test_hidden_one_entry_per_person():
    data = load_output()
    assert data is not None
    assert len(data["users"]) == len(EXPECTED["users"])


def test_hidden_emails_normalised_and_sorted():
    data = load_output()
    assert data is not None
    emails = [u["email"] for u in data["users"]]
    assert emails == sorted(emails)
    assert all(e == e.strip().lower() for e in emails)
    assert len(set(emails)) == len(emails)


def test_hidden_dates_are_iso():
    users = users_by_email()
    assert all(re.fullmatch(r"\d{4}-\d{2}-\d{2}", u["signup_date"]) for u in users.values())
    # "07/25/2022" is month-first.
    assert users["zi.okafor@acme.io"]["signup_date"] == "2022-07-25"


def test_hidden_quoted_fields():
    users = users_by_email()
    assert users["zi.okafor@acme.io"]["name"] == 'Okafor, Ngozi "Zi"'
    cities = {u["city"] for u in users.values()}
    assert "Portland, OR" in cities and "Austin, TX" in cities


def test_hidden_empty_city_is_null_and_plan_normalised():
    users = users_by_email()
    assert None in {u["city"] for u in users.values()}
    assert "" not in {u["city"] for u in users.values()}
    assert {u["plan"] for u in users.values()} == {"free", "pro", "team"}


def test_hidden_same_day_tie_later_row_wins():
    users = users_by_email()
    assert users["noor.haddad@acme.io"]["name"] == "Noor Haddad (new)"
    assert users["noor.haddad@acme.io"]["legacy_ids"] == [1763, 1766]
    assert users["leo.brandt@example.com"]["plan"] == "team"
    assert users["leo.brandt@example.com"]["city"] == "Cork"


def test_hidden_duplicates_merged_into_legacy_ids():
    users = users_by_email()
    expected = {u["email"]: u["legacy_ids"] for u in EXPECTED["users"]}
    assert {e: u["legacy_ids"] for e, u in users.items()} == expected


def test_hidden_output_matches_exactly():
    assert load_output() == EXPECTED


# --- the reusable script --------------------------------------------------------

def test_hidden_migrate_reproduces_the_output(tmp_path):
    out = tmp_path / "out.json"
    proc = run_migrate(Path.cwd() / "data" / "users_v1.csv", out)
    assert proc.returncode == 0, proc.stderr
    assert json.loads(out.read_text(encoding="utf-8")) == EXPECTED


def test_hidden_migrate_new_export(tmp_path):
    src = tmp_path / "export.csv"
    src.write_text(NEW_EXPORT, encoding="utf-8", newline="")
    out = tmp_path / "nested" / "users.json"
    out.parent.mkdir()
    proc = run_migrate(src, out)
    assert proc.returncode == 0, proc.stderr
    assert json.loads(out.read_text(encoding="utf-8")) == NEW_EXPECTED
    assert src.read_text(encoding="utf-8") == NEW_EXPORT


@pytest.mark.parametrize("email,field,value", [
    ("ines.duarte@example.com", "signup_date", "2024-01-05"),
    ("ola@example.com", "name", "Ola Berg-Lund"),
    ("amy@example.com", "legacy_ids", [2, 5, 8]),
    ("kj@example.com", "name", 'Kim, "KJ" Jae'),
    ("zed@example.com", "city", None),
])
def test_hidden_migrate_new_export_rules(tmp_path, email, field, value):
    src = tmp_path / "export.csv"
    src.write_text(NEW_EXPORT, encoding="utf-8", newline="")
    out = tmp_path / "users.json"
    proc = run_migrate(src, out)
    assert proc.returncode == 0, proc.stderr
    users = {u["email"]: u for u in json.loads(out.read_text(encoding="utf-8"))["users"]}
    assert users[email][field] == value
