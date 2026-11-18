"""Harbor's `pi` agent, pointed at LM Studio on the host.

    PYTHONPATH=bench harbor run -p bench/tasks -a agents.pi_lmstudio:PiLmStudio \
        -m google/gemma-4-12b [--ak base_url=http://host.docker.internal:1234] \
        [--ak context_window=16384]

Harbor's Pi can already use a custom OpenAI-compatible endpoint (`--base-url`
plus `--ak model_api=openai-completions` plus `--api-key-name`), but the
models.json it writes has only the model id, so pi falls back to its default
context window instead of the window LM Studio loaded the model with. pi keeps
a 4,096-token margin inside that window and sends `max_tokens: 1` once the
conversation fills the rest, so it must match. This subclass:

- defaults the connection: base URL http://host.docker.internal:1234 (`/v1`
  appended), API style openai-completions, a dummy key in LMSTUDIO_API_KEY;
- writes contextWindow / maxTokens / zero cost into the model entry, with the
  window read from the host's LM Studio (`/api/v0/models`, loaded length)
  unless `context_window` is given;
- adds the flags the old bench used: --no-extensions --no-skills
  --no-context-files --no-mcp (sessions stay on: Harbor reads usage from them);
- pins pi 1.4.0 and thinking "medium" (what the old local runs used, via
  ~/.pi/agent/settings.json); override with `--ak reasoning_effort=...`;
- installs pi offline: Harbor's Pi runs apt, nvm, a Node download and
  `npm install -g` in every trial, which here takes minutes and can time out.
  This one uploads bench/agents/bin/pi-bundle.tar.gz (Node plus pi under
  /opt/pi; build it with bench/agents/build-pi-bundle.sh) and links `node` and
  `pi` into /usr/local/bin. Another pi version (`--ak version=...`) needs a
  bundle built with PI_VERSION=... .

The model id is passed unchanged (`google/gemma-4-12b`); it must be loaded on
the host before the run.
"""

from __future__ import annotations

import asyncio
import json
import shlex
import urllib.request
from pathlib import Path
from typing import Any, override

from harbor.agents.agent_auth_resolution import ResolvedModelConnection
from harbor.agents.installed.pi import Pi, PiOptions
from harbor.environments.base import BaseEnvironment
from harbor.models.agent.context import AgentContext
from pydantic import Field

DEFAULT_BASE_URL = "http://host.docker.internal:1234"
API_KEY_ENV = "LMSTUDIO_API_KEY"
PI_VERSION = "1.4.0"
EXTRA_FLAGS = "--no-extensions --no-skills --no-context-files --no-mcp"
AGENTS_DIR = Path(__file__).resolve().parent
BUNDLE = AGENTS_DIR / "bin" / "pi-bundle.tar.gz"
# Written by the build script next to the bundle: "node=vX pi=<package>@<version>".
BUNDLE_PINS = AGENTS_DIR / "bin" / "pi-bundle.pins"
BUILD_SCRIPT = AGENTS_DIR / "build-pi-bundle.sh"
REMOTE_BUNDLE = "/tmp/pi-bundle.tar.gz"
REMOTE_PREFIX = "/opt/pi"
# pi keeps 4,096 tokens of margin inside the window; less than this leaves
# almost nothing for the conversation.
SMALLEST_SENSIBLE_WINDOW = 16384


class PiLmStudioOptions(PiOptions):
    context_window: int | None = Field(
        default=None,
        ge=1,
        description="Window LM Studio loaded the model with (default: ask LM Studio).",
    )
    max_tokens: int = Field(
        default=4096, ge=1, description="pi's maxTokens for the model."
    )
    host_url: str = Field(
        default="http://localhost:1234",
        description="LM Studio as seen from the host, for reading the window.",
    )


def lmstudio_base_url(url: str | None) -> str:
    """LM Studio's OpenAI-compatible root: `url` (default: the host from a
    container) with `/v1` added if missing."""
    url = (url or DEFAULT_BASE_URL).rstrip("/")
    return url if url.endswith("/v1") else f"{url}/v1"


def _build_command(version: str | None = None) -> str:
    script = BUILD_SCRIPT.relative_to(AGENTS_DIR.parent.parent).as_posix()
    prefix = f"PI_VERSION={version} " if version else ""
    return f"{prefix}bash {script}"


def _missing_bundle_message() -> str:
    return f"{BUNDLE} not found. Build the pi bundle first: {_build_command()}"


def bundled_pi_version() -> str | None:
    """The pi version the bundle was built with, from the build script's pins."""
    try:
        pins = BUNDLE_PINS.read_text().split()
    except OSError:
        return None
    for pin in pins:
        if pin.startswith("pi="):
            return pin.rsplit("@", 1)[-1]
    return None


def check_bundle(version: str | None) -> None:
    """Raise if the bundle is missing or was built for another pi version."""
    if not BUNDLE.is_file():
        raise ValueError(_missing_bundle_message())
    bundled = bundled_pi_version()
    if version and bundled and version != bundled:
        raise ValueError(
            f"{BUNDLE.name} holds pi {bundled}, not {version}; rebuild it: "
            f"{_build_command(version)}"
        )


def loaded_context_length(host_url: str, model_id: str) -> int | None:
    """The window `model_id` is loaded with on the LM Studio at `host_url`."""
    url = f"{host_url.rstrip('/')}/api/v0/models"
    with urllib.request.urlopen(url, timeout=10) as response:
        models = json.load(response).get("data", [])
    for model in models:
        if model.get("id") == model_id and model.get("state") == "loaded":
            return model.get("loaded_context_length")
    return None


class PiLmStudio(Pi):
    options_model = PiLmStudioOptions
    options: PiLmStudioOptions

    def __init__(self, *args, base_url: str | None = None, **kwargs):
        kwargs.setdefault("model_api", "openai-completions")
        kwargs.setdefault("version", PI_VERSION)
        kwargs.setdefault("reasoning_effort", "medium")
        super().__init__(*args, base_url=lmstudio_base_url(base_url), **kwargs)
        self._context_window: int | None = None

    @classmethod
    @override
    def preflight(cls, kwargs=None, env=None) -> None:
        super().preflight(kwargs, env)
        check_bundle((kwargs or {}).get("version") or PI_VERSION)

    @override
    def get_version_command(self) -> str | None:
        return "pi --version"

    @override
    async def install(self, environment: BaseEnvironment) -> None:
        """Upload and unpack the prebuilt bundle; no apt, nvm or npm."""
        try:
            check_bundle(self._version)
        except ValueError as exc:
            raise FileNotFoundError(str(exc)) from exc
        if self.mcp_servers:
            raise ValueError(
                "PiLmStudio does not support MCP servers: the bundle has no "
                "pi-mcp-adapter (Harbor's Pi installs it with npm)."
            )
        await environment.upload_file(BUNDLE, REMOTE_BUNDLE)
        bin_dir = f"{REMOTE_PREFIX}/bin"
        await self.exec_as_root(
            environment,
            command=(
                "set -euo pipefail; "
                f"rm -rf {REMOTE_PREFIX}; "
                f"tar -xzf {REMOTE_BUNDLE} -C / && rm -f {REMOTE_BUNDLE} && "
                f"ln -sf {bin_dir}/node {bin_dir}/pi /usr/local/bin/ && "
                "pi --version"
            ),
        )
        # Harbor's Pi.run() starts with `. ~/.nvm/nvm.sh;`. Give the agent user
        # a stub so that line is a no-op instead of a "No such file" error.
        stub = shlex.quote(f"export PATH={bin_dir}:$PATH")
        await self.exec_as_agent(
            environment,
            command=(
                'mkdir -p "$HOME/.nvm" && [ -f "$HOME/.nvm/nvm.sh" ] || '
                f'echo {stub} >"$HOME/.nvm/nvm.sh"'
            ),
        )

    @classmethod
    @override
    def resolve_model_connection_config(cls, model_name, resolve_env, **options):
        """Default the endpoint, API style and key, for preflight and runtime alike.

        Harbor resolves the connection from the config before any agent exists
        (preflight), so defaults set only in ``__init__`` would not be seen there.
        """
        options = dict(options)
        options["kwargs"] = {
            "model_api": "openai-completions",
            **(options.get("kwargs") or {}),
        }
        options["base_url"] = lmstudio_base_url(options.get("base_url"))
        options["model_api_key_name"] = options.get("model_api_key_name") or API_KEY_ENV

        def with_dummy_key(*names: str) -> tuple[str, str] | None:
            found = resolve_env(*names)
            if found is None and API_KEY_ENV in names:
                # LM Studio ignores the key; pi wants one to exist.
                return API_KEY_ENV, "lm-studio"
            return found

        return super().resolve_model_connection_config(
            model_name, with_dummy_key, **options
        )

    @override
    def build_cli_flags(self) -> str:
        flags = super().build_cli_flags()
        return f"{flags} {EXTRA_FLAGS}".strip()

    @override
    def _build_custom_models_json(
        self, access: ResolvedModelConnection, model_id: str
    ) -> dict[str, Any] | None:
        models_json = super()._build_custom_models_json(access, model_id)
        if models_json is None:
            return None
        for provider in models_json["providers"].values():
            for model in provider["models"]:
                model.setdefault("name", model_id.rsplit("/", 1)[-1])
                model["contextWindow"] = self._context_window
                model["maxTokens"] = self.options.max_tokens
                model["cost"] = {
                    "input": 0,
                    "output": 0,
                    "cacheRead": 0,
                    "cacheWrite": 0,
                }
        return models_json

    async def _resolve_context_window(self) -> int:
        if self.options.context_window is not None:
            return self.options.context_window
        _, model_id = self._parse_model_name(self.model_name or "")
        try:
            window = await asyncio.to_thread(
                loaded_context_length, self.options.host_url, model_id
            )
        except OSError as exc:
            raise ValueError(
                f"could not ask LM Studio at {self.options.host_url} for the "
                f"window of {model_id} ({exc}); pass --ak context_window=<n>"
            ) from exc
        if not window:
            raise ValueError(
                f"{model_id} is not loaded in LM Studio at {self.options.host_url}; "
                "load it (lms load <id> --context-length <n>) or pass "
                "--ak context_window=<n>"
            )
        return int(window)

    @override
    async def run(
        self,
        instruction: str,
        environment: BaseEnvironment,
        context: AgentContext,
    ) -> None:
        self._context_window = await self._resolve_context_window()
        if self._context_window < SMALLEST_SENSIBLE_WINDOW:
            self.logger.warning(
                "pi gets a %d-token window; it keeps 4,096 of it as margin, so "
                "load the model with %d or more",
                self._context_window,
                SMALLEST_SENSIBLE_WINDOW,
            )
        await super().run(instruction, environment, context)
