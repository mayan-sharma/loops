"""Harbor CLI arguments per agent, for bench.py and for copying into a shell.

    harbor run -p bench/tasks <harbor_args("loops", "google/gemma-4-12b", None)...>

Run harbor with PYTHONPATH containing bench/ so `agents.*` imports resolve.
"""

from __future__ import annotations

from pathlib import Path

DEFAULT_BASE_URL = "http://host.docker.internal:1234"

# Our agents, by name -> import path. Anything else is a Harbor built-in (`-a name`).
IMPORT_PATHS = {
    "loops": "agents.loops_agent:LoopsAgent",
    "pi": "agents.pi_lmstudio:PiLmStudio",
}

# Compose overlay mapping host.docker.internal to the host on Linux Docker
# Engine (Docker Desktop resolves it already; the overlay is harmless there).
HOST_GATEWAY_COMPOSE = Path(__file__).resolve().parent / "host-gateway.compose.yaml"


def harbor_args(agent: str, model: str, base_url: str | None) -> list[str]:
    """`harbor run` arguments selecting `agent` with `model`.

    For "loops" and "pi", `base_url` is LM Studio's root as seen from the
    task container (no `/v1`; pi's adapter adds it), default
    http://host.docker.internal:1234.
    """
    import_path = IMPORT_PATHS.get(agent)
    if import_path is None:
        return ["-a", agent, "-m", model]
    return [
        "-a",
        import_path,
        "-m",
        model,
        "--ak",
        f"base_url={base_url or DEFAULT_BASE_URL}",
    ]


def linux_host_args() -> list[str]:
    """Extra `harbor run` arguments for a Linux Docker Engine host."""
    return ["--extra-docker-compose", str(HOST_GATEWAY_COMPOSE)]
