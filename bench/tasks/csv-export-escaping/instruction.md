# CSV exports break when a customer name contains a comma

Last night's `customers.csv` failed to import into the ledger. The culprit was a customer called
`Smith, Jones & Co`: our exporter joins fields with `","` by hand, so that name became two columns
and every column after it shifted. The same happens with notes that contain line breaks (one record
turns into two) and with names that contain double quotes. `order_lines.csv` has the same problem
with product descriptions like `Cable, 2m`.

Please make both exports in `reports/csv_export.py` (`render_customers` and `render_order_lines`,
and therefore `export_customers` and `export_order_lines`) produce proper RFC 4180 CSV. The ledger
importer is strict, so exactly this:

- A field is enclosed in double quotes **only if** it contains a comma, a double quote (`"`), a
  carriage return (`\r`) or a line feed (`\n`). All other fields, including empty fields and fields
  with leading or trailing spaces, are written as they are, without quotes.
- Inside a quoted field, every `"` is written as two double quotes (`""`). Line breaks inside a field
  are kept as they are (not removed or converted).
- Every record, including the header and the last record, ends with `\r\n`. There is nothing after
  the final `\r\n`. A report with no rows is just the header record.
- Headers, column order, and the formatting of numbers, dates and missing values stay exactly as
  they are today (see `reports/formatting.py`; for example `1234.50`, `2.5`, `2024-03-01`, and an
  empty field for no date).
- The files written by `export_customers` / `export_order_lines` contain exactly the rendered text,
  encoded as UTF-8 without a BOM, with no newline translation on any platform.

For example, a customer with id 7, name `Smith, Jones & Co`, email `ap@sj.example`, country `GB`,
2 orders, total `Decimal("99.9")`, no last order and the notes `Ask for "Bob"` followed by a line
break and `Net 30` is the record

```
7,"Smith, Jones & Co",ap@sj.example,GB,2,99.90,,"Ask for ""Bob""
Net 30"
```

followed by `\r\n` (the line break inside the notes is the original `\n`).
