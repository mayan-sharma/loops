Bug report for `minibuild`, our tiny build tool (repo in `/app`; try it on
`/app/examples/site`). Incremental builds can't be trusted, and people have started
running `clean` before every build:

1. After editing `src/index.txt`, `build` rebuilds `public/index.html` but says
   `up-to-date public/sitemap.txt`, so the sitemap still describes the old page.
2. After deleting `public/stats.txt`, `build` says `up-to-date public/stats.txt` and the
   file stays missing.
3. After changing a rule's `command` in `build.json`, `build` keeps the output of the
   old command.

Please fix the cache so that these rules hold.

## When a target is up to date

`build` skips a target (prints `up-to-date T` and doesn't run its command) exactly when
**both** hold:

- its output file exists, and
- `.buildcache.json` has an entry for it, recorded when it was last built successfully,
  equal to its cache key now.

Otherwise it prints `build T`, runs the command and records the new key.

A target's cache key depends on exactly these things:

- the rule's `command` name;
- the rule's inputs, in the order listed: each input's path and the content (bytes) of
  that file. For an input that is another rule's target, that is the content of the
  target's output file after the target has been brought up to date in the current run,
  so a change propagates through any number of levels in a single `build`.

Nothing else counts: not modification times, not the plugin function's source code, and
not the target's own output content. So if a dependency is rebuilt but produces
byte-identical output, the targets using it stay up to date, and an output edited by hand
is not rebuilt (but the targets that use it are).

## Output

Unchanged: `build [TARGET ...]` visits the requested targets (default: all rules, in
`build.json` order) depth-first, each target after the targets among its inputs (in input
order), every target once. It prints one line per visited target, `build T` or
`up-to-date T`, then `done: N built, M up-to-date`.

`status [TARGET ...]` visits the same targets in the same order without running anything
or changing the cache, prints `stale T` or `ok T` for each, then `N stale, M ok`. A
target is `stale` when its output file is missing, when its cache key computed from the
files as they are now differs from the recorded one, or when any of its inputs is a target
that is stale; otherwise it is `ok`.

## Keep as is

- A missing source input is still reported before anything runs:
  `error: missing input src/x.txt for out/y.txt` on stderr, nothing on stdout, exit
  status 1 (for `status` too).
- A failing command still stops the build with exit status 1; targets built before it
  keep their cache entries, and the failed target has none.
- `.buildcache.json` keeps its shape, `{"version": 1, "keys": {"<target>": "<key>"}}`;
  what the key strings look like is up to you (caches written by the current code may
  simply count as stale). A missing cache, or one that isn't valid JSON of that shape
  with `"version": 1`, means everything is built.
- Config errors (exit 2), `clean`, and the CLI entry point `minibuild.cli.main(argv)`
  (`python -m minibuild [--dir DIR] build|status|clean`) don't change. Keep the existing
  tests in `/app/tests` passing.
