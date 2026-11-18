"""Parsing of a single cron field ("*/15", "1,15", "9-17", ...) into a set of values."""

from dataclasses import dataclass

from .errors import CronSyntaxError


@dataclass(frozen=True)
class FieldSpec:
    name: str
    low: int
    high: int


MINUTE = FieldSpec("minute", 0, 59)
HOUR = FieldSpec("hour", 0, 23)
DAY_OF_MONTH = FieldSpec("day-of-month", 1, 31)
MONTH = FieldSpec("month", 1, 12)
DAY_OF_WEEK = FieldSpec("day-of-week", 0, 7)  # 0 and 7 are both Sunday

FIELDS = (MINUTE, HOUR, DAY_OF_MONTH, MONTH, DAY_OF_WEEK)


def _number(text: str, spec: FieldSpec) -> int:
    if not text.isdigit():
        raise CronSyntaxError(f"invalid {spec.name} value {text!r}")
    value = int(text)
    if not spec.low <= value <= spec.high:
        raise CronSyntaxError(
            f"{spec.name} value {value} out of range {spec.low}-{spec.high}"
        )
    return value


def _step(text: str, spec: FieldSpec) -> int:
    if not text.isdigit() or int(text) == 0:
        raise CronSyntaxError(f"invalid {spec.name} step {text!r}")
    return int(text)


def _expand_item(item: str, spec: FieldSpec) -> set[int]:
    if not item:
        raise CronSyntaxError(f"empty item in {spec.name} field")

    base, slash, step_text = item.partition("/")
    step = _step(step_text, spec) if slash else None

    if base == "*":
        return set(range(spec.low, spec.high + 1, step or 1))

    if "-" in base:
        start_text, _, end_text = base.partition("-")
        start = _number(start_text, spec)
        end = _number(end_text, spec)
        if start > end:
            raise CronSyntaxError(f"{spec.name} range {base!r} runs backwards")
        if step is None:
            return set(range(start, end + 1))
        return set(range(start, end + 1, step))

    if step is not None:
        raise CronSyntaxError(f"a step needs '*' or a range in the {spec.name} field: {item!r}")
    return {_number(base, spec)}


def parse_field(text: str, spec: FieldSpec) -> frozenset[int]:
    """Expand one field of a cron expression into the set of values it allows."""
    values: set[int] = set()
    for item in text.split(","):
        values |= _expand_item(item, spec)
    if spec is DAY_OF_WEEK and 7 in values:
        values.discard(7)
        values.add(0)
    return frozenset(values)
