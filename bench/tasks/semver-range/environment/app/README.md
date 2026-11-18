# pkgpin

Resolves the dependency specs in our plugin manifests against the internal package index
and writes a lockfile of exact versions.

```python
from pkgpin import pin, resolve

resolve("*", ["1.0.0", "1.2.0", "2.0.0-beta.1"])        # '1.2.0'
pin({"cli-kit": "1.4.2"}, {"cli-kit": ["1.4.1", "1.4.2"]})  # {'cli-kit': '1.4.2'}
```

- `pkgpin.version.Version`: parse and compare semantic versions (`MAJOR.MINOR.PATCH` with an
  optional `-pre.release` part; no build metadata). Ordering follows semver precedence.
- `pkgpin.resolver`: `satisfies(version, spec)` and `resolve(spec, versions)`.
- `pkgpin.lockfile`: `pin(manifest, index)` and `write_lockfile(pins, path)`.

Run the tests with `python -m pytest tests`.
