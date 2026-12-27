from datetime import datetime
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PySide6.QtWidgets import QApplication, QWidget

from droidops import drop_overlay, timer_menu
from droidops.credit_dialog import AlertGoal, CreditForecast, format_credit_arrival
from droidops.game_button_overlay import credit_countdown_status, timed_shutdown_readout
from droidops.locale import current_language, set_language


def test_slow_rounded_balance_is_not_zero_income():
    forecast = CreditForecast()
    for second in range(0, 601):
        forecast.observe(1000 if second < 185 else 1185, second)
    state, _, balance, rate = forecast.estimate(600)
    assert state == "ready" and balance == 1185 and rate == pytest.approx(185 / 184)
    assert forecast.estimate(609)[0] == "waiting"
    for second in range(601, 604):
        forecast.observe(800, second)
    assert forecast.estimate(603)[0] == "measuring"


def test_credit_arrival_12_hour_and_date():
    assert format_credit_arrival(60, datetime(2026, 12, 27, 23, 58)) == "11:59 PM"
    assert format_credit_arrival(120, datetime(2026, 12, 27, 23, 58)) == "28 Dec, 12:00 AM"
    assert format_credit_arrival(120, datetime(2026, 12, 31, 23, 58)) == "1 Jan 2027, 12:00 AM"


def test_alert_only_requires_confirmed_readings():
    goal = AlertGoal(100, 0)
    assert not goal.observe(100, 1)
    assert not goal.observe(99, 2)
    assert not goal.observe(100, 3)
    assert not goal.observe(101, 4)
    assert goal.observe(102, 5)
    assert not goal.observe(103, 6)


@pytest.mark.parametrize("locale", ["en", "es", "fr", "de", "pt-BR", "it"])
def test_attached_credit_strip_and_shutdown_readout(locale):
    app = QApplication.instance() or QApplication([])
    old = current_language()
    set_language(locale)
    widget = drop_overlay.GameOverlay()
    try:
        widget.set_rows(True, "6hr 30m")
        widget.show()
        app.processEvents()
        assert widget.credit_strip.isVisible()
        assert (
            abs(widget.strip.geometry().center().x() - widget.credit_strip.geometry().center().x())
            <= 1
        )
        assert widget.credit_strip.geometry().top() == widget.strip.geometry().bottom() + 1
        assert widget.credit_strip.width() < widget.strip.width()
        widget.set_rows(False, "6hr 30m")
        app.processEvents()
        assert widget.strip.isHidden() and widget.credit_strip.isVisible()
        assert widget.width() == widget.credit_strip.width()
        widget.set_rows(True, "OFF")
        assert widget.credit_strip.isHidden()
        controller = SimpleNamespace(active=False, end=300, warning_end=None)
        assert timed_shutdown_readout(controller, 100) == ("", "")
        controller.active = True
        assert timed_shutdown_readout(controller, 100)[1] == "00:03:20"
        controller.warning_end = 120
        assert timed_shutdown_readout(controller, 100)[1] == "00:00:20"
    finally:
        widget.close()
        set_language(old)
        app.processEvents()


def test_credit_overlay_uses_drop_position_or_default_centre(monkeypatch):
    monkeypatch.setattr(
        drop_overlay.ctypes,
        "windll",
        SimpleNamespace(user32=SimpleNamespace(IsIconic=lambda _: False)),
        raising=False,
    )
    drops = object.__new__(drop_overlay.DropTimers)
    drops.enabled = True
    drops.preview = None
    drops.advance_seconds = 0
    drops.schedule = drop_overlay.DEFAULT_MINUTES.copy()
    drops.update_reminders = Mock()
    drops.game_window = lambda: 42
    bounds = (0, 0, 2560, 1440)
    drops.client_area = lambda _: bounds
    drops.parent = SimpleNamespace(
        credit_dialog=SimpleNamespace(target=None, alert_goal=SimpleNamespace(goal=10))
    )
    drops.overlay = SimpleNamespace(
        strip=SimpleNamespace(set_times=Mock()),
        set_rows=Mock(),
        width=lambda: 488,
        height=lambda: 72,
        isVisible=lambda: True,
        place=Mock(),
        hide=Mock(),
    )
    drops.horizontal = 18
    drops.vertical = 12
    drops.last_placement = None
    drops.update()
    drops.overlay.set_rows.assert_called_with(True, "ON")
    drops.overlay.place.assert_called_with(bounds, 18, 12)
    drops.horizontal = -15
    drops.update()
    drops.overlay.place.assert_called_with(bounds, -15, 12)
    drops.enabled = False
    drops.update()
    drops.overlay.set_rows.assert_called_with(False, "ON")
    drops.overlay.place.assert_called_with(bounds, 0, drop_overlay.DEFAULT_Y)
    drops.parent.credit_dialog.alert_goal = None
    drops.update()
    drops.overlay.hide.assert_called()
    assert credit_countdown_status(drops.parent.credit_dialog) == "OFF"


def test_timed_shutdown_expiry_warning_and_cancellation(monkeypatch):
    app = QApplication.instance() or QApplication([])
    parent = QWidget()
    parent.credit_dialog = SimpleNamespace(target=None)
    parent.running = False
    parent.stop = Mock()
    parent.stop_auto_scrap = Mock()
    clock = [100.0]
    monkeypatch.setattr(timer_menu, "time", SimpleNamespace(monotonic=lambda: clock[0]))
    monkeypatch.setattr(timer_menu, "monitor_balance", lambda *a: None)
    shutdown = Mock()
    monkeypatch.setattr(timer_menu, "request_shutdown", shutdown)
    monkeypatch.setattr(timer_menu, "audio", lambda: SimpleNamespace(enqueue=Mock(), cancel=Mock()))
    controller = timer_menu.TimedShutdown(parent)
    monkeypatch.setattr(controller, "_show_warning", lambda seconds: True)
    monkeypatch.setattr(controller, "_voice", lambda event: None)
    try:
        assert not controller.active and not controller.arm(0, 0, 0)
        assert controller.arm(0, 0, 1)
        for i in range(60):
            clock[0] += 1
            controller.tick()
        assert controller.warning_reason == "timer"
        assert controller.warning_end - clock[0] == 60
        assert controller.lobby_input_pause.is_set()
        shutdown.assert_not_called()
        controller.cancel()
        for i in range(61):
            clock[0] += 1
            controller.tick()
        shutdown.assert_not_called()
        assert not controller.active
    finally:
        controller.cancel()
        controller.overlay.close()
        parent.close()
        app.processEvents()
