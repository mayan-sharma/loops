"""Reading CSV exports.

The branch systems export CSV in different encodings: the CRM writes UTF-8, the web
shop writes UTF-8 with a byte order mark, and the old Windows till software at some
branches writes Windows-1252.
"""

import csv
import io
from pathlib import Path


def decode_bytes(data):
    """Decode the raw bytes of an export file to text."""
    return data.decode("latin-1")


def read_rows(path):
    """The rows of the CSV file at `path`, as dicts keyed by normalised header names."""
    text = decode_bytes(Path(path).read_bytes())
    reader = csv.reader(io.StringIO(text, newline=""))
    rows = list(reader)
    if not rows:
        return []
    header = [name.strip().lower() for name in rows[0]]
    return [dict(zip(header, row)) for row in rows[1:] if any(cell.strip() for cell in row)]
