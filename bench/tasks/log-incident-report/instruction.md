We had an incident overnight and I need an error summary for the postmortem. The service
logs were copied into `/app/logs/`: `app.log` (current), `app.log.1`, and the older,
gzip-compressed rotations `app.log.2.gz` and `app.log.3.gz`. Please go through all four
files and write `/app/report.json`.

## Log format

A well-formed line looks like this:

```
2024-11-02T03:51:35.651Z WARN  [api] W2001 slow query took 781ms table=invoices
2024-11-02T03:52:10.004Z ERROR [db] E1042 connection pool exhausted (active=50, waiting=7)
```

- a UTC timestamp in exactly the form `YYYY-MM-DDTHH:MM:SS.mmmZ` (three-digit
  milliseconds, trailing `Z`) that is a real date and time,
- one space, then the level: `DEBUG`, `INFO`, `WARN` or `ERROR`, padded with spaces to
  five characters,
- one space, then the component in square brackets (lowercase letters),
- one space, then the message.

For an `ERROR` line, the message starts with the error code: an upper-case `E` followed by
exactly four digits, then a space and the description.

The files also contain junk: stack-trace continuation lines, lines truncated by rotation,
lines from an old formatter, unknown levels, and `ERROR` lines whose code is missing or
not in the `E` + four digits form. Ignore every line that does not match the format
above. Only well-formed `ERROR` lines count; `WARN` codes such as `W2001` are not errors.

## Report

`/app/report.json` must contain one JSON object:

```json
{
  "total_errors": 41,
  "codes": [
    {"code": "E1042", "count": 30, "first_seen": "2024-11-02T01:15:42.120Z"},
    {"code": "E2210", "count": 11, "first_seen": "2024-11-02T00:07:03.555Z"}
  ]
}
```

- `total_errors`: the number of well-formed `ERROR` lines across all four files.
- `codes`: one entry per error code, sorted by code ascending.
- `count`: how many well-formed `ERROR` lines carry that code.
- `first_seen`: the earliest timestamp among those lines, copied exactly as it appears in
  the log. Lines are not guaranteed to be in timestamp order (some writers flush late),
  so take the minimum rather than the first one you read.

(The numbers above are only an example of the shape.)
