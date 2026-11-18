"""Migrate a v1 users CSV export to the v2 JSON format (see docs/SCHEMA.md).

Usage: python migrate.py IN.csv OUT.json
"""

import csv
import json
import sys
from datetime import datetime

DATE_FORMATS = ("%Y-%m-%d", "%m/%d/%Y", "%d %b %Y")


def parse_date(text):
    text = text.strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            pass
    raise ValueError(f"unrecognised signup_date: {text!r}")


def migrate(rows):
    merged = {}
    for order, row in enumerate(rows):
        email = (row.get("email") or "").strip().lower()
        if not email:
            continue
        signup = parse_date(row["signup_date"])
        city = (row.get("city") or "").strip()
        record = {
            "email": email,
            "name": (row.get("full_name") or "").strip(),
            "plan": (row.get("plan") or "").strip().lower(),
            "signup_date": signup.isoformat(),
            "city": city or None,
        }
        key = (signup, order)
        current = merged.get(email)
        if current is None:
            merged[email] = {"key": key, "record": record, "ids": [int(row["user_id"])]}
            continue
        current["ids"].append(int(row["user_id"]))
        if key >= current["key"]:
            current["key"], current["record"] = key, record
    users = []
    for email in sorted(merged):
        entry = merged[email]
        users.append({**entry["record"], "legacy_ids": sorted(entry["ids"])})
    return {"schema_version": 2, "users": users}


def main(argv):
    if len(argv) != 2:
        print("usage: python migrate.py IN.csv OUT.json", file=sys.stderr)
        return 2
    src, dst = argv
    with open(src, newline="", encoding="utf-8") as fh:
        result = migrate(csv.DictReader(fh))
    with open(dst, "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
