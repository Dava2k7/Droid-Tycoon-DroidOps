"""Offline locale selection shared by the interface, alerts and recognisers."""

from __future__ import annotations

LANGUAGES = {
    "en": "English",
    "es": "Español",
    "fr": "Français",
    "de": "Deutsch",
    "pt-BR": "Português (Brasil)",
    "it": "Italiano",
}
TESSERACT_CODES = {"en": "eng", "es": "spa", "fr": "fra", "de": "deu", "pt-BR": "por", "it": "ita"}
_current = "en"


def normalize_language(value):
    """Return a supported language, defaulting safely to English."""
    value = str(value or "").replace("_", "-").lower()
    aliases = {key.lower(): key for key in LANGUAGES}
    aliases.update(
        {
            "en-gb": "en",
            "en-us": "en",
            "es-es": "es",
            "es-mx": "es",
            "fr-fr": "fr",
            "de-de": "de",
            "it-it": "it",
            "pt": "pt-BR",
            "pt-pt": "pt-BR",
        }
    )
    return aliases.get(value, "en")


def set_language(value):
    global _current
    _current = normalize_language(value)
    return _current


def current_language():
    return _current


def tess_code(language=None):
    return TESSERACT_CODES[normalize_language(language or current_language())]
