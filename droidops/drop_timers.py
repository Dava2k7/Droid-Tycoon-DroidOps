"""UTC drop schedules. This module does not access game data or input."""

from datetime import datetime, timezone
import re

DEFAULT_MINUTES = {"Mythic": (55,), "Kyber": (15,), "Stellar": (5, 35)}
DEFAULT_ADVANCE_SECONDS = 2


def parse_minutes(value):
    """Accept a comma-separated list of minute marks in one UTC hour."""
    parts = value.strip().split(",")
    if not all(re.fullmatch(r"[0-9]{1,2}", part.strip()) for part in parts):
        raise ValueError("Enter minute marks from 00 to 59, separated by commas.")
    minutes = tuple(sorted({int(part) for part in parts}))
    if any(minute > 59 for minute in minutes):
        raise ValueError("Minute marks must be from 00 to 59.")
    return minutes


def format_minutes(minutes):
    return ", ".join(f"{minute:02d}" for minute in minutes)


def remaining_seconds(minutes, now=None, advance_seconds=0):
    """Return seconds until the next mark. Positive adjustment reaches zero earlier."""
    if now is None:
        now = datetime.now(timezone.utc)
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("Use a timezone-aware clock.")
    utc = now.astimezone(timezone.utc)
    second = (utc.minute * 60 + utc.second + advance_seconds) % 3600
    return min((minute * 60 - second) % 3600 for minute in minutes)


def countdown_text(seconds):
    minute, second = divmod(seconds, 60)
    return f"{minute:02d}:{second:02d}"


def position(bounds, size, horizontal, vertical):
    """Physical pixel coordinates, with percentages relative to the game client."""
    left, top, right, bottom = bounds
    width, height = right - left, bottom - top
    w, h = size
    x = left + round(width * (0.5 + horizontal / 100) - w / 2)
    y = top + round(height * vertical / 100)
    return max(left, min(right - w, x)), max(top, min(bottom - h, y))
