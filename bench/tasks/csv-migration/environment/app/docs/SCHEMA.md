# User export schemas

## v1: `users_v1.csv` (legacy, exported from the old admin panel)

UTF-8 CSV with a header row and standard CSV quoting (fields containing commas or quotes
are wrapped in double quotes; a literal quote inside a quoted field is written `""`).

| column        | notes                                                            |
|---------------|------------------------------------------------------------------|
| `user_id`     | integer, unique per row                                          |
| `full_name`   | free text, may have stray leading/trailing spaces                |
| `email`       | case and surrounding whitespace vary; the same person may appear on several rows |
| `signup_date` | one of three formats, see below                                  |
| `plan`        | `free`, `pro` or `team`, in any letter case, may have stray spaces |
| `city`        | free text, may be empty                                          |

`signup_date` comes in three formats, depending on which version of the admin panel
wrote the row:

- ISO: `2024-03-01`
- US: `MM/DD/YYYY`, e.g. `03/01/2024` is 1 March 2024 (month first, always)
- Long: `D Mon YYYY`, e.g. `1 Mar 2024` or `01 Mar 2024` (English three-letter month
  abbreviation, day with or without a leading zero)

The export also contains blank lines and rows whose fields are all empty.

## v2: `users_v2.json`

One UTF-8 JSON object:

```json
{
  "schema_version": 2,
  "users": [
    {
      "email": "ana.silva@example.com",
      "name": "Ana Silva",
      "plan": "pro",
      "signup_date": "2024-03-01",
      "city": "Porto",
      "legacy_ids": [1042, 1187]
    }
  ]
}
```

One entry per person, built from the v1 rows like this:

- `email`: leading/trailing whitespace stripped, lower-cased. This is the identity of a
  user: v1 rows with the same normalized email are the same person.
- Rows with an empty email (after stripping) are skipped; this covers blank lines and
  all-empty rows.
- Duplicate rows for the same email are merged into one entry. `name`, `plan`,
  `signup_date` and `city` are taken from the row with the most recent `signup_date`. If
  two rows share the most recent date, the row that appears later in the file wins.
- `legacy_ids`: the `user_id`s of every v1 row merged into the entry, as integers in
  ascending order.
- `name`: `full_name` with leading/trailing whitespace stripped.
- `plan`: stripped and lower-cased.
- `signup_date`: ISO 8601 date, `YYYY-MM-DD`.
- `city`: stripped; `null` when empty.
- `users` is sorted by `email` (plain string comparison, ascending).
