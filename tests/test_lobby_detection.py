import io
import threading
import wave
from types import SimpleNamespace
from unittest.mock import Mock, patch

from droidops.lobby_detection import (
    Word,
    qualify,
    LobbyGuard,
    LobbyScan,
    CONFIRM_SECONDS,
    FAILURE_SECONDS,
)
from droidops.lobby_audio import render_alert, compose_alert, PHRASES
from droidops.grouped_watch_audio import RATE, SAMPLE_WIDTH

YES = LobbyScan(True, True)
NO = LobbyScan(False, True)


def word(text, x, y, confidence=95):
    return Word(text, confidence, (x - 0.025, y - 0.01, x + 0.025, y + 0.01))


def header(y=0.065):
    return [
        word(text, 0.25 + 0.07 * i, y)
        for i, text in enumerate(("SHOP", "LOCKER", "PASSES", "CREW", "QUESTS"))
    ]


def card(x=0.15, y=0.76, privacy="PUBLIC", title=True):
    words = [word(privacy, x, y), word("PLAY", x + 0.03, y + 0.09)]
    if title:
        words.extend((word("DROID", x + 0.025, y - 0.16), word("TYCOON", x + 0.025, y - 0.10)))
    return words


def test_text_fallback_layout_and_variants():
    assert qualify(header() + card()).recognised
    assert qualify(header(0.22) + card(0.75, 0.67, "PRIVATE", False)).recognised
    assert qualify(header()[:3] + card()).recognised
    assert qualify(header()[:3] + card(title=False), visual_logo=True).recognised
    assert not qualify(header()[:3] + card(title=False)).recognised
    assert not qualify(header()).recognised
    assert not qualify(card()).recognised
    assert not qualify(header() + [word("PLAY", 0.13, 0.8), word("PUBLIC", 0.7, 0.7)]).recognised
    assert not qualify(header() + [word("PLAY", 0.13, 0.7), word("PUBLIC", 0.13, 0.8)]).recognised
    assert not qualify([word(w.text, w.x, w.y, 30) for w in header()] + card()).recognised


def test_no_shutdown_if_armed_in_lobby_without_playing():
    guard = LobbyGuard()
    assert all(guard.observe(False, YES, float(t)) is None for t in range(120))
    assert not guard.fired


def test_confirm_then_cancellable_warning_then_fire_once():
    guard = LobbyGuard()
    guard.observe(True, NO, 0)
    assert all(guard.observe(False, YES, t) is None for t in range(1, 1 + CONFIRM_SECONDS))
    assert guard.observe(False, YES, 1 + CONFIRM_SECONDS) == "recognised"
    deadline = guard.deadline
    assert all(guard.observe(False, YES, t) is None for t in range(2 + CONFIRM_SECONDS, deadline))
    assert guard.observe(False, YES, deadline) == "shutdown"
    assert guard.observe(False, YES, deadline + 1) is None


def test_one_failure_per_missing_episode_never_shutdown():
    guard = LobbyGuard()
    guard.observe(True, NO, 0)
    for t in range(1, 1 + FAILURE_SECONDS):
        assert guard.observe(False, NO, t) is None
    assert guard.observe(False, NO, 1 + FAILURE_SECONDS) == "not_detected"
    assert all(guard.observe(False, NO, t) is None for t in range(2 + FAILURE_SECONDS, 150))
    assert guard.deadline is None and not guard.fired
    guard.observe(True, NO, 150)
    for t in range(151, 151 + FAILURE_SECONDS):
        assert guard.observe(False, LobbyScan(), t) is None
    assert guard.observe(False, LobbyScan(), 151 + FAILURE_SECONDS) == "not_detected"


def test_loss_or_stale_frames_cancel_positive_warning():
    for scan in (NO, LobbyScan()):
        guard = LobbyGuard()
        guard.observe(True, NO, 0)
        for t in range(1, 17):
            guard.observe(False, YES, t)
        assert guard.deadline is not None
        guard.observe(False, scan, 17)
        assert guard.deadline is None
        for t in range(18, 33):
            guard.observe(False, YES, t)
        assert guard.deadline is None
        assert guard.observe(False, YES, 33) == "recognised"
        guard.observe(False, YES, 100)
        assert guard.deadline is None
        assert not guard.fired


def test_voice_fallback_and_exact_chime_duration():
    assert PHRASES == {
        "recognised": "Lobby menu recognised, shutdown commencing.",
        "not_detected": "Lobby menu not detected.",
    }
    for event in PHRASES:
        with wave.open(io.BytesIO(render_alert(event)), "rb") as clip:
            assert clip.getframerate() == RATE and clip.getnframes() > 0
    with wave.open(io.BytesIO(compose_alert("not_detected")), "rb") as clip:
        assert clip.getnframes() == round(30.15 * RATE)
        assert clip.getsampwidth() == SAMPLE_WIDTH


def test_ui_lobby_shutdown_or_cancel_never_executes_actual_shutdown():
    from PySide6.QtWidgets import QApplication, QWidget
    from droidops import credit_dialog
    from droidops.credit_target import BalanceScan

    qt = QApplication.instance() or QApplication([])
    parent = QWidget()
    parent.stop = Mock()
    ui = credit_dialog.CreditDialog(parent)
    clock = SimpleNamespace(now=10)
    with (
        patch.object(credit_dialog, "request_shutdown") as shutdown,
        patch.object(credit_dialog, "time", SimpleNamespace(monotonic=lambda: clock.now)),
        patch.object(ui, "_queue_lobby_audio") as alert,
    ):
        ui.session = threading.Event()
        ui.show()
        ui.amount.setText("1.19")
        ui._toggle()

        def tick(scan):
            clock.now += 1
            ui._receive(ui.session, scan, clock.now, "")

        balance = BalanceScan(("1.00", "Qt"), "Live balance")
        lobby = BalanceScan(None, "Gold icon not found", lobby=YES)
        missing = BalanceScan(None, "Gold icon not found", lobby=NO)
        tick(balance)
        for _ in range(16):
            tick(lobby)
        alert.assert_called_once_with("recognised")
        assert ui.lobby.deadline
        tick(missing)
        assert ui.lobby.deadline is None
        shutdown.assert_not_called()
        for _ in range(61):
            tick(missing)
        alert.assert_called_with("not_detected")
        shutdown.assert_not_called()
        ui.cancel()
        for _ in range(20):
            tick(lobby)
        shutdown.assert_not_called()
        ui._toggle()
        tick(balance)
        for _ in range(76):
            tick(lobby)
        shutdown.assert_called_once()
        parent.stop.assert_called_once()
    ui.reject()
    parent.close()
    qt.processEvents()


def test_cancel_overlay_is_interactive_and_hides_on_cancel():
    from PySide6.QtWidgets import QApplication, QWidget
    from droidops.credit_dialog import CreditDialog
    from droidops.credit_target import BalanceScan
    from droidops.shutdown_overlay import overlay_position

    qt = QApplication.instance() or QApplication([])
    parent = QWidget()
    parent.stop = Mock()
    ui = CreditDialog(parent)
    clock = SimpleNamespace(now=100)
    bounds = (1920, 0, 3840, 1080)
    pos = overlay_position(bounds, (320, 140), ((0.50, 0.24, 0.8, 0.50),))
    assert 1920 <= pos[0] <= 3520 and 0 <= pos[1] <= 940
    with (
        patch("droidops.credit_dialog.request_shutdown") as shutdown,
        patch("droidops.credit_dialog.time", SimpleNamespace(monotonic=lambda: clock.now)),
        patch.object(ui, "_queue_lobby_audio"),
    ):
        ui.session = threading.Event()
        ui.show()
        ui.amount.setText("1.19")
        ui._toggle()
        # A private test doesn't try native Windows placement on headless CI.
        with patch("droidops.shutdown_overlay.os.name", "posix"):
            for _ in range(3):
                clock.now += 1
                ui._receive(
                    ui.session,
                    BalanceScan(("1.20", "Qt"), "Live balance", game_bounds=bounds),
                    clock.now,
                    "",
                )
            assert ui.shutdown_overlay.isVisible()
            assert ui.shutdown_overlay.cancel_button.isEnabled()
            ui.shutdown_overlay.cancel_button.click()
            assert ui.target is None
            assert not ui.shutdown_overlay.isVisible()
            shutdown.assert_not_called()
    ui.reject()
    parent.close()
    qt.processEvents()


def test_shutdown_overlay_centred_and_avoids_watch_crop():
    from droidops.shutdown_overlay import overlay_position, watch_protection
    from droidops.droid_alert import RelativeWatchArea

    bounds = (-2048, 0, 0, 1152)
    size = (320, 140)
    normal = watch_protection(bounds, RelativeWatchArea(0.71, 0.22, 0.97, 0.45))
    assert overlay_position(bounds, size, normal) == (-1184, 506)
    # A future user-defined watch crop in the centre must not be obscured.
    protected = watch_protection(bounds, RelativeWatchArea(0.40, 0.40, 0.60, 0.60), 20)
    x, y = overlay_position(bounds, size, protected)
    a, b, c, d = protected[0]
    l, t, r, bt = bounds[0] + 2048 * a, 1152 * b, bounds[0] + 2048 * c, 1152 * d
    assert x + size[0] <= l or x >= r or y + size[1] <= t or y >= bt
    assert overlay_position((0, 0, 1920, 1080), (320, 140)) == (800, 470)
