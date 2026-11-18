"""Turning raw CSV rows into customer records."""


def normalize_row(row, source):
    """A customer record for one CSV row, or None if the row has no customer id."""
    raw_id = (row.get("customer_id") or "").strip()
    if not raw_id:
        return None
    return {
        "id": int(raw_id),
        "name": " ".join((row.get("name") or "").split()),
        "email": (row.get("email") or "").strip().lower(),
        "city": (row.get("city") or "").strip(),
        "country": (row.get("country") or "").strip().upper(),
        "source": source,
    }
