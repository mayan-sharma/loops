Our nightly customer import (repo in `/app`) is mangling names. The CRM now shows
customers like `JosÃ©` from `MÃ¡laga` and `JÃ¼rgen MÃ¼ller`, and the four new sign-ups
from the web shop never arrived at all. The importer reads every `*.csv` file in
`/app/incoming/` and writes `/app/out/customers.json`:

```
cd /app && python -m importer incoming out/customers.json
```

The exports come from different systems and are not all in the same encoding: the CRM
writes UTF-8, the web shop writes UTF-8 with a byte order mark (BOM), and the old till
software at some branches writes Windows-1252. The files themselves are fine; the
importer is wrong. Please fix it so that every file is decoded with this rule, applied
to the whole file:

1. If the file starts with the UTF-8 BOM (bytes `EF BB BF`), decode it as UTF-8 and drop
   the BOM (Python's `utf-8-sig`).
2. Otherwise, if the whole file is valid UTF-8 (strict decoding succeeds), it is UTF-8.
3. Otherwise it is Windows-1252 (Python's `cp1252`).

Implement the rule in `importer.reader.decode_bytes(data: bytes) -> str`, which the
importer uses for every file.

The output file must be UTF-8 (no BOM) with every character written as itself, never
as a `\uXXXX` escape, and `\n` line endings: exactly the text
`json.dumps(records, ensure_ascii=False, indent=2) + "\n"` encoded as UTF-8. `records`
is the list the importer already builds (one object per customer with the keys `id`,
`name`, `email`, `city`, `country`, `source` in that order, sorted by `id`); keep the
rest of its behaviour (which files it reads, how it cleans up values, which rows it
skips, the `imported N customers from M files` line it prints) as it is.

When the importer is fixed, run it again so that `/app/out/customers.json` is
regenerated from the files in `/app/incoming/`. The existing tests in `/app/tests` must
keep passing. Standard library only.
