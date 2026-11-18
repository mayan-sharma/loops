"""Message catalogs: ``shelfmate/locales/<lang>.json`` map message ids to texts.

A text uses ``{name}`` placeholders (``str.format`` fields). A plural message maps
``"one"`` and ``"other"`` to texts; ``"one"`` is used when the count is exactly 1. A
message missing from a catalog falls back to the English catalog.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Mapping

LOCALES_DIR = Path(__file__).resolve().parent / "locales"
SUPPORTED_LANGUAGES = ("en", "de")
DEFAULT_LANGUAGE = "en"
LANG_ENV = "SHELFMATE_LANG"


class UnsupportedLanguage(Exception):
    def __init__(self, lang: str):
        super().__init__(
            f"unsupported language '{lang}' (choose from {', '.join(SUPPORTED_LANGUAGES)})")
        self.lang = lang


def resolve_language(arg: str | None, environ: Mapping[str, str]) -> str:
    """``--lang`` wins over ``$SHELFMATE_LANG``, which wins over English."""
    lang = arg if arg is not None else (environ.get(LANG_ENV) or DEFAULT_LANGUAGE)
    if lang not in SUPPORTED_LANGUAGES:
        raise UnsupportedLanguage(lang)
    return lang


@lru_cache(maxsize=None)
def load_catalog(lang: str) -> dict:
    path = LOCALES_DIR / f"{lang}.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


class Translator:
    def __init__(self, lang: str = DEFAULT_LANGUAGE):
        self.lang = lang

    def _entry(self, msg_id: str):
        catalog = load_catalog(self.lang)
        if msg_id in catalog:
            return catalog[msg_id]
        return load_catalog(DEFAULT_LANGUAGE)[msg_id]

    def __call__(self, msg_id: str, **params) -> str:
        return self._entry(msg_id).format(**params)

    def plural(self, msg_id: str, count: int, **params) -> str:
        forms = self._entry(msg_id)
        form = forms["one"] if count == 1 else forms["other"]
        return form.format(count=count, **params)

    def error(self, exc: Exception) -> str:
        """The message of a :class:`~shelfmate.errors.ShelfmateError`, translated if it has an id."""
        msg_id = getattr(exc, "msg_id", None)
        if msg_id is None:
            return str(exc)
        return self(msg_id, **exc.params)


ENGLISH = Translator(DEFAULT_LANGUAGE)
