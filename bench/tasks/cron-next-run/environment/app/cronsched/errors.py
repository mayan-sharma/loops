"""Exceptions raised by cronsched."""


class CronError(Exception):
    """Base class for every cronsched error."""


class CronSyntaxError(CronError, ValueError):
    """The text is not a valid cron expression."""


class ScheduleError(CronError):
    """No run time could be found for an expression."""
