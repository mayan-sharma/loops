#!/usr/bin/env bash
# Builds a static Linux x86_64 `loops` for Harbor task containers and puts it at
# bench/agents/bin/loops, where LoopsAgent (loops_agent.py) uploads it from.
#
# Why musl on Alpine: reqwest uses `native-tls`, which on Linux is OpenSSL.
# A glibc build would link the host's libssl/glibc versions and break on task
# images that differ. Alpine ships static OpenSSL (`openssl-libs-static`), so
# with OPENSSL_STATIC=1 the musl binary links everything in and runs on any
# x86_64 Linux image, no Cargo feature change needed.
#
# Idempotent: the Linux target dir (target/linux-musl) and a named cargo
# registry volume persist between runs, so a rerun is an incremental build.
#
# Usage (from any directory; Git Bash on Windows, or any Linux/macOS shell):
#   bash bench/agents/build-loops-linux.sh
# Override the toolchain image with RUST_IMAGE=..., skip the smoke test with
# SMOKE_IMAGE= (empty).
set -euo pipefail

RUST_IMAGE="${RUST_IMAGE:-rust:1.99.1-alpine3.23}"
SMOKE_IMAGE="${SMOKE_IMAGE-python:3.12-slim}"

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo="$(cd "$here/../.." && pwd)"
repo_mount="$repo"
case "$(uname -s)" in
  MINGW* | MSYS* | CYGWIN*)
    # Git Bash rewrites /src-style arguments into Windows paths; turn that off
    # and give Docker a D:/... path it understands.
    export MSYS_NO_PATHCONV=1
    repo_mount="$(cd "$repo" && pwd -W)"
    ;;
esac

if ! command -v docker >/dev/null 2>&1; then
  echo "error: docker not found on PATH; install Docker Desktop (or Docker Engine) first" >&2
  exit 1
fi

mkdir -p "$here/bin"
echo "building loops for x86_64-unknown-linux-musl in $RUST_IMAGE ..."
docker run --rm --platform linux/amd64 \
  -v "$repo_mount:/src" \
  -v loops-cargo-registry:/usr/local/cargo/registry \
  -w /src \
  -e CARGO_TARGET_DIR=/src/target/linux-musl \
  -e OPENSSL_STATIC=1 \
  -e HOST_UID="$(id -u)" -e HOST_GID="$(id -g)" \
  "$RUST_IMAGE" sh -euc '
    apk add --no-cache musl-dev openssl-dev openssl-libs-static pkgconf >/dev/null
    cargo build --release --locked -p loops-tui
    install -m 755 target/linux-musl/release/loops bench/agents/bin/loops
    # On a Linux host the bind mount keeps root ownership; hand it back.
    if [ "$HOST_UID" != 0 ]; then
      chown -R "$HOST_UID:$HOST_GID" target/linux-musl bench/agents/bin || true
    fi
  '

if [ -n "$SMOKE_IMAGE" ]; then
  echo "checking the binary runs in $SMOKE_IMAGE ..."
  docker run --rm --platform linux/amd64 -v "$repo_mount/bench/agents/bin:/b:ro" \
    "$SMOKE_IMAGE" /b/loops --help >/dev/null
fi
echo "ok: $here/bin/loops"
