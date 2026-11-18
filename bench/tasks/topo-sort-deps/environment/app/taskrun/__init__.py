"""A small JSON-configured task runner."""

from .errors import SpecError, TaskError
from .spec import Spec, Task

__all__ = ["Spec", "SpecError", "Task", "TaskError"]
