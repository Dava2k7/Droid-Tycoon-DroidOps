from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock
import wave

from droidops.drop_timers import DEFAULT_MINUTES, DropReminderGate, drop_occurrence
from droidops.resources import asset_path


def at(h, m, s):
    return datetime(2026, 12, 22, h, m, s, tzinfo=timezone.utc)


def test_one_minute_each_selected_and_no_repeats():
    gate = DropReminderGate()
    names = set(DEFAULT_MINUTES)
    for name, t in [
        ("Stellar", at(21, 4, 0)),
        ("Kyber", at(21, 14, 0)),
        ("Stellar", at(21, 34, 0)),
        ("Mythic", at(21, 54, 0)),
        ("Stellar", at(22, 4, 0)),
    ]:
        assert list(gate.due(DEFAULT_MINUTES, names, t)) == [(name, t + timedelta(minutes=1))]
        for dt in (0, 0.25, 1, 3, 4, 30, 60):
            assert not list(gate.due(DEFAULT_MINUTES, names, t + timedelta(seconds=dt)))
    assert not list(gate.due(DEFAULT_MINUTES, names, at(21, 54, 0)))


def test_respects_selection_offset_and_clock_rollover():
    gate = DropReminderGate()
    t = at(21, 59, 0)
    schedule = {"Kyber": (0,), "Mythic": (0,), "Stellar": (0,)}
    assert not list(gate.due(schedule, set(), t))
    assert list(gate.due(schedule, {"Kyber"}, t - timedelta(seconds=2), 2)) == [
        ("Kyber", at(21, 59, 58))
    ]
    assert not list(gate.due(schedule, {"Kyber"}, t, 0))
    assert list(gate.due(schedule, {"Mythic", "Stellar"}, t, 0)) == [
        ("Mythic", at(22, 0, 0)),
        ("Stellar", at(22, 0, 0)),
    ]
    # Skip the announcement after a long sleep instead of speaking late.
    assert not list(DropReminderGate().due(schedule, {"Kyber"}, at(21, 59, 15)))


def test_voice_assets_and_queued_validity(monkeypatch):
    from droidops import drop_overlay as overlay

    for file in overlay.REMINDER_FILES.values():
        with wave.open(str(asset_path(file)), "rb") as wav:
            assert wav.getnchannels() == 1
            assert wav.getsampwidth() == 2
            assert wav.getframerate() == 24000
            assert 1 < wav.getnframes() / wav.getframerate() < 3
    drops = object.__new__(overlay.DropTimers)
    drops.enabled = True
    drops.schedule = DEFAULT_MINUTES
    drops.advance_seconds = 0
    drops.reminders = {"Stellar"}
    drops.reminder_gate = DropReminderGate()
    playback = SimpleNamespace(enqueue=Mock(), cancel=Mock())
    monkeypatch.setattr(overlay, "audio", lambda: playback)
    t = at(21, 4, 0)
    drops.update_reminders(t)
    drops.update_reminders(t)
    assert playback.enqueue.call_count == 1
    args = playback.enqueue.call_args.args
    assert args == (("drop-reminder", "Stellar"), asset_path("drop_reminder_stellar.wav"))
    _, target = drop_occurrence(DEFAULT_MINUTES["Stellar"], t)
    assert drops.reminder_valid("Stellar", target, t)
    assert drops.reminder_valid("Stellar", target, t + timedelta(seconds=10))
    assert not drops.reminder_valid("Stellar", target, t + timedelta(seconds=20))
    drops.enabled = False
    assert not drops.reminder_valid("Stellar", target, t)
    drops.update_reminders(at(21, 34, 0))
    assert playback.enqueue.call_count == 1
    drops.cancel_reminders()
    assert playback.cancel.call_count == 3


def test_reminder_menu_saves_independent_options(tmp_path, monkeypatch):
    from PySide6.QtCore import QCoreApplication, QEvent, QSettings, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QCheckBox, QDialog, QDialogButtonBox, QWidget

    from droidops import drop_overlay as overlay

    app = QApplication.instance() or QApplication([])
    drops = object.__new__(overlay.DropTimers)
    drops.parent = QWidget()
    drops.settings = QSettings(str(tmp_path / "drop.ini"), QSettings.Format.IniFormat)
    drops.enabled = True
    drops.schedule = DEFAULT_MINUTES.copy()
    drops.advance_seconds = 2
    drops.horizontal = 0
    drops.vertical = 4
    drops.reminders = set()
    drops.update = Mock()
    drops.update_button = Mock()
    drops.cancel_reminders = Mock()

    def simulate(dialog):
        dialog.show()
        app.processEvents()
        options = {}
        for name in overlay.DISPLAY_ORDER:
            box = next(
                b
                for b in dialog.findChildren(QCheckBox)
                if b.accessibleName() == f"{name} one minute voice reminder"
            )
            assert not box.isChecked()
            options[name] = box
        assert len({b.mapTo(dialog, b.rect().center()).y() for b in options.values()}) == 1
        for name in ("Kyber", "Stellar"):
            QTest.mouseClick(
                options[name], Qt.MouseButton.LeftButton, pos=options[name].rect().center()
            )
        buttons = dialog.findChild(QDialogButtonBox)
        buttons.button(QDialogButtonBox.StandardButton.Save).click()
        return dialog.result()

    monkeypatch.setattr(QDialog, "exec", simulate)
    try:
        drops.configure()
        assert drops.reminders == {"Kyber", "Stellar"}
        for name in overlay.DISPLAY_ORDER:
            assert drops.settings.value(overlay.PREFIX + "reminder/" + name, type=bool) == (
                name in {"Kyber", "Stellar"}
            )
    finally:
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        app.processEvents()
        drops.parent.close()
        drops.parent.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        app.processEvents()


def test_actual_drop_update_is_focus_independent(monkeypatch):
    """Exercise DropTimers.update, not merely the pure scheduling helper."""
    from droidops import drop_overlay as overlay

    class FixedClock:
        @staticmethod
        def now(_tz):
            return at(21, 4, 0)

    monkeypatch.setattr(overlay, "datetime", FixedClock)
    monkeypatch.setattr(overlay, "monitor_area", lambda anchor: (0, 0, 1920, 1080))
    playback = SimpleNamespace(enqueue=Mock())
    monkeypatch.setattr(overlay, "audio", lambda: playback)

    for label, game, minimized in (
        ("foreground game", 123, False),
        ("unfocused visible game", 123, False),
        ("minimized game", 123, True),
        ("game not present", None, False),
    ):
        playback.enqueue.reset_mock()
        monkeypatch.setattr(
            overlay.ctypes,
            "windll",
            SimpleNamespace(user32=SimpleNamespace(IsIconic=lambda _hwnd: minimized)),
            raising=False,
        )
        drops = object.__new__(overlay.DropTimers)
        drops.enabled = True
        drops.preview = None
        drops.advance_seconds = 0
        drops.schedule = DEFAULT_MINUTES.copy()
        drops.reminders = {"Stellar"}
        drops.reminder_gate = DropReminderGate()
        drops.game_window = lambda: game
        drops.client_area = lambda _hwnd: (0, 0, 1920, 1080)
        drops.parent = SimpleNamespace(winId=lambda: 456)
        drops.overlay = SimpleNamespace(
            strip=SimpleNamespace(set_times=Mock()),
            set_rows=Mock(),
            width=lambda: 488,
            height=lambda: 36,
            isVisible=lambda: False,
            place=Mock(),
            hide=Mock(),
        )
        drops.horizontal = 0
        drops.vertical = 4
        drops.last_placement = None
        drops.update()
        drops.update()
        assert playback.enqueue.call_count == 1, label
        assert playback.enqueue.call_args.args[0] == ("drop-reminder", "Stellar")
        assert drops.reminder_valid("Stellar", at(21, 5, 0)), label
