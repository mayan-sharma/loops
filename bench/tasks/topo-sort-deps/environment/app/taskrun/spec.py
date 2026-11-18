"""Loading and validating task specs."""

import json
import re
from dataclasses import dataclass
from pathlib import Path

from .errors import SpecError

_NAME = re.compile(r"[A-Za-z0-9_.:-]+")
_KEYS = {"cmd", "deps", "description"}


@dataclass(frozen=True)
class Task:
    name: str
    cmd: str
    deps: tuple[str, ...] = ()
    description: str = ""


def _task_from_dict(name, data) -> Task:
    if not isinstance(name, str) or not _NAME.fullmatch(name):
        raise SpecError(f"invalid task name: {name!r}")
    if not isinstance(data, dict):
        raise SpecError(f"task {name!r}: expected an object")
    extra = sorted(set(data) - _KEYS)
    if extra:
        raise SpecError(f"task {name!r}: unknown key {extra[0]!r}")
    cmd = data.get("cmd")
    if not isinstance(cmd, str) or not cmd.strip():
        raise SpecError(f"task {name!r}: 'cmd' must be a non-empty string")
    deps = data.get("deps", [])
    if not isinstance(deps, list) or not all(isinstance(d, str) for d in deps):
        raise SpecError(f"task {name!r}: 'deps' must be a list of task names")
    if len(set(deps)) != len(deps):
        raise SpecError(f"task {name!r}: duplicate dependency")
    description = data.get("description", "")
    if not isinstance(description, str):
        raise SpecError(f"task {name!r}: 'description' must be a string")
    return Task(name, cmd, tuple(deps), description)


class Spec:
    def __init__(self, tasks: dict[str, Task]) -> None:
        self.tasks = dict(tasks)

    @classmethod
    def from_dict(cls, data) -> "Spec":
        if not isinstance(data, dict) or not isinstance(data.get("tasks"), dict):
            raise SpecError("expected an object with a 'tasks' object")
        return cls({name: _task_from_dict(name, t) for name, t in data["tasks"].items()})

    @classmethod
    def from_file(cls, path) -> "Spec":
        try:
            text = Path(path).read_text(encoding="utf-8")
        except OSError as exc:
            raise SpecError(f"cannot read {path}: {exc.strerror}") from None
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise SpecError(f"{path}: invalid JSON: {exc.msg} (line {exc.lineno})") from None
        return cls.from_dict(data)

    def __contains__(self, name: str) -> bool:
        return name in self.tasks

    def __getitem__(self, name: str) -> Task:
        return self.tasks[name]

    def names(self) -> list[str]:
        return sorted(self.tasks)
