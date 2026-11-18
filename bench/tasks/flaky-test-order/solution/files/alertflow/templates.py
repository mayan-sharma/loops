"""Localised notification templates.

Templates are ``str.format`` strings filled from the event's attrs plus ``severity`` and
``message``. Compiling a template (picking the locale's text and checking it) is cached.
"""

from __future__ import annotations

import string

from .events import Event

TEMPLATES: dict[str, dict[str, str]] = {
    "disk_full": {
        "en": "Disk full on {host}: {usage}% used",
        "de": "Festplatte voll auf {host}: {usage} % belegt",
        "fr": "Disque plein sur {host} : {usage} % utilisé",
    },
    "service_down": {
        "en": "{service} is down ({severity})",
        "de": "{service} ist ausgefallen ({severity})",
        "fr": "{service} est en panne ({severity})",
    },
    "generic": {
        "en": "[{severity}] {message}",
        "de": "[{severity}] {message}",
        "fr": "[{severity}] {message}",
    },
}

DEFAULT_LOCALE = "en"


class TemplateError(KeyError):
    pass


_compiled: dict[tuple[str, str], tuple[str, frozenset[str]]] = {}


def _compile(name: str, locale: str) -> tuple[str, frozenset[str]]:
    key = (name, locale)
    if key in _compiled:
        return _compiled[key]
    try:
        variants = TEMPLATES[name]
    except KeyError:
        raise TemplateError(f"unknown template {name!r}") from None
    text = variants.get(locale, variants[DEFAULT_LOCALE])
    fields = frozenset(f for _, f, _, _ in string.Formatter().parse(text) if f)
    _compiled[key] = (text, fields)
    return _compiled[key]


def render(name: str, event: Event, locale: str = DEFAULT_LOCALE) -> str:
    """Render template ``name`` for ``event`` in ``locale`` (falls back to English)."""
    text, fields = _compile(name, locale)
    values = {"severity": event.severity, "message": event.message, **event.attrs}
    missing = sorted(fields - values.keys())
    if missing:
        raise TemplateError(f"template {name!r} needs {', '.join(missing)}")
    return text.format(**values)
