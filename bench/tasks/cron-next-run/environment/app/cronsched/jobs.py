"""Jobs and a crontab-style scheduler built on cron expressions."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

from .errors import CronSyntaxError
from .expression import MACROS, CronExpression
from .schedule import next_run


@dataclass
class Job:
    name: str
    schedule: CronExpression
    command: str
    enabled: bool = True

    @classmethod
    def create(cls, name: str, expression: str, command: str, enabled: bool = True) -> Job:
        return cls(name, CronExpression.parse(expression), command, enabled)

    def next_run(self, after: dt.datetime) -> dt.datetime:
        return next_run(self.schedule, after)

    def is_due(self, moment: dt.datetime) -> bool:
        return self.enabled and self.schedule.matches(moment)


@dataclass
class Scheduler:
    jobs: dict[str, Job] = field(default_factory=dict)

    def add(self, job: Job) -> None:
        if job.name in self.jobs:
            raise ValueError(f"duplicate job name {job.name!r}")
        self.jobs[job.name] = job

    def remove(self, name: str) -> Job:
        return self.jobs.pop(name)

    def due(self, moment: dt.datetime) -> list[Job]:
        """Enabled jobs that fire at ``moment``, by name."""
        return sorted((j for j in self.jobs.values() if j.is_due(moment)), key=lambda j: j.name)

    def upcoming(self, after: dt.datetime, limit: int = 10) -> list[tuple[dt.datetime, Job]]:
        """The next run of every enabled job after ``after``, soonest first."""
        runs = [(job.next_run(after), job) for job in self.jobs.values() if job.enabled]
        runs.sort(key=lambda pair: (pair[0], pair[1].name))
        return runs[:limit]

    @classmethod
    def from_crontab(cls, text: str) -> Scheduler:
        """Build a scheduler from crontab-like lines.

        Each non-blank, non-comment line is ``<schedule> <command>``, where the schedule
        is five fields or a macro. Jobs are named ``line<N>`` after their line number.
        """
        scheduler = cls()
        for number, raw in enumerate(text.splitlines(), start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split(None, 1 if line.startswith("@") else 5)
            fields_needed = 1 if line.startswith("@") else 5
            if len(parts) <= fields_needed:
                raise CronSyntaxError(f"line {number}: missing command")
            expression = " ".join(parts[:fields_needed])
            if line.startswith("@") and expression.lower() not in MACROS:
                raise CronSyntaxError(f"line {number}: unknown macro {expression!r}")
            try:
                job = Job.create(f"line{number}", expression, parts[fields_needed])
            except CronSyntaxError as exc:
                raise CronSyntaxError(f"line {number}: {exc}") from None
            scheduler.add(job)
        return scheduler
