"""Compose offline Droid Watch announcements from prerecorded voice clips.

No synthesis engine, network requests or game inputs are involved at runtime.
"""

from collections import Counter
from io import BytesIO
from pathlib import Path
import wave

from .droid_catalog import ALERT_CHOICES
from .locale import current_language, normalize_language
from .local_voice import fallback_warning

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


def localized_group_fragments(pairs):
    """Translated nouns and counts, with grammatical group agreement.

    Exact counts below 100 have a dedicated natural recording. If more than
    99 matching droids arrive in one two-second group, speak the count digit
    by digit in the selected language rather than dropping an identity.
    """
    pairs = tuple(pairs)
    if not pairs or any(pair not in ALERT_CHOICES for pair in pairs):
        raise ValueError("Unsupported or empty droid alert group")
    counts = list(Counter(pairs).items())
    fragments = []
    for index, (pair, count) in enumerate(counts):
        if index:
            fragments.append("and" if index == len(counts) - 1 else "pause")
        if count > 1:
            if count < 100:
                fragments.append(f"number_{count}")
            else:
                fragments.extend(f"number_{digit}" for digit in str(count))
        suffix = "singular" if count == 1 else "plural"
        fragments.append(f"{pair.lower().replace(' ', '_')}_{suffix}")
    fragments.append("detected_singular" if len(pairs) == 1 else "detected_plural")
    return fragments


def _phrase_pcm(fragments, source):
    chunks = []
    for fragment in fragments:
        if fragment == "pause":
            chunks.append(_silence(0.14))
        else:
            chunks.append(_read_pcm(source(fragment)))
            chunks.append(_silence(0.045))
    return b"".join(chunks)


def compose_group_alert(pairs, resource, language=None):
    """Return complete WAV bytes with the two original four-second chimes."""
    pairs = tuple(pairs)
    language = normalize_language(language or current_language())
    if language != "en":
        try:
            phrase = _phrase_pcm(
                localized_group_fragments(pairs),
                lambda fragment: resource(f"voices/{language}/{fragment}.wav"),
            )
        except (OSError, ValueError, EOFError):
            # An incomplete/corrupt language pack must never suppress an alarm.
            fallback_warning(language, "grouped Droid Watch")
            phrase = _phrase_pcm(
                group_fragments(pairs), lambda fragment: resource(f"{ASSET_DIR}/{fragment}.wav")
            )
    else:
        phrase = _phrase_pcm(
            group_fragments(pairs), lambda fragment: resource(f"{ASSET_DIR}/{fragment}.wav")
        )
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
