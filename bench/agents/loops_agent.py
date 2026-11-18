"""Harbor installed agent for loops.

    PYTHONPATH=bench harbor run -p bench/tasks -a agents.loops_agent:LoopsAgent \
        -m google/gemma-4-12b [--ak base_url=http://host.docker.internal:1234] \
        [--ak max_rounds=60] [--ak timeout=570]

The model id goes to `loops --model` unchanged (an LM Studio key such as
`google/gemma-4-12b`). LM Studio runs on the host; inside the container it is
reached at `base_url` (default http://host.docker.internal:1234), passed to
loops as LOOPS_BASE_URL. Harbor's own `--base-url` flag sets the same value.
The model must already be loaded on the host: the container has no `lms`, so
loops cannot load it there.

Install uploads a prebuilt static binary, bench/agents/bin/loops (build it with
bench/agents/build-loops-linux.sh), so setup needs no network or toolchain.
"""

from __future__ import annotations

import hashlib
import json
import re
import shlex
from pathlib import Path
from typing import Any, Literal, override

from harbor.agents.agent_auth_resolution import ModelConnectionSpec
from harbor.agents.capabilities import AgentCapabilities
from harbor.agents.installed.base import BaseInstalledAgent, with_prompt_template
from harbor.agents.options import InstalledAgentOptions
from harbor.environments.base import BaseEnvironment
from harbor.models.agent.context import AgentContext, ModelUsage
from harbor.models.model_api_format import ModelApiFormat
from pydantic import Field

AGENTS_DIR = Path(__file__).resolve().parent
BINARY = AGENTS_DIR / "bin" / "loops"
BUILD_SCRIPT = AGENTS_DIR / "build-loops-linux.sh"
REMOTE_BINARY = "/usr/local/bin/loops"
DEFAULT_BASE_URL = "http://host.docker.internal:1234"

STATS_FILE = "loops-stats.json"
STDOUT_FILE = "loops-answer.txt"
STDERR_FILE = "loops-log.txt"
EXIT_FILE = "loops-exit-code.txt"


class LoopsOptions(InstalledAgentOptions):
    """`--ak` options. `base_url` is inherited (it is also Harbor's `--base-url`)."""

    max_rounds: int = Field(default=60, ge=1, description="loops --max-rounds.")
    # Tasks give the agent 600s; loops stops itself a little earlier so it
    # writes its stats instead of being cancelled by Harbor mid-turn.
    timeout: int = Field(default=570, ge=1, description="loops --timeout, in seconds.")
    think: Literal["off", "low", "medium", "high", "default"] | None = Field(
        default=None, description="loops --think (default: the model's own)."
    )
    max_tokens: int | None = Field(
        default=None, ge=1, description="loops --max-tokens."
    )


def _cargo_version() -> str:
    cargo = AGENTS_DIR.parent.parent / "Cargo.toml"
    try:
        match = re.search(r'^version\s*=\s*"([^"]+)"', cargo.read_text(), re.MULTILINE)
    except OSError:
        match = None
    return match.group(1) if match else "unknown"


def _missing_binary_message() -> str:
    return (
        f"{BINARY} not found. Build the Linux binary first: "
        f"bash {BUILD_SCRIPT.relative_to(AGENTS_DIR.parent.parent).as_posix()}"
    )


class LoopsAgent(BaseInstalledAgent):
    capabilities = AgentCapabilities(base_url=True)
    # Lets `--base-url` / `--ak base_url=` through Harbor's checks. loops gets
    # the URL itself (LOOPS_BASE_URL), so no provider env vars are projected.
    MODEL_CONNECTION = ModelConnectionSpec(
        base_url_destination_names={"default": None},
        supported_api_formats=[ModelApiFormat.OPENAI_CHAT_COMPLETIONS],
    )
    options_model = LoopsOptions
    options: LoopsOptions

    def __init__(self, *args, base_url: str | None = None, **kwargs):
        # Defaulted here, not in run(), so Harbor's network allowlist sees it.
        super().__init__(*args, base_url=base_url or DEFAULT_BASE_URL, **kwargs)

    @staticmethod
    @override
    def name() -> str:
        return "loops"

    @override
    def version(self) -> str | None:
        """Cargo version plus a hash of the uploaded binary, so results name the build."""
        if self._version:
            return self._version
        try:
            digest = hashlib.sha256(BINARY.read_bytes()).hexdigest()[:12]
        except OSError:
            return _cargo_version()
        return f"{_cargo_version()}+{digest}"

    @classmethod
    @override
    def preflight(cls, kwargs=None, env=None) -> None:
        super().preflight(kwargs, env)
        if not BINARY.is_file():
            raise ValueError(_missing_binary_message())

    @property
    def lmstudio_url(self) -> str:
        return (self.options.base_url or DEFAULT_BASE_URL).rstrip("/")

    def loops_command(self, instruction: str) -> str:
        """The shell command run in the task's workdir (the image's WORKDIR, /app)."""
        logs = self.environment_logs_dir
        args = [
            "loops",
            "--print",
            instruction,
            "--stats",
            str(logs / STATS_FILE),
            "--timeout",
            str(self.options.timeout),
            "--max-rounds",
            str(self.options.max_rounds),
        ]
        if self.model_name:
            args += ["--model", self.model_name]
        if self.options.think:
            args += ["--think", self.options.think]
        if self.options.max_tokens:
            args += ["--max-tokens", str(self.options.max_tokens)]
        out = shlex.quote(str(logs / STDOUT_FILE))
        err = shlex.quote(str(logs / STDERR_FILE))
        code = shlex.quote(str(logs / EXIT_FILE))
        # Exit 1 is a turn that failed or timed out: a real outcome the
        # verifier scores. Exit 2 is a setup error (e.g. LM Studio unreachable):
        # fail the trial and show why.
        return (
            f"mkdir -p {shlex.quote(str(logs))}; "
            f"{shlex.join(args)} >{out} 2>{err}; code=$?; "
            f"echo $code >{code}; "
            f'if [ "$code" -gt 1 ]; then tail -n 40 {err} >&2; exit "$code"; fi'
        )

    @override
    async def install(self, environment: BaseEnvironment) -> None:
        if not BINARY.is_file():
            raise FileNotFoundError(_missing_binary_message())
        await self.ensure_system_dependencies(environment, ("git", "bash"))
        await environment.upload_file(BINARY, REMOTE_BINARY)
        await self.exec_as_root(
            environment,
            command=f"chmod 755 {REMOTE_BINARY} && {REMOTE_BINARY} --help >/dev/null",
        )

    @override
    @with_prompt_template
    async def run(
        self,
        instruction: str,
        environment: BaseEnvironment,
        context: AgentContext,
    ) -> None:
        await self.exec_as_agent(
            environment,
            command=self.loops_command(instruction),
            env={"LOOPS_BASE_URL": self.lmstudio_url},
        )

    @override
    def populate_context_post_run(self, context: AgentContext) -> None:
        stats = self._read_stats()
        exit_code = self._read_exit_code()
        if stats is None:
            context.metadata = {"outcome": "no-stats", "exit_code": exit_code}
            return
        calls = stats.get("tool_calls") or []
        names: dict[str, int] = {}
        for call in calls:
            names[call.get("name", "?")] = names.get(call.get("name", "?"), 0) + 1
        prompt = int(stats.get("prompt_tokens_total") or 0)
        completion = int(stats.get("completion_tokens_total") or 0)
        context.n_input_tokens = prompt
        context.n_output_tokens = completion
        model = stats.get("model") or self.model_name or "unknown"
        context.model_usage = {
            model: ModelUsage(n_input_tokens=prompt, n_output_tokens=completion)
        }
        context.metadata = {
            "outcome": stats.get("outcome"),
            "error": stats.get("error"),
            "exit_code": exit_code,
            "rounds": stats.get("rounds"),
            "cut_offs": stats.get("cut_offs"),
            "tool_calls": len(calls),
            "tool_errors": sum(1 for call in calls if call.get("is_error")),
            "tool_call_names": names,
            "prompt_tokens_last": stats.get("prompt_tokens_last"),
            "elapsed_ms": stats.get("elapsed_ms"),
        }

    def _read_stats(self) -> dict[str, Any] | None:
        path = self.logs_dir / STATS_FILE
        try:
            stats = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            self.logger.debug(f"No loops stats at {path}: {exc}")
            return None
        return stats if isinstance(stats, dict) else None

    def _read_exit_code(self) -> int | None:
        try:
            return int((self.logs_dir / EXIT_FILE).read_text().strip())
        except (OSError, ValueError):
            return None
