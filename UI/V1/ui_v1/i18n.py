"""Small JSON-backed localization layer for the V1 desktop UI."""
from __future__ import annotations

import json
from pathlib import Path

_TRANSLATIONS: dict[str, str] = {}
_LANGUAGE = "en"
_TRANSLATION_DIR = Path(__file__).with_name("translations")
_LANGUAGE_NAMES = {"en": "English", "ja": "日本語"}


def available_languages() -> list[str]:
    codes = {p.stem for p in _TRANSLATION_DIR.glob("*.json")}
    return sorted(codes | {"en"})


def language_name(code: str) -> str:
    return _LANGUAGE_NAMES.get(code, code)


def set_language(code: str) -> None:
    global _LANGUAGE, _TRANSLATIONS
    _LANGUAGE = code
    path = _TRANSLATION_DIR / f"{code}.json"
    if not path.exists():
        _TRANSLATIONS = {}
        return
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        _TRANSLATIONS = data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        _TRANSLATIONS = {}


def tr(message: str) -> str:
    return _TRANSLATIONS.get(message, message)
