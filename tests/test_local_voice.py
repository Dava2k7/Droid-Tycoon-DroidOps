"""Portable validation of offline multilingual alert assets and routing."""

from io import BytesIO
from itertools import combinations_with_replacement
import json
import struct
import wave

import pytest

from droidops.droid_catalog import ALERT_CHOICES
from droidops.grouped_watch_audio import (
    RATE,
    _read_pcm,
    _silence,
    compose_group_alert,
    localized_group_fragments,
)
from droidops.locale import LANGUAGES, current_language, set_language
from droidops.local_voice import FILES, resolve_source, voice_asset
from droidops.lobby_audio import render_alert
from droidops.resources import asset_path

LOCALES = [lang for lang in LANGUAGES if lang != "en"]


@pytest.fixture(autouse=True)
def restore_language():
    old = current_language()
    set_language("en")
    yield
    set_language(old)


def pcm(blob):
    with wave.open(BytesIO(blob), "rb") as clip:
        assert (clip.getnchannels(), clip.getsampwidth(), clip.getframerate()) == (1, 2, RATE)
        return clip.readframes(clip.getnframes())


@pytest.mark.parametrize("language", LOCALES)
def test_all_recordings_valid_and_non_silent(language):
    folder = asset_path(f"voices/{language}")
    manifest = json.loads((folder / "phrases.json").read_text(encoding="utf-8"))
    expected = {"and", "detected_singular", "detected_plural"}
    expected.update(p[:-4] for p in FILES)
    expected.update(f"number_{i}" for i in range(100))
    for pair in ALERT_CHOICES:
        key = pair.lower().replace(" ", "_")
        expected.update((key + "_singular", key + "_plural"))
    assert len(expected) == 201
    assert manifest.keys() == expected
    assert {p.stem for p in folder.glob("*.wav")} == expected
    for key in expected:
        raw = _read_pcm(folder / (key + ".wav"))
        peak = max(abs(x[0]) for x in struct.iter_unpack("<h", raw))
        assert len(raw) > RATE * 0.1 * 2, (language, key)
        assert 1000 < peak < 32768, (language, key, peak)


@pytest.mark.parametrize("language", LOCALES)
def test_every_single_alert_same_two_original_chimes_and_repeated_phrase(language):
    set_language(language)
    chime = _read_pcm(asset_path("droid_watch_group/chime.wav"))
    for pair in ALERT_CHOICES:
        legacy_path = asset_path(f"droid_alerts/{pair.lower().replace(' ', '_')}.wav")
        raw = pcm(resolve_source(("watch", pair), legacy_path))
        without_tail = raw[: -len(_silence(0.05))]
        middle = len(without_tail) // 2
        assert without_tail[:middle] == without_tail[middle:]
        assert without_tail[:middle].endswith(chime + _silence(0.10))
        key = pair.lower().replace(" ", "_") + "_singular.wav"
        assert raw.startswith(_read_pcm(asset_path(f"voices/{language}/{key}")))


@pytest.mark.parametrize("language", LOCALES)
def test_combinations_and_counts(language):
    set_language(language)
    chime = _read_pcm(asset_path("droid_watch_group/chime.wav"))
    for a, b in combinations_with_replacement(ALERT_CHOICES, 2):
        ak, bk = a.lower().replace(" ", "_"), b.lower().replace(" ", "_")
        assert localized_group_fragments((a, b)) == (
            ["number_2", ak + "_plural", "detected_plural"]
            if a == b
            else [ak + "_singular", "and", bk + "_singular", "detected_plural"]
        )
    for pairs in [
        ("Kyber Mythic", "Stellar Legendary"),
        ("Kyber Mythic",) * 3,
        ("Kyber Mythic",) * 4,
        ("Scourge Epic",) * 99,
        ("Scourge Epic",) * 100,
        ("Kyber Mythic", "Stellar Legendary", "Kyber Mythic", "Scourge Epic"),
    ]:
        raw = pcm(compose_group_alert(pairs, asset_path))
        without_tail = raw[: -len(_silence(0.05))]
        middle = len(without_tail) // 2
        assert without_tail[:middle] == without_tail[middle:]
        assert without_tail[:middle].endswith(chime + _silence(0.10))
    assert localized_group_fragments(("Kyber Mythic",) * 3) == [
        "number_3",
        "kyber_mythic_plural",
        "detected_plural",
    ]
    assert localized_group_fragments(("Kyber Mythic",) * 4) == [
        "number_4",
        "kyber_mythic_plural",
        "detected_plural",
    ]


@pytest.mark.parametrize("language", LOCALES)
def test_timer_preview_lobby_and_visibility_routes(language):
    set_language(language)
    for filename in FILES:
        original = (
            asset_path(filename)
            if filename not in ("world_mission.wav", "rebirth.wav")
            else filename
        )
        # Both reminders and modal test buttons use the same queue resolver.
        assert resolve_source("preview", original) == asset_path(f"voices/{language}/{filename}")
    assert resolve_source("credit", None) is None
    assert resolve_source("group", b"RIFF") == b"RIFF"

    project = asset_path("").parent
    original_rebirth = _read_pcm(project / "rebirth.wav")
    localized_rebirth = _read_pcm(asset_path(f"voices/{language}/rebirth.wav"))
    orig_chime = original_rebirth[: round(1.7975 * RATE) * 2]
    assert localized_rebirth.startswith(orig_chime)
    localized_mission = _read_pcm(asset_path(f"voices/{language}/world_mission.wav"))
    assert orig_chime in localized_mission
    for event in ["recognised", "not_detected"]:
        voice = _read_pcm(asset_path(f"voices/{language}/lobby_{event}.wav"))
        speech = pcm(render_alert(event))
        assert speech.startswith(voice)
        if event == "recognised":
            assert speech == voice
        else:
            chime = _read_pcm(asset_path("droid_watch_group/chime.wav"))
            tail = speech[len(voice) + len(_silence(0.15)) :]
            assert len(tail) == 30 * RATE * 2
            assert tail == (chime * 8)[: len(tail)]


def test_english_and_incomplete_language_safe_fallback(tmp_path):
    source = asset_path("droid_alerts/kyber_mythic.wav")
    assert resolve_source(("watch", "Kyber Mythic"), source) == source
    assert resolve_source("preview", "rebirth.wav") == "rebirth.wav"
    english = compose_group_alert(["Kyber Mythic"], asset_path, language="en")

    def resource(name):
        return tmp_path / name if name.startswith("voices/") else asset_path(name)

    set_language("es")
    assert voice_asset("rebirth.wav", resource=resource) is None
    assert compose_group_alert(["Kyber Mythic"], resource) == english


def test_corrupt_voice_asset_falls_back(tmp_path):
    p = tmp_path / "voices" / "de" / "rebirth.wav"
    p.parent.mkdir(parents=True)
    p.write_bytes(b"not a wav")
    assert voice_asset("rebirth.wav", resource=lambda name: tmp_path / name, language="de") is None
