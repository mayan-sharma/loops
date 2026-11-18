"""Alert severities, ordered from least to most urgent."""

LEVELS = ("debug", "info", "warning", "error", "critical")


def rank(severity: str) -> int:
    """Position of ``severity`` in LEVELS (raises ValueError for unknown names)."""
    try:
        return LEVELS.index(severity)
    except ValueError:
        raise ValueError(f"unknown severity {severity!r}") from None


def at_least(severity: str, threshold: str) -> bool:
    return rank(severity) >= rank(threshold)
