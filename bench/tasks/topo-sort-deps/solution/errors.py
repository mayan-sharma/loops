class TaskError(Exception):
    """Base class for taskrun errors that the CLI reports as `error: ...`."""


class SpecError(TaskError):
    """A tasks file that cannot be loaded."""


class UnknownTask(TaskError):
    """A target or dependency that is not defined in the spec."""

    def __init__(self, name: str, needed_by: str | None = None) -> None:
        self.name = name
        self.needed_by = needed_by
        message = f"unknown task {name!r}"
        if needed_by is not None:
            message += f" (needed by {needed_by!r})"
        super().__init__(message)


class CycleError(TaskError):
    """Tasks that depend on each other in a loop."""

    def __init__(self, cycle: list[str]) -> None:
        self.cycle = list(cycle)
        super().__init__("cycle: " + " -> ".join(self.cycle))
