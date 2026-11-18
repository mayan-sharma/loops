Finance signed off on the v2 schema for the shop database (repo in `/app`). The change is
written up in `/app/docs/MIGRATION.md`: names split into first and last name, money
stored as integer cents instead of floating-point dollars, a new order `status` column,
a new index, and `PRAGMA user_version = 2`.

Please:

1. Write `/app/migrate.py`, a migration script that implements `docs/MIGRATION.md`
   exactly. It is run as `python migrate.py PATH` with the path of the database to
   migrate, and must follow the rules in that document: idempotent (running it on a
   database that is already at version 2 changes nothing and succeeds), all-or-nothing,
   and the exit statuses described there. We will run it against other copies of the
   database later, so it must work on any version-1 database, not just this snapshot.
2. Run it on the production snapshot `/app/data/shop.db`, so that file ends up at
   schema version 2.

Use only the Python standard library (`sqlite3` is fine).
