"""Menu switches change real settings without opening configuration dialogs."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QPoint, QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QPushButton, QStyleFactory, QWidget

from droidops.timer_menu import TimerMenu


@pytest.mark.parametrize("style", ["Fusion", "Windows"])
def test_timer_menu_switches(tmp_path, monkeypatch, style):
    app = QApplication.instance() or QApplication([])
    if style not in QStyleFactory.keys():
        pytest.skip("Qt style unavailable")
    original_style = app.style().objectName()
    app.setStyle(style)

    window = QWidget()
    window.settings = QSettings(str(tmp_path / "test.ini"), QSettings.Format.IniFormat)
    window.drop_btn = QPushButton(window)
    window.timer_status = QPushButton(window)
    window._watch_footer_state = "OFF"
    watch = window.droid_alert = SimpleNamespace(
        active=False, enabled_pairs={"Kyber Mythic"}, saved_target=lambda: (0, 0, 100, 100)
    )

    def start_saved():
        watch.active = True
        window._watch_footer_state = "ON (DELAYED)"
        return True

    def stop_saved():
        watch.active = False
        window._watch_footer_state = "OFF"

    watch.start_saved = Mock(side_effect=start_saved)
    watch.stop = Mock(side_effect=stop_saved)
    watch.configure = Mock()
    drops = SimpleNamespace(enabled=False, configure=Mock(), save=Mock())
    menu = TimerMenu(window, drops)
    for name in (
        "start",
        "stop",
        "start_ready",
        "stop_ready",
        "configure_ready",
        "configure_mission",
    ):
        monkeypatch.setattr(menu, name, Mock())

    def exercise(dialog):
        dialog.show()
        app.processEvents()
        rows = [menu.watch_button, menu.mission_button, menu.drop_button, menu.rebirth_button]
        switches = [r.switch for r in rows]
        assert len({s.mapTo(dialog, s.rect().center()).x() for s in switches}) == 1
        assert len({r.height() for r in rows}) == 1
        assert all(
            abs(s.mapTo(r, s.rect().center()).y() - r.rect().center().y()) <= 1
            for s, r in zip(switches, rows)
        )
        assert not any(s.isChecked() for s in switches)
        for switch in switches:
            QTest.mouseClick(switch, Qt.MouseButton.LeftButton, pos=switch.rect().center())
            assert switch.isChecked()
        assert watch.active and menu.enabled and drops.enabled and menu.rebirth
        assert menu.watch_button.detail.text() == "Delayed"
        assert menu.mission_button.detail.text() == "01:00"
        assert window.settings.value("worldMission/enabled", type=bool)
        assert window.settings.value("rebirth/enabled", type=bool)
        watch.configure.assert_not_called()
        drops.configure.assert_not_called()
        menu.configure_ready.assert_not_called()
        menu.configure_mission.assert_not_called()
        for switch in switches:
            QTest.keyClick(switch, Qt.Key.Key_Space)
            assert not switch.isChecked()
        assert not any((watch.active, menu.enabled, drops.enabled, menu.rebirth))
        assert not window.settings.value("worldMission/enabled", type=bool)
        assert not window.settings.value("rebirth/enabled", type=bool)
        for row in rows:
            QTest.mouseClick(row, Qt.MouseButton.LeftButton, pos=QPoint(30, row.height() // 2))
        watch.configure.assert_called_once()
        drops.configure.assert_called_once()
        menu.configure_ready.assert_called_once()
        menu.configure_mission.assert_called_once()
        # A missing area does not leave a visually enabled but inactive watch.
        watch.saved_target = lambda: None
        QTest.mouseClick(switches[0], Qt.MouseButton.LeftButton, pos=switches[0].rect().center())
        assert not switches[0].isChecked()
        assert watch.configure.call_count == 2
        assert watch.start_saved.call_count == 1
        # External scanner state changes refresh the indicator without actions.
        watch.active = True
        window._watch_footer_state = "ON (NOT VISIBLE)"
        menu.update_watch_status()
        assert switches[0].isChecked()
        assert rows[0].detail.text() == "Not visible"
        assert watch.start_saved.call_count == 1
        watch.active = False
        window._watch_footer_state = "ERROR"
        menu.update_watch_status()
        assert not switches[0].isChecked()
        assert rows[0].detail.text() == "Error"
        assert watch.stop.call_count == 1
        dialog.hide()
        return QDialog.DialogCode.Rejected

    monkeypatch.setattr(QDialog, "exec", exercise)
    try:
        menu.open()
        assert menu.home is None
    finally:
        # Drain this mocked modal's deferred deletion while its owner and
        # patched signal handlers are still alive, before other UI tests.
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        app.processEvents()
        window.close()
        window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        app.processEvents()
        app.setStyle(original_style)


def test_modeless_timer_menu_subpanel_switch_and_cleanup(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    window = QWidget()
    window.settings = QSettings(str(tmp_path / "modeless.ini"), QSettings.Format.IniFormat)
    window.drop_btn = QPushButton(window)
    window.timer_status = QPushButton(window)
    window._watch_footer_state = "OFF"
    window.droid_alert = SimpleNamespace(
        active=False,
        enabled_pairs={"Kyber Mythic"},
        saved_target=lambda: None,
        configure=Mock(return_value=None),
        start_saved=Mock(),
        stop=Mock(),
    )
    drops = SimpleNamespace(enabled=False, configure=Mock(return_value=None), save=Mock())
    menu = TimerMenu(window, drops)
    for name in ("start", "stop", "start_ready", "stop_ready"):
        monkeypatch.setattr(menu, name, Mock())
    try:
        root = menu.open(modeless=True)
        assert root.isVisible() and QApplication.activeModalWidget() is None
        menu.mission_button.click()
        app.processEvents()
        mission = menu.clock.parentWidget()
        assert menu.clock is not None and mission.isVisible()
        assert QApplication.activeModalWidget() is None
        menu.rebirth_button.click()
        app.processEvents()
        assert menu.clock is None and menu.preview is not None
        assert QApplication.activeModalWidget() is None
        menu.watch_button.switch.click()
        assert window.droid_alert.configure.call_args.kwargs.get("modeless") is True
        root.reject()
        app.processEvents()
        assert menu.home is None and menu.preview is None and menu.clock is None
    finally:
        window.close()
        app.processEvents()
