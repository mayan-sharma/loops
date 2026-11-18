# Harbor agents: loops and pi against LM Studio

Harbor runs each task in a Docker container; the agent runs inside it and talks to
LM Studio on the host.

## 1. Build the agent artifacts

Both agents install from files built on the host, so trial setup takes seconds and needs no
network inside the container (Harbor's own Pi agent runs apt, nvm, a Node download and
`npm install -g` in every trial, which here took minutes and timed out).

```bash
bash bench/agents/build-loops-linux.sh      # -> bench/agents/bin/loops
bash bench/agents/build-pi-bundle.sh        # -> bench/agents/bin/pi-bundle.tar.gz
```

From PowerShell, call Git Bash by its full path (a bare `bash` may be WSL's):

```powershell
& "C:\Program Files\Git\bin\bash.exe" bench/agents/build-loops-linux.sh
& "C:\Program Files\Git\bin\bash.exe" bench/agents/build-pi-bundle.sh
```

- **loops**: a static musl binary built in `rust:1.99.1-alpine3.23` (OpenSSL linked in
  statically, since reqwest uses `native-tls`). Rebuild after every Rust change; reruns are
  incremental (`target/linux-musl`, plus a `loops-cargo-registry` volume).
- **pi**: official Node.js `v24.22.3` linux-x64 (LTS; Node 26 needs `libatomic.so.1`, which
  `python:3.12-slim` lacks) plus `@earendil-works/pi-coding-agent@1.4.0` from npm, both
  under `/opt/pi`. `PiLmStudio` uploads it, unpacks it and links `node` and `pi` into
  `/usr/local/bin`. The script skips the build when the pins are unchanged (`FORCE=1`
  rebuilds); `NODE_VERSION=...` / `PI_VERSION=...` change them. Running pi with
  `--ak version=X` needs a bundle built with `PI_VERSION=X`; the agent checks this before
  queueing trials.
- pi needs no other binaries for its default tools (read, bash, edit, write); git and bash
  come from the task image. Its optional grep/find tools download ripgrep/fd on first use,
  which would need network; the bench does not enable them.
- Each script checks its artifact runs in `python:3.12-slim` (the pi bundle with
  `--network none`). The outputs are gitignored. Both agents refuse to start, before any
  trial, if their artifact is missing.

## 2. Load the model on the host

Task containers have no `lms`, so neither agent can load a model. Load it first, with the
window you want to test:

```bash
lms load google/gemma-4-12b --context-length 16384 -y
```

`PiLmStudio` reads that window from `http://localhost:1234/api/v0/models` and writes it into
pi's `contextWindow`. To set it yourself, pass `--ak context_window=16384`.

## 3. Run

The easiest way is through `bench.py`, which builds its arguments with `presets.harbor_args`.
To call Harbor directly, `bench/` has to be on `PYTHONPATH`:

```bash
export PYTHONPATH=bench                     # PowerShell: $env:PYTHONPATH = "bench"
harbor run -p bench/tasks -a agents.loops_agent:LoopsAgent -m google/gemma-4-12b
harbor run -p bench/tasks -a agents.pi_lmstudio:PiLmStudio -m google/gemma-4-12b
```

- `-m` is the LM Studio model key, passed through unchanged. Harbor logs "LiteLLM could not
  resolve model ..." for it. That warning is harmless.
- Both agents take `--ak base_url=<LM Studio root as the container sees it>`. The default is
  `http://host.docker.internal:1234`, and pi adds `/v1` itself. Harbor's `--base-url` sets
  the same value.
- loops options: `--ak max_rounds=60`, `--ak timeout=570` (seconds; kept below the task's
  600 s so loops writes its stats before Harbor cancels it), `--ak think=off|low|medium|high`,
  `--ak max_tokens=N`.
- pi options: pi `1.4.0` with thinking `medium` by default (matching the old local runs).
  Change them with `--ak reasoning_effort=...`, and the version with `--ak version=...`
  plus a matching bundle (see step 1). MCP servers are not supported (no adapter in the
  bundle). pi runs with
  `--no-extensions --no-skills --no-context-files --no-mcp`. Its session stays on, because
  Harbor reads token usage from it.
- `-a agents.loops_agent:LoopsAgent` is the current form. `--agent-import-path` still works
  but is deprecated in Harbor 0.25.

Results: `jobs/<job>/<trial>/agent/` holds `loops-answer.txt` (stdout), `loops-log.txt` (the
event log), `loops-stats.json` and `loops-exit-code.txt`. Tokens and rounds/tool counts end
up in the trial's `agent_result`. A loops exit code of 1 (the turn failed or timed out) is
still verified. Exit code 2 (a setup error, e.g. LM Studio unreachable) fails the trial
and shows loops' log.

## Reaching LM Studio from a container

- **Docker Desktop (Windows, macOS)** resolves `host.docker.internal` and forwards it to
  the host's loopback. LM Studio's default bind of `127.0.0.1:1234` should therefore work
  (this machine's `http-server-config.json` has `"networkInterface": "127.0.0.1"`). This is
  the same setup commonly used for Ollama + Docker Desktop, but it has not been tested here
  yet because Docker is not installed. If containers get "connection refused", turn on
  **Serve on Local Network** in LM Studio's server settings (it binds `0.0.0.0`).
- **Linux Docker Engine**: `host.docker.internal` does not exist, and traffic arrives on the
  bridge interface, not loopback. Do both of these:
  - turn on Serve on Local Network;
  - add the overlay `--extra-docker-compose bench/agents/host-gateway.compose.yaml` (it adds
    `extra_hosts: host.docker.internal:host-gateway`; `presets.linux_host_args()` returns it).
    Harbor has no `--add-host` environment kwarg; compose overlays are its mechanism.
- If a task restricts network (allowlist mode), Harbor allowlists the agent's `base_url`
  host automatically, because both agents declare it as their inference endpoint.
