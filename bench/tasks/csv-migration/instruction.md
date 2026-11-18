The new accounts service only reads the v2 user format, so we need to migrate the last
legacy export. Both formats are described in `/app/docs/SCHEMA.md`; the export is
`/app/data/users_v1.csv`. It's messy (mixed date formats, the same person on several rows
with differently cased emails, stray spaces, blank lines), and the schema doc spells out
how each of those must be handled.

Two deliverables:

1. `/app/data/users_v2.json`: the migrated export, exactly as `SCHEMA.md` describes.
2. `/app/migrate.py`: a reusable script that produces it, because ops will re-run the
   migration on fresh exports from the other regions:

   ```
   python migrate.py IN.csv OUT.json
   ```

   It reads the v1 CSV at `IN.csv`, writes the v2 JSON to `OUT.json` (both paths may be
   anywhere, absolute or relative), exits with status 0 on success, and must not modify
   the input. Standard library only.
