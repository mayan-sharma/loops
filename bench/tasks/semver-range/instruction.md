# Support version ranges in dependency specs

`pkgpin` only understands exact versions and `*`, so every plugin manifest pins exact versions and
we hand-edit them on every release. Please add range specs, with npm-style semantics, to
`pkgpin.resolver`. The signatures stay the same:

- `satisfies(version: str, spec: str) -> bool`
- `resolve(spec: str, versions: Iterable[str]) -> str | None`: the highest matching version (by
  semver precedence, i.e. `Version` ordering), returned as the string it was given in `versions`;
  `None` if nothing matches.

`pin()` in `pkgpin.lockfile` uses `resolve()` and should then accept ranges too.

## Spec syntax

A spec is one or more **terms separated by commas**; a version matches the spec when it satisfies
every term **and** the pre-release rule below. Whitespace around a term (and at either end of the
spec) is ignored; there is no whitespace inside a term. In the forms below `V` is a full version as
accepted by `Version.parse` (`MAJOR.MINOR.PATCH` with an optional `-prerelease`; partial versions
such as `1.2` or `1.x` are not allowed). The term forms are:

| Term | Meaning |
|---|---|
| `*` | no constraint |
| `V` or `=V` | exactly `V` |
| `>V`, `>=V`, `<V`, `<=V` | compared with semver precedence |
| `^V` | `>=V` and `<U`, where for `V = M.m.p[-pre]`: `U = (M+1).0.0` if `M > 0`; `U = 0.(m+1).0` if `M == 0` and `m > 0`; `U = 0.0.(p+1)` if `M == 0` and `m == 0` |
| `~V` | `>=V` and `<M.(m+1).0` |

Anything else is invalid, for example `""`, `1.2`, `^1.2`, `1.x`, `>= 1.0.0` (space inside the
term), `=>1.0.0`, `>=1.0.0,` (empty term), `1.0.0 - 2.0.0` or `1.0.0 || 2.0.0`. `satisfies()` and
`resolve()` raise `ValueError` for an invalid spec (a subclass such as `InvalidVersion` is fine),
and `resolve()` does so even when `versions` is empty.

## Pre-release rule

A version without a pre-release tag only has to satisfy the terms. A version **with** a pre-release
tag (such as `1.2.3-beta.2`) matches only if it satisfies the terms **and** at least one term of the
spec was written with a version that has a pre-release tag and the same `MAJOR.MINOR.PATCH` as the
candidate. For `^V` and `~V` the version written is `V` itself; their upper bound `U` never counts
(and has no pre-release tag). `*` never lets a pre-release through.

So `^1.2.3` never matches `2.0.0-rc.1` or `1.3.0-beta.1`, `^1.2.3-beta.2` matches
`1.2.3-beta.3` but not `1.2.4-beta.1`, and `>=1.0.0,<2.0.0-rc.1` matches `2.0.0-beta.1`.

## Examples

| Spec | Matches | Does not match |
|---|---|---|
| `*` | `0.0.1`, `3.1.4` | `1.0.0-rc.1` |
| `1.2.3`, `=1.2.3` | `1.2.3` | `1.2.4`, `1.2.3-rc.1` |
| `1.2.3-rc.1` | `1.2.3-rc.1` | `1.2.3-rc.2`, `1.2.3` |
| `>=1.2.0,<2.0.0` | `1.2.0`, `1.9.9` | `1.1.9`, `2.0.0`, `2.0.0-rc.1`, `1.5.0-beta` |
| `>1.2.3` | `1.2.4`, `9.0.0` | `1.2.3`, `1.2.4-alpha` |
| `<=1.2.3` | `1.2.3`, `0.1.0` | `1.2.4`, `1.2.3-rc.1` |
| `^1.2.3` | `1.2.3`, `1.9.0` | `1.2.2`, `2.0.0`, `2.0.0-rc.1`, `1.3.0-beta.1` |
| `^0.2.3` | `0.2.3`, `0.2.9` | `0.2.2`, `0.3.0` |
| `^0.0.3` | `0.0.3` | `0.0.2`, `0.0.4` |
| `^1.2.3-beta.2` | `1.2.3-beta.2`, `1.2.3-beta.10`, `1.2.3`, `1.4.0` | `1.2.3-beta.1`, `1.2.4-beta.1`, `2.0.0` |
| `~1.2.3` | `1.2.3`, `1.2.9` | `1.2.2`, `1.3.0` |
| `~0.2.3` | `0.2.9` | `0.3.0` |
| `~1.2.3-rc.1` | `1.2.3-rc.2`, `1.2.5` | `1.2.3-beta`, `1.2.4-rc.1`, `1.3.0` |
| `>=1.0.0-rc.1, <2.0.0-beta.3` | `1.0.0-rc.2`, `1.5.0`, `2.0.0-alpha`, `2.0.0-beta.2` | `1.0.0-beta`, `1.5.0-rc.1`, `2.0.0-beta.3`, `2.0.0` |

```python
resolve("^1.2.0", ["1.2.0", "1.9.3", "1.10.0-rc.1", "2.0.0"])   # '1.9.3'
resolve("~0.4.1", ["0.4.0", "0.5.0"])                           # None
```
