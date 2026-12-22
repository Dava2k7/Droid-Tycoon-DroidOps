"""UTC drop schedules. This module does not access game data or input."""

from datetime import datetime, timedelta, timezone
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


def drop_occurrence(minutes, now, advance_seconds=0):
    """Identify the actual countdown zero by UTC second, including adjustment."""
    seconds = remaining_seconds(minutes, now, advance_seconds)
    target = now.astimezone(timezone.utc).replace(microsecond=0) + timedelta(seconds=seconds)
    return seconds, target


class DropReminderGate:
    """One alert per scheduled occurrence, even with repeated ticks or clock rollback."""

    def __init__(self):
        self.announced = {}

    def due(self, schedule, selected, now, advance_seconds=0):
        for name, minutes in schedule.items():
            if name not in selected:
                continue
            seconds, target = drop_occurrence(minutes, now, advance_seconds)
            # Deduplicate the actual UTC schedule, even if the offset changes.
            occurrence = target + timedelta(seconds=advance_seconds)
            # Allow a short missed UI tick, not a stale alert after sleep.
            if 57 <= seconds <= 60 and occurrence > self.announced.get(
                name, datetime.min.replace(tzinfo=timezone.utc)
            ):
                self.announced[name] = occurrence
                yield name, target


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
