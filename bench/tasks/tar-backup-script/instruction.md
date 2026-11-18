We back up the studio website (`/app/site/`) every night, and the backups keep
changing even when the site doesn't, so we can't dedupe them or tell what changed. I
want a small, reproducible backup tool instead: `/app/backup.py` (Python 3.12, standard
library only) with two subcommands.

## `python backup.py create SRC ARCHIVE [--exclude GLOB ...]`

Writes a gzip-compressed tar archive of the directory `SRC` to the file `ARCHIVE`
(whose parent directory exists) and prints one line, `archived N files`, where `N` is
the number of files archived (not counting the manifest).

- **What goes in:** every regular file under `SRC`, at any depth, hidden files
  included. Symbolic links are never followed and never archived (neither links to
  files nor links to directories). Directories get no archive entries of their own.
- **Excludes:** `--exclude GLOB` may be given any number of times. A file or directory
  is excluded when a pattern matches, by Python's `fnmatch.fnmatchcase`, either its path
  relative to `SRC` (with `/` separators and no leading `./`, e.g. `blog/drafts/a.md`) or
  its name alone (e.g. `a.md`). An excluded directory is skipped with everything under
  it.
- **Names and order:** each file's member name is its path relative to `SRC`, as
  above. Members are in ascending order of name by plain string comparison of those
  `/`-separated paths (so `blog-index.html` comes before `blog/post.html`).
- **Metadata:** every member is a regular file entry with the file's size and its
  permission bits (`stat.S_IMODE(os.stat(path).st_mode)`) as mode, and with mtime `0`,
  uid `0`, gid `0`, and empty user and group names.
- **Manifest:** after the files, the archive ends with one more member named
  `MANIFEST.sha256` (mode `0o644`, the same mtime/uid/gid/names as above). It is UTF-8
  text with one line per archived file, in archive order:
  `<sha256 of the file's content as lowercase hex>  <member name>` (two spaces), each
  line ending in `\n`. With no files to archive it is empty.
- **Reproducible:** archiving the same content twice must give byte-identical
  `ARCHIVE` files, whatever the files' timestamps or owners, the archive's file name,
  or the time the command runs. In particular, the gzip header must store mtime `0`
  and no file name.

If `SRC` is not an existing directory, print an error to stderr and exit with status
2. Otherwise exit with status 0.

## `python backup.py verify ARCHIVE`

Checks an archive (one made by `create` or by any other tool) against its manifest by
re-hashing the content of its members:

- a file listed in the manifest that is not a member of the archive: `MISSING <name>`
- a listed member whose SHA-256 differs from the manifest: `MISMATCH <name>`
- a regular-file member other than `MANIFEST.sha256` that is not listed: `EXTRA <name>`

If there are no problems, print `OK` and exit 0. Otherwise print one line per problem,
ordered by name (plain string comparison), and exit 1. If the archive has no
`MANIFEST.sha256` member, print `NO MANIFEST` and exit 1. If `ARCHIVE` does not exist or
is not a readable gzip-compressed tar archive, print an error to stderr (nothing to
stdout) and exit 2.

## Tonight's backup

Once the tool works, back up the site, leaving out editor temp files and the page
cache:

```
cd /app && mkdir -p backups
python backup.py create site backups/site.tar.gz --exclude '*.tmp' --exclude cache
```

so that `/app/backups/site.tar.gz` exists and `python backup.py verify
backups/site.tar.gz` prints `OK`.
