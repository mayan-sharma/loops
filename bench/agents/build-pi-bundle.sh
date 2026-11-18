#!/usr/bin/env bash
# Builds bench/agents/bin/pi-bundle.tar.gz: a pinned official Node.js linux-x64
# runtime with pi installed under one prefix, /opt/pi. PiLmStudio
# (pi_lmstudio.py) uploads and extracts it, so trial setup needs no network
# (Harbor's own Pi agent runs apt, nvm, a Node download and `npm install -g`
# on every trial).
#
# Layout inside the archive (extract with `tar -xzf ... -C /`):
#   opt/pi/bin/node                 official Node binary (glibc >= 2.28, libstdc++)
#   opt/pi/bin/pi                   -> ../lib/node_modules/<pkg>/dist/cli.js
#   opt/pi/lib/node_modules/<pkg>   pi and its dependencies
#   opt/pi/VERSIONS                 what was bundled
# npm, npx, corepack, headers and docs are dropped: nothing installs at run time.
#
# pi needs no other binaries for the tools the bench uses (read, bash, edit,
# write). Its optional grep/find tools want ripgrep/fd and download them on
# first use, which needs network; the bench does not enable them. git and bash
# come from the task image.
#
# Idempotent: skips the build when the archive exists and was built from the
# same pins (FORCE=1 rebuilds). The build runs in Docker, in the task image
# itself, so the smoke test checks the same glibc pi will run on.
#
# Usage (from any directory; Git Bash on Windows, or any Linux/macOS shell):
#   bash bench/agents/build-pi-bundle.sh
# Overrides: NODE_VERSION=..., PI_VERSION=..., FORCE=1,
# SMOKE_IMAGE= (empty) to skip the offline smoke test.
set -euo pipefail

# Node 24 "Krypton" (LTS to April 2028). Node 26 (the newest LTS) links
# libatomic.so.1, which python:3.12-slim lacks; 24 needs only libc/libstdc++.
# pi 1.4.0 wants node >= 22.19.
NODE_VERSION="${NODE_VERSION:-v24.22.3}"
PI_VERSION="${PI_VERSION:-1.4.0}"           # keep in step with pi_lmstudio.PI_VERSION
PI_PACKAGE="${PI_PACKAGE:-@earendil-works/pi-coding-agent}"  # Harbor's name for pi >= 0.74
BUILD_IMAGE="${BUILD_IMAGE:-python:3.12-slim}"
SMOKE_IMAGE="${SMOKE_IMAGE-python:3.12-slim}"

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
out_mount="$here/bin"
case "$(uname -s)" in
  MINGW* | MSYS* | CYGWIN*)
    # Git Bash rewrites /out-style arguments into Windows paths; turn that off
    # and give Docker a D:/... path it understands.
    export MSYS_NO_PATHCONV=1
    mkdir -p "$here/bin"
    out_mount="$(cd "$here/bin" && pwd -W)"
    ;;
esac

if ! command -v docker >/dev/null 2>&1; then
  echo "error: docker not found on PATH; install Docker Desktop (or Docker Engine) first" >&2
  exit 1
fi

mkdir -p "$here/bin"
bundle="$here/bin/pi-bundle.tar.gz"
stamp="$here/bin/pi-bundle.pins"
pins="node=$NODE_VERSION pi=$PI_PACKAGE@$PI_VERSION"

if [ -z "${FORCE:-}" ] && [ -f "$bundle" ] && [ "$(cat "$stamp" 2>/dev/null)" = "$pins" ]; then
  echo "up to date: $bundle ($pins); FORCE=1 rebuilds"
else
  echo "building pi bundle ($pins) in $BUILD_IMAGE ..."
  rm -f "$stamp"
  docker run --rm --platform linux/amd64 \
    -v "$out_mount:/out" \
    -e NODE_VERSION="$NODE_VERSION" -e PI_VERSION="$PI_VERSION" -e PI_PACKAGE="$PI_PACKAGE" \
    -e HOST_UID="$(id -u)" -e HOST_GID="$(id -g)" \
    "$BUILD_IMAGE" bash -euo pipefail -c '
      tarball="node-$NODE_VERSION-linux-x64.tar.gz"
      cd /tmp
      # python is in the image; curl is not.
      python3 - "$NODE_VERSION" "$tarball" <<"PY"
import hashlib, sys, urllib.request
version, name = sys.argv[1:]
base = f"https://nodejs.org/dist/{version}/"
sums = urllib.request.urlopen(base + "SHASUMS256.txt", timeout=60).read().decode()
want = next(line.split()[0] for line in sums.splitlines() if line.endswith("  " + name))
data = urllib.request.urlopen(base + name, timeout=600).read()
got = hashlib.sha256(data).hexdigest()
if got != want:
    sys.exit(f"sha256 mismatch for {name}: {got} != {want}")
open(name, "wb").write(data)
print(f"downloaded {name} ({len(data) // 1024 // 1024} MiB), sha256 ok")
PY
      mkdir -p /opt/pi
      tar -xzf "$tarball" -C /opt/pi --strip-components=1
      export PATH=/opt/pi/bin:$PATH
      # --ignore-scripts as Harbor does: no install scripts, no network at run time.
      npm_config_update_notifier=false npm install -g --prefix /opt/pi --ignore-scripts --no-audit --no-fund \
        "$PI_PACKAGE@$PI_VERSION"
      npm_version="$(npm --version)"
      rm -rf /opt/pi/lib/node_modules/npm /opt/pi/lib/node_modules/corepack \
        /opt/pi/bin/npm /opt/pi/bin/npx /opt/pi/bin/corepack \
        /opt/pi/include /opt/pi/share /opt/pi/CHANGELOG.md /opt/pi/README.md
      printf "node %s\npi %s@%s\nbuilt-with npm %s\n" \
        "$(node --version)" "$PI_PACKAGE" "$(pi --version 2>&1 | tail -n 1)" "$npm_version" \
        >/opt/pi/VERSIONS
      cat /opt/pi/VERSIONS
      tar -czf /out/pi-bundle.tar.gz.tmp --owner=0 --group=0 --numeric-owner -C / opt/pi
      mv /out/pi-bundle.tar.gz.tmp /out/pi-bundle.tar.gz
      # On a Linux host the bind mount keeps root ownership; hand it back.
      if [ "$HOST_UID" != 0 ]; then chown "$HOST_UID:$HOST_GID" /out/pi-bundle.tar.gz || true; fi
    '
  echo "$pins" >"$stamp"
fi

if [ -n "$SMOKE_IMAGE" ]; then
  echo "checking the bundle runs offline in $SMOKE_IMAGE ..."
  docker run --rm --platform linux/amd64 --network none -v "$out_mount:/b:ro" \
    "$SMOKE_IMAGE" bash -euo pipefail -c '
      tar -xzf /b/pi-bundle.tar.gz -C /
      ln -sf /opt/pi/bin/node /opt/pi/bin/pi /usr/local/bin/
      cd /tmp && echo "node $(node --version), pi $(pi --version 2>&1 | tail -n 1)"
    '
fi
echo "ok: $bundle ($(du -h "$bundle" | cut -f1))"
