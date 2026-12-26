"""Resolve bundled offline localized alert clips without changing alert keys.

The English recordings remain authoritative; missing localized assets gracefully
fall back to them, with a warning in the diagnostic log. Nothing is synthesized
or downloaded during gameplay.
"""

from __future__ import annotations

import logging
from pathlib import Path
import wave

from .locale import current_language, normalize_language
from .resources import asset_path

FILES = frozenset(
    {
        "watch_area_unseen.wav",
        "drop_reminder_kyber.wav",
        "drop_reminder_mythic.wav",
        "drop_reminder_stellar.wav",
        "world_mission.wav",
        "rebirth.wav",
        "lobby_recognised.wav",
        "lobby_not_detected.wav",
    }
)
_warned = set()


def fallback_warning(language, filename):
    key = (language, filename)
    if key not in _warned:
        _warned.add(key)
        logging.getLogger("droid_watch").warning(
            "Localized alert %s/%s unavailable; using English recording", language, filename
        )


def voice_asset(filename, resource=asset_path, language=None):
    """A localized voice file, or None to retain the original English source."""
    language = normalize_language(language or current_language())
    if language == "en":
        return None
    path = Path(resource(f"voices/{language}/{filename}"))
    try:
        with wave.open(str(path), "rb") as clip:
            if (
                clip.getnchannels(),
                clip.getsampwidth(),
                clip.getframerate(),
                clip.getcomptype(),
            ) != (1, 2, 24000, "NONE") or clip.getnframes() <= 0:
                raise ValueError("Invalid localized voice recording")
    except (OSError, ValueError, EOFError, wave.Error):
        fallback_warning(language, filename)
        return None
    return path


def resolve_source(key, source, language=None):
    """Translate the existing alert queue source, preserving original fallback."""
    language = normalize_language(language or current_language())
    if language == "en" or source is None or isinstance(source, bytes):
        return source
    if isinstance(key, tuple) and len(key) == 2 and key[0] == "watch":
        # Single and grouped alerts use the same localized grammar and exact
        # chime. English keeps its existing prerecorded complete single alarm.
        from .grouped_watch_audio import compose_group_alert

        try:
            return compose_group_alert((key[1],), asset_path, language=language)
        except (OSError, ValueError, EOFError):
            fallback_warning(language, str(key[1]))
            return source
    filename = Path(source).name
    if filename in FILES:
        return voice_asset(filename, language=language) or source
    return source
