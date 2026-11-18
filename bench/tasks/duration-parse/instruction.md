# Accept durations like `1h30m` in config files

Our config files spell timeouts as plain seconds (`request_timeout = 5400`), which nobody can
read at a glance. Please add duration parsing and formatting to `knobs`, and let the duration
settings use it.

## `knobs.parse_duration(text: str) -> int`

Returns the number of seconds. Put it in a new module `knobs/duration.py` and export it from
`knobs`.

- Leading and trailing whitespace is ignored.
- A duration is one or more *components*. A component is one or more ASCII digits immediately
  followed by a unit: `d` (86400 seconds), `h` (3600), `m` (60) or `s` (1). Units are lowercase
  only. Components may be written together or separated by whitespace: `"1h30m"`,
  `"1h 30m"`, `" 2d 4h "`. There is no whitespace between a number and its unit.
- Each unit may appear at most once, and units must appear in the order `d`, `h`, `m`, `s`
  (units may be skipped: `"1d30s"` is fine).
- A component's number is not limited by the next larger unit: `"90m"` is `5400`, `"36h"` is
  `129600`. Zero is fine: `"0s"` and `"0h0m"` are `0`.

Examples: `"45s" -> 45`, `"1h30m" -> 5400`, `"1d 2h 3m 4s" -> 93784`, `"05m" -> 300`.

Errors raise `ValueError` with exactly these messages, where `{text!r}` is the `repr()` of the
original argument (before stripping), checked in this order:

1. Empty or whitespace-only input: `empty duration`
2. Input that starts with `-` after stripping: `negative durations are not supported`
3. Anything else that is not a sequence of components as described above (unknown or uppercase
   unit, a number without a unit, a unit without a number, decimals, signs, a space between number and
   unit, other characters): `invalid duration: {text!r}`, e.g. `invalid duration: '1.5h'`
4. Going through the components left to right, the first one that breaks a unit rule:
   - its unit already appeared earlier: `duplicate unit {unit!r} in {text!r}`, e.g.
     `duplicate unit 'h' in '1h2h'`
   - otherwise, its unit comes before the previous component's unit in `d, h, m, s` order:
     `units out of order in {text!r}`, e.g. `units out of order in '30m1h'`

A non-string argument raises `TypeError`.

## `knobs.format_duration(seconds: int) -> str`

Also in `knobs/duration.py` and exported from `knobs`. Splits `seconds` into days, hours,
minutes and seconds (largest units first, each smaller part below its unit's size), leaves out
the parts that are zero, and joins the rest without spaces. Zero is `"0s"`.

Examples: `0 -> "0s"`, `45 -> "45s"`, `5400 -> "1h30m"`, `3600 -> "1h"`, `86405 -> "1d5s"`,
`93784 -> "1d2h3m4s"`, `864000 -> "10d"`.

A negative number raises `ValueError("negative durations are not supported")`; anything that is
not an `int` (including `bool`) raises `TypeError`. For every `n >= 0`,
`parse_duration(format_duration(n)) == n`.

## Settings

`Settings.from_dict` should accept a duration string for `request_timeout` and `retry_delay`
(stored as an `int` number of seconds, as now); plain non-negative `int` seconds keep working.
An invalid duration string raises `ConfigError` with the key name, a colon and a space followed
by the `parse_duration` error message, e.g. `request_timeout: invalid duration: '5x'`, the same
way `max_upload` reports bad sizes. Everything else in `knobs` stays as it is.
