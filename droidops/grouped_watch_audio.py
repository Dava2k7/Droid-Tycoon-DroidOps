"""Compose offline Droid Watch announcements from prerecorded Courtney clips.

No synthesis engine, network requests or game inputs are involved at runtime.
"""

from collections import Counter
from io import BytesIO
from pathlib import Path
import wave

from .droid_catalog import ALERT_CHOICES

GROUP_WINDOW_MS = 2000
RATE = 24000
CHANNELS = 1
SAMPLE_WIDTH = 2
ASSET_DIR = "droid_watch_group"
ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "zero ten twenty thirty forty fifty sixty seventy eighty ninety".split()


def number_words(n):
    """British English, with composable number recordings."""
    if n < 0:
        raise ValueError("Negative droid count")
    if n < 20:
        return [ONES[n]]
    if n < 100:
        quotient, rest = divmod(n, 10)
        return [TENS[quotient]] + (number_words(rest) if rest else [])
    if n < 1000:
        quotient, rest = divmod(n, 100)
        return number_words(quotient) + ["hundred"] + (["and"] + number_words(rest) if rest else [])
    if n < 1_000_000:
        quotient, rest = divmod(n, 1000)
        return (
            number_words(quotient)
            + ["thousand"]
            + ((["and"] if rest < 100 else []) + number_words(rest) if rest else [])
        )
    quotient, rest = divmod(n, 1_000_000)
    return (
        number_words(quotient)
        + ["million"]
        + ((["and"] if rest < 100 else []) + number_words(rest) if rest else [])
    )


def group_fragments(pairs):
    """One ordered announcement; Count repeated exact variants together."""
    pairs = tuple(pairs)
    if not pairs or any(pair not in ALERT_CHOICES for pair in pairs):
        raise ValueError("Unsupported or empty droid alert group")
    counts = list(Counter(pairs).items())
    fragments = []
    for index, (pair, count) in enumerate(counts):
        if index:
            fragments.append("and" if index == len(counts) - 1 else "pause")
        if count > 1:
            fragments.extend(
                "and" if word == "and" else f"number_{word}" for word in number_words(count)
            )
        suffix = "singular" if count == 1 else "plural"
        fragments.append(f"{pair.lower().replace(' ', '_')}_{suffix}")
    fragments.append("detected")
    return fragments


def _read_pcm(path):
    try:
        with wave.open(str(path), "rb") as clip:
            if (clip.getnchannels(), clip.getsampwidth(), clip.getframerate()) != (
                CHANNELS,
                SAMPLE_WIDTH,
                RATE,
            ) or clip.getcomptype() != "NONE":
                raise ValueError(f"Invalid alert recording: {Path(path).name}")
            return clip.readframes(clip.getnframes())
    except wave.Error as exc:
        raise ValueError(f"Unreadable alert recording: {Path(path).name}") from exc


def _silence(seconds):
    return b"\0" * (round(seconds * RATE) * SAMPLE_WIDTH)


def compose_group_alert(pairs, resource):
    """Return the waveform as WAV bytes, with exactly two four-second chimes."""
    chunks = []
    for fragment in group_fragments(pairs):
        if fragment == "pause":
            chunks.append(_silence(0.14))
        else:
            chunks.append(_read_pcm(resource(f"{ASSET_DIR}/{fragment}.wav")))
            chunks.append(_silence(0.045))
    phrase = b"".join(chunks)
    chime = _read_pcm(resource(f"{ASSET_DIR}/chime.wav"))
    if len(chime) != 4 * RATE * SAMPLE_WIDTH:
        raise ValueError("Grouped alert chime is not four seconds")
    data = phrase + _silence(0.10) + chime + _silence(0.10)
    # Two identical full voice runs, two original four-second chimes, stop.
    stream = BytesIO()
    with wave.open(stream, "wb") as clip:
        clip.setparams((CHANNELS, SAMPLE_WIDTH, RATE, 0, "NONE", "not compressed"))
        clip.writeframes(data + data + _silence(0.05))
    return stream.getvalue()
