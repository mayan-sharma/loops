class TaskError(Exception):
    """Base class for taskrun errors that the CLI reports as `error: ...`."""


class SpecError(TaskError):
    """A tasks file that cannot be loaded."""
