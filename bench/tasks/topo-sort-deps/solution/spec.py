"""Loading and validating task specs."""

import heapq
import json
import re
from collections import deque
from dataclasses import dataclass
from pathlib import Path

from .errors import CycleError, SpecError, UnknownTask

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

    def plan(self, targets) -> list[str]:
        """The tasks needed for `targets`, each after its dependencies.

        Among the tasks whose dependencies have all been planned, the alphabetically
        smallest comes next.
        """
        needed = self._closure(targets)
        self._check_cycles(needed)
        waiting = {name: set(self.tasks[name].deps) for name in needed}
        dependents: dict[str, list[str]] = {name: [] for name in needed}
        for name in needed:
            for dep in self.tasks[name].deps:
                dependents[dep].append(name)
        ready = [name for name, deps in waiting.items() if not deps]
        heapq.heapify(ready)
        order = []
        while ready:
            name = heapq.heappop(ready)
            order.append(name)
            for other in dependents[name]:
                waiting[other].discard(name)
                if not waiting[other]:
                    heapq.heappush(ready, other)
        return order

    def _closure(self, targets) -> set[str]:
        needed: set[str] = set()
        stack: list[tuple[str, str | None]] = [(t, None) for t in reversed(list(targets))]
        while stack:
            name, needed_by = stack.pop()
            if name not in self.tasks:
                raise UnknownTask(name, needed_by)
            if name in needed:
                continue
            needed.add(name)
            for dep in reversed(self.tasks[name].deps):
                stack.append((dep, name))
        return needed

    def _check_cycles(self, needed: set[str]) -> None:
        for start in sorted(needed):
            cycle = self._shortest_cycle(start)
            if cycle:
                raise CycleError(cycle)

    def _shortest_cycle(self, start: str) -> list[str] | None:
        """The shortest, then alphabetically smallest, dependency loop through start."""
        # distance from every task to `start` along dependency edges
        users: dict[str, list[str]] = {}
        for name, task in self.tasks.items():
            for dep in task.deps:
                users.setdefault(dep, []).append(name)
        dist = {start: 0}
        queue = deque([start])
        while queue:
            name = queue.popleft()
            for user in users.get(name, []):
                if user not in dist:
                    dist[user] = dist[name] + 1
                    queue.append(user)
        back = [d for d in self.tasks[start].deps if d in dist]
        if not back:
            return None
        length = 1 + min(dist[d] for d in back)
        cycle = [start]
        remaining = length - 1
        choices = back
        while True:
            name = min(d for d in choices if d in dist and dist[d] == remaining)
            cycle.append(name)
            if remaining == 0:
                return cycle
            remaining -= 1
            choices = self.tasks[name].deps
