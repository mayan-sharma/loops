"""The project: ``build.json`` rules plus the plugin module's commands.

    {
      "plugin": "rules.py",
      "rules": [
        {"target": "out/all.txt", "inputs": ["src/a.txt", "src/b.txt"], "command": "concat"},
        {"target": "out/ALL.txt", "inputs": ["out/all.txt"], "command": "upper"}
      ]
    }

Paths are relative to the project directory (the one holding ``build.json``). An input
that is another rule's target is a dependency: that target is brought up to date first.
``plugin`` defaults to ``rules.py``.
"""

import json
from dataclasses import dataclass
from pathlib import Path

from .errors import ConfigError
from .plugin import load_plugin

CONFIG_NAME = "build.json"
CACHE_NAME = ".buildcache.json"


@dataclass(frozen=True)
class Rule:
    target: str
    inputs: tuple
    command: str


@dataclass
class Project:
    root: Path
    rules: dict  # target -> Rule, in build.json order
    commands: dict  # command name -> function

    @property
    def cache_path(self):
        return self.root / CACHE_NAME

    def path(self, name):
        return self.root / name

    def is_target(self, name):
        return name in self.rules


def load_project(root):
    root = Path(root)
    config_path = root / CONFIG_NAME
    try:
        config = json.loads(config_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ConfigError(f"no {CONFIG_NAME} in {root}") from None
    except (OSError, ValueError) as exc:
        raise ConfigError(f"cannot read {CONFIG_NAME}: {exc}") from None
    if not isinstance(config, dict) or not isinstance(config.get("rules"), list):
        raise ConfigError(f'{CONFIG_NAME} must be an object with a "rules" list')

    commands = load_plugin(root / config.get("plugin", "rules.py"))
    rules = {}
    for index, raw in enumerate(config["rules"], 1):
        rule = _parse_rule(raw, index)
        if rule.target in rules:
            raise ConfigError(f"duplicate target {rule.target}")
        if rule.command not in commands:
            raise ConfigError(f"unknown command '{rule.command}' for {rule.target}")
        rules[rule.target] = rule
    return Project(root=root, rules=rules, commands=commands)


def _parse_rule(raw, index):
    if not isinstance(raw, dict):
        raise ConfigError(f"rule {index} must be an object")
    target, inputs, command = raw.get("target"), raw.get("inputs", []), raw.get("command")
    if not isinstance(target, str) or not target:
        raise ConfigError(f"rule {index} needs a target")
    if not isinstance(command, str) or not command:
        raise ConfigError(f"rule {index} ({target}) needs a command")
    if not isinstance(inputs, list) or not all(isinstance(i, str) and i for i in inputs):
        raise ConfigError(f"rule {index} ({target}): inputs must be a list of paths")
    return Rule(target=target, inputs=tuple(inputs), command=command)
