from io import BytesIO
from itertools import combinations_with_replacement
import threading
import wave

import pytest

from droidops.droid_catalog import ALERT_CHOICES
from droidops.grouped_watch_audio import RATE, compose_group_alert, group_fragments
from droidops.resources import asset_path


def test_all_two_pair_recordings_have_exact_repeated_phrase_and_chimes():
    with wave.open(str(asset_path("droid_watch_group/chime.wav")), "rb") as clip:
        chime = clip.readframes(clip.getnframes())
    assert len(chime) == RATE * 8
    cases = list(combinations_with_replacement(ALERT_CHOICES, 2))
    assert len(cases) == 1035
    for a, b in cases:
        ak, bk = (p.lower().replace(" ", "_") for p in (a, b))
        assert group_fragments((a, b)) == (
            ["number_two", ak + "_plural", "detected"]
            if a == b
            else [ak + "_singular", "and", bk + "_singular", "detected"]
        )
        with wave.open(BytesIO(compose_group_alert((a, b), asset_path)), "rb") as f:
            assert (f.getnchannels(), f.getsampwidth(), f.getframerate()) == (1, 2, RATE)
            raw = f.readframes(f.getnframes())
        halves = raw[: -round(RATE * 0.05) * 2]
        mid = len(halves) // 2
        assert halves[:mid] == halves[mid:]
        assert halves[:mid].endswith(chime + bytes(round(RATE * 0.1) * 2))


@pytest.fixture
def watch(tmp_path):
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication
    from droidops.droid_alert import DroidAlert

    app = QApplication.instance() or QApplication([])
    settings = QSettings(str(tmp_path / "alert.ini"), QSettings.Format.IniFormat)
    obj = DroidAlert(None, settings, lambda: None, lambda _window: False, asset_path)
    yield obj
    obj.shutdown()
    app.processEvents()


@pytest.mark.parametrize(
    "pairs", [("Kyber Mythic", "Stellar Legendary"), ("Kyber Mythic",) * 3, ("Kyber Mythic",) * 4]
)
def test_grouped_detector_queues_single_complete_group_and_history(watch, monkeypatch, pairs):
    from droidops.alert_audio import audio

    queued = []
    monkeypatch.setattr(audio(), "enqueue", lambda *args, **kwargs: queued.append(args))
    token = threading.Event()
    watch.cancel = token
    watch.enabled_pairs = set(pairs)
    for pair in pairs:
        watch.on_match(token, pair)
    assert queued == []
    watch.flush_alert_group()
    assert len(queued) == 1
    assert queued[0][0] == ("watch-group", pairs)
    assert queued[0][1][:4] == b"RIFF"
    assert [entry.droid for entry in watch.session_history.entries()] == list(pairs)


def test_disabled_pending_droid_not_announced(watch, monkeypatch):
    token = threading.Event()
    watch.cancel = token
    watch.enabled_pairs = {"Kyber Mythic", "Stellar Legendary"}
    played = []
    monkeypatch.setattr(watch, "queue_alert", lambda pair: played.append(pair))
    watch.on_match(token, "Kyber Mythic")
    watch.on_match(token, "Stellar Legendary")
    watch.set_pair_enabled("Kyber Mythic", False)
    watch.flush_alert_group()
    assert played == ["Stellar Legendary"]


def test_test_group_preview_does_not_enter_history(watch, monkeypatch):
    calls = []
    monkeypatch.setattr(watch, "queue_group_alert", lambda pairs, test: calls.append((pairs, test)))
    watch.enabled_pairs = {"Kyber Mythic", "Stellar Legendary"}
    watch.test_group_alert()
    watch.enabled_pairs = {"Kyber Mythic"}
    watch.test_group_alert()
    assert calls == [
        (("Kyber Mythic", "Stellar Legendary"), True),
        (("Kyber Mythic", "Kyber Mythic"), True),
    ]
    assert not watch.session_history.entries()


def test_public_droid_watch_has_normal_test_and_no_group_test_button(watch, monkeypatch):
    from PySide6.QtWidgets import QDialog, QPushButton

    observed = []

    def inspect_dialog(dialog):
        observed.extend(button.text() for button in dialog.findChildren(QPushButton))
        return QDialog.DialogCode.Rejected

    monkeypatch.setattr(QDialog, "exec", inspect_dialog)
    watch.configure()
    assert "Test Alert" in observed
    assert "ALERT HISTORY" in observed
    assert "TEST GROUPED ALERT" not in observed
