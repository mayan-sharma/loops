Our build boxes keep running out of disk and `du` output is too noisy to paste into
tickets. Please write a small tool, `/app/du_report.py`, that reports the directories
taking the most space.

## Usage

```
python du_report.py ROOT [--top N] [--exclude-file PATH]
```

- `ROOT`: the directory to scan (absolute or relative to the current directory).
- `--top N`: how many directories to print; default `10`. `N` must be a whole number of
  at least 1.
- `--exclude-file PATH`: a file of glob patterns to leave out (see below).

Use only the Python standard library.

## What to count

- The size of a directory is the total size in bytes (the file's size as reported by
  `lstat`, `st_size`) of every regular file beneath it, at any depth.
- Every directory under `ROOT` is a candidate, and so is `ROOT` itself. Empty directories
  count, with size 0.
- Hidden files and directories (names starting with `.`) are counted like any other.
- Symbolic links are never followed and never counted: a symlink to a file adds nothing,
  and a symlink to a directory is not descended into and is not listed as a directory.
  Broken symlinks are ignored too.

## Exclude file

One pattern per line. Surrounding whitespace is stripped; blank lines and lines starting
with `#` are ignored. Patterns are shell-style wildcards as implemented by Python's
`fnmatch.fnmatchcase` (case-sensitive; `*` also matches `/`).

A file or directory is excluded when any pattern matches either its path relative to
`ROOT` (with `/` separators and no leading `./`, e.g. `logs/archive/app.log`) or its
name alone (e.g. `app.log`). An excluded file is not counted. An excluded directory is
not listed and nothing beneath it is counted.

## Output

One line per directory, largest first; directories of equal size are ordered by their
printed path (plain string comparison, ascending). Print at most `N` lines. Each line is
the size in bytes right-aligned in a 12-character field, two spaces, then the
directory's path relative to `ROOT` with `/` separators (no leading `./`, no trailing
`/`); `ROOT` itself is printed as `.`. In Python terms: `f"{size:>12}  {path}"`.

Nothing else goes to stdout. If `ROOT` is not an existing directory, or `--top` is not a
whole number of at least 1, or the exclude file can't be read, print an error to stderr,
print nothing to stdout, and exit with status 2. Otherwise exit with status 0.

## Example

There is a sample tree in `/app/sample/` and an exclude file in
`/app/sample-exclude.txt`:

```
$ cd /app
$ python du_report.py sample --top 5
      115316  .
       34600  logs
       29000  build
       24800  logs/archive
       23446  src
$ python du_report.py sample --exclude-file sample-exclude.txt
       54516  .
       23446  src
       15360  src/vendor
       14546  docs
        9800  logs
        7700  docs/api
        5180  assets
        4096  src/utils
        1280  assets/icons
           0  logs/archive
```
