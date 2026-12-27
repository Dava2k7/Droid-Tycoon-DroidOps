from types import SimpleNamespace
from unittest.mock import Mock, patch
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QWidget, QPushButton, QDialog
from droidops.game_button_overlay import (
    BUTTONS,
    GameButtonOverlay,
    dock_position,
    panel_position,
)


def setup():
    app = QApplication.instance() or QApplication([])
    main = QWidget()
    for name, title in BUTTONS:
        setattr(main, name, QPushButton(title, main))
    main.stop_btn.setEnabled(False)
    calls = SimpleNamespace(game=42, foreground=42, drawn=True, bounds=(-2000, 100, 0, 1100))
    overlay = GameButtonOverlay(
        main,
        lambda: calls.game,
        lambda _: calls.bounds,
        lambda: calls.foreground,
        lambda _: calls.drawn,
        start=False,
    )
    return app, main, calls, overlay


def activate_dock(overlay, calls):
    calls.game = None
    calls.foreground = int(overlay.dock.winId())
    overlay.update()


def test_dock_only_buttons_and_transparency():
    app, main, _, overlay = setup()
    try:
        assert list(overlay.dock.buttons) == [name for name, _ in BUTTONS]
        assert overlay.dock.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        assert not overlay.dock.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        assert all(
            "rgba(24, 20, 29, 220)" in button.styleSheet()
            for button in overlay.dock.buttons.values()
        )
        assert overlay.dock.layout().contentsMargins().left() == 0
        assert dock_position((-2000, 100, 0, 1100), (142, 322)) == (-151, 439)
        assert panel_position((-2000, 100, 0, 1100), (500, 600), (-151, 439), (142, 322)) == (
            -663,
            300,
        )
    finally:
        overlay.close()
        main.close()
        app.processEvents()


def test_only_explicit_click_routes_original_action_and_disabled_is_inactive():
    app, main, calls, overlay = setup()
    start = Mock()
    stop = Mock()
    main.start_btn.clicked.connect(start)
    main.stop_btn.clicked.connect(stop)
    with patch("droidops.game_button_overlay.place_native", return_value=True):
        try:
            overlay.update()
            assert overlay.dock.isVisible()
            start.assert_not_called()
            stop.assert_not_called()
            assert overlay.dock.mouse_passthrough
            overlay.dock.buttons["start_btn"].click()
            start.assert_not_called()
            activate_dock(overlay, calls)
            overlay.dock.buttons["start_btn"].click()
            start.assert_called_once()
            overlay.dock.buttons["stop_btn"].click()
            stop.assert_not_called()
            main.stop_btn.setEnabled(True)
            overlay.update()
            overlay.dock.buttons["stop_btn"].click()
            stop.assert_called_once()
            calls.game = None
            calls.foreground = 999
            overlay.update()
            assert not overlay.dock.isVisible()
            calls.game = 42
            calls.foreground = 42
            calls.drawn = False
            overlay.update()
            assert not overlay.dock.isVisible()
        finally:
            overlay.close()
            main.close()
            app.processEvents()


def test_overlay_opened_panel_and_nested_reference_follow_game_not_main_monitor():
    app, main, calls, overlay = setup()
    main.credit_dialog = QDialog(main)
    main.credit_dialog.resize(500, 600)
    main.credit_btn.clicked.connect(main.credit_dialog.show)
    with (
        patch("droidops.game_button_overlay.place_native", return_value=True) as place,
        patch(
            "droidops.game_button_overlay.physical_size",
            side_effect=lambda w: (w.width(), w.height()),
        ),
    ):
        try:
            overlay.update()
            activate_dock(overlay, calls)
            overlay.dock.buttons["credit_btn"].click()
            app.processEvents()
            assert main.credit_dialog in overlay.windows
            assert any(
                c.args[0] is main.credit_dialog
                and len(c.args) > 1
                and c.args[1]
                == panel_position(
                    calls.bounds,
                    (500, 600),
                    dock_position(calls.bounds, (overlay.dock.width(), overlay.dock.height())),
                    (overlay.dock.width(), overlay.dock.height()),
                )
                for c in place.call_args_list
            )
            calls.game = None
            calls.foreground = int(main.credit_dialog.winId())
            child = QDialog(main.credit_dialog)
            child.setObjectName("srbReference")
            child.resize(400, 300)
            child.show()
            app.processEvents()
            assert child in overlay.windows
            assert any(c.args[0] is child and len(c.args) > 1 for c in place.call_args_list)
            calls.foreground = 999
            overlay.update()
            assert not overlay.dock.isVisible()
            assert any(
                c.args[0] is main.credit_dialog and c.kwargs.get("topmost") is False
                for c in place.call_args_list
            )
            child.close()
        finally:
            main.credit_dialog.close()
            overlay.close()
            main.close()
            app.processEvents()


def test_dashboard_opened_dialog_is_not_relocated():
    app, main, _, overlay = setup()
    dialog = QDialog(main)
    with patch("droidops.game_button_overlay.place_native", return_value=True) as place:
        try:
            dialog.show()
            app.processEvents()
            assert dialog not in overlay.windows
            assert not any(c.args[0] is dialog for c in place.call_args_list)
        finally:
            dialog.close()
            overlay.close()
            main.close()
            app.processEvents()


def test_dock_makes_way_for_shutdown_and_resumes_after_cancellation():
    app, main, _, overlay = setup()
    with patch("droidops.game_button_overlay.place_native", return_value=True):
        try:
            main.credit_dialog = SimpleNamespace(
                lobby=SimpleNamespace(missing_since=10, confirmed_since=None, deadline=None),
                target=SimpleNamespace(deadline=None),
            )
            overlay.update()
            assert overlay.dock.isVisible()  # An unreadable credit frame is not a confirmed lobby.
            main.credit_dialog.lobby.confirmed_since = 11
            overlay.update()
            assert not overlay.dock.isVisible()
            main.credit_dialog.lobby = None
            overlay.update()
            assert overlay.dock.isVisible()
            main.credit_dialog.target.deadline = 99
            overlay.update()
            assert not overlay.dock.isVisible()
            main.credit_dialog.target = None
            overlay.update()
            assert overlay.dock.isVisible()
        finally:
            overlay.close()
            main.close()
            app.processEvents()


def test_size_position_and_lock_saved_and_restored(tmp_path):
    from PySide6.QtCore import QSettings
    from droidops.game_button_overlay import dock_fraction

    app, main, calls, overlay = setup()
    overlay.close()
    main.settings = QSettings(str(tmp_path / "overlay.ini"), QSettings.Format.IniFormat)
    args = (
        main,
        lambda: calls.game,
        lambda _: calls.bounds,
        lambda: calls.foreground,
        lambda _: calls.drawn,
    )
    controller = GameButtonOverlay(*args, start=False)
    with patch("droidops.game_button_overlay.place_native", return_value=True):
        try:
            controller.update()
            assert controller.dock.buttons["srb_btn"].width() == round(
                142 * min(2000 / 2560, 1000 / 1440) / controller.dock.devicePixelRatioF()
            )
            controller.set_settings(scale=140, horizontal=250, vertical=800, locked=False)
            assert (
                abs(
                    controller.dock.buttons["srb_btn"].width()
                    - round(
                        142
                        * 1.4
                        * min(2000 / 2560, 1000 / 1440)
                        / controller.dock.devicePixelRatioF()
                    )
                )
                <= 1
            )
            assert controller.dock.locked is False
            assert controller.dock.buttons["stop_btn"].isEnabled()
            expected = dock_position(calls.bounds, (199, 450), 250, 800)
            x, y = dock_fraction(calls.bounds, (199, 450), expected)
            assert abs(x - 250) <= 1 and abs(y - 800) <= 2
            called = Mock()
            main.start_btn.clicked.connect(called)
            controller.dock.buttons["start_btn"].click()
            called.assert_not_called()
            controller._moved(520, 400)
            assert main.settings.value("gameButtons/horizontal", type=int) == 520
            controller.set_settings(locked=True)
            controller._moved(10, 10)
            assert controller.horizontal == 520
            activate_dock(controller, calls)
            controller.dock.buttons["start_btn"].click()
            called.assert_called_once()
            controller.close()
            restored = GameButtonOverlay(*args, start=False)
            assert (restored.scale, restored.horizontal, restored.vertical, restored.locked) == (
                140,
                520,
                400,
                True,
            )
            restored.close()
        finally:
            main.close()
            app.processEvents()


def test_settings_dialog_size_and_position_controls():
    app, main, calls, overlay = setup()
    with patch("droidops.game_button_overlay.place_native", return_value=True):
        try:
            overlay.open_settings()
            dlg = overlay.settings_dialog
            assert dlg.isVisible()
            assert dlg.locked.isChecked()
            assert not dlg.controls["horizontal"][0].isEnabled()
            dlg.controls["scale"][0].setValue(125)
            assert overlay.scale == 125
            dlg.locked.click()
            assert dlg.controls["horizontal"][0].isEnabled()
            dlg.controls["horizontal"][0].setValue(180)
            assert overlay.horizontal == 180
            dlg.locked.click()
            assert not dlg.controls["horizontal"][0].isEnabled()
            dlg.enabled.click()
            assert not overlay.enabled and not overlay.dock.isVisible()
        finally:
            overlay.close()
            main.close()
            app.processEvents()


def test_unlocked_drag_uses_physical_bounds_and_does_not_click():
    from PySide6.QtCore import QEvent, QPointF

    app, main, _, overlay = setup()
    action = Mock()
    main.start_btn.clicked.connect(action)

    def event(kind, x, y):
        return SimpleNamespace(
            type=lambda: kind,
            button=lambda: Qt.MouseButton.LeftButton,
            globalPosition=lambda: QPointF(x, y),
        )

    # Synthetic events have no corresponding real Win32 cursor motion.
    # Inject the physical coordinates supplied by the test event on every OS.
    with (
        patch("droidops.game_button_overlay.place_native", return_value=True),
        patch(
            "droidops.game_button_overlay.cursor_position",
            side_effect=lambda evt: (
                round(evt.globalPosition().x()),
                round(evt.globalPosition().y()),
            ),
        ),
    ):
        try:
            overlay.set_settings(locked=False)
            button = overlay.dock.buttons["start_btn"]
            assert overlay.dock.eventFilter(button, event(QEvent.Type.MouseButtonPress, -100, 500))
            assert overlay.dock.eventFilter(button, event(QEvent.Type.MouseMove, -500, 600))
            assert overlay.horizontal < 1000 and overlay.vertical > 500
            assert overlay.dock.eventFilter(
                button, event(QEvent.Type.MouseButtonRelease, -500, 600)
            )
            assert overlay.dock.drag is None
            action.assert_not_called()
            overlay.set_settings(locked=True)
            pos = (overlay.horizontal, overlay.vertical)
            assert not overlay.dock.eventFilter(
                button, event(QEvent.Type.MouseButtonPress, -100, 500)
            )
            assert pos == (overlay.horizontal, overlay.vertical)
        finally:
            overlay.close()
            main.close()
            app.processEvents()


def test_alt_tab_keeps_visible_game_dock_clickable_but_not_over_other_apps():
    app, main, calls, overlay = setup()
    screen = SimpleNamespace(visible=True)
    probe = Mock(side_effect=lambda hwnd, x, y: screen.visible and hwnd == 42)
    overlay.visible_probe = probe
    action = Mock()
    main.start_btn.clicked.connect(action)
    with patch("droidops.game_button_overlay.place_native", return_value=True):
        try:
            overlay.update()
            assert overlay.dock.isVisible()
            calls.game = None
            calls.foreground = 99
            overlay.update()
            assert overlay.dock.isVisible()  # Alt-Tab, game remains visible
            overlay.dock.buttons["start_btn"].click()
            action.assert_called_once()
            screen.visible = False
            overlay.update()
            assert not overlay.dock.isVisible()  # another app covers game
            screen.visible = True
            overlay.update()
            assert overlay.dock.isVisible()
            calls.drawn = False
            overlay.update()
            assert not overlay.dock.isVisible()  # minimized or closed
            calls.drawn = True
            overlay.set_settings(enabled=False)
            assert not overlay.dock.isVisible()
        finally:
            overlay.close()
            main.close()
            app.processEvents()


def test_find_visible_game_when_opened_while_game_unfocused():
    app, main, calls, overlay = setup()
    calls.game = None
    calls.foreground = 99
    overlay.locate_game = lambda: 42
    overlay.visible_probe = lambda hwnd, x, y: hwnd == 42
    with patch("droidops.game_button_overlay.place_native", return_value=True):
        try:
            overlay.update()
            assert overlay.dock.isVisible()
        finally:
            overlay.close()
            main.close()
            app.processEvents()


def test_modeless_overlay_switch_closes_previous_and_keeps_dock_clickable():
    app, main, calls, overlay = setup()
    first = QDialog(main)
    second = QDialog(main)
    first.resize(420, 410)
    second.resize(500, 450)

    def modeless(dialog):
        dialog.setWindowModality(Qt.WindowModality.NonModal)
        dialog.show()
        return dialog

    overlay.panel_openers = {
        "drop_btn": lambda: modeless(first),
        "watch_status_info_text_btn": lambda: modeless(second),
    }
    with (
        patch("droidops.game_button_overlay.place_native", return_value=True) as place,
        patch(
            "droidops.game_button_overlay.physical_size",
            side_effect=lambda w: (w.width(), w.height()),
        ),
    ):
        try:
            overlay.update()
            activate_dock(overlay, calls)
            overlay.dock.buttons["drop_btn"].click()
            app.processEvents()
            assert first.isVisible() and QApplication.activeModalWidget() is None
            assert (
                overlay.dock.isVisible()
                and overlay.dock.buttons["watch_status_info_text_btn"].isEnabled()
            )
            calls.game = None
            calls.foreground = int(first.winId())
            overlay.dock.buttons["watch_status_info_text_btn"].click()
            app.processEvents()
            assert not first.isVisible() and second.isVisible()
            assert second in overlay.windows and first not in overlay.windows
            assert any(
                c.args[0] is second
                and len(c.args) > 1
                and c.args[1]
                == panel_position(
                    calls.bounds,
                    (500, 450),
                    dock_position(calls.bounds, (overlay.dock.width(), overlay.dock.height())),
                    (overlay.dock.width(), overlay.dock.height()),
                )
                for c in place.call_args_list
            )
            assert QApplication.activeModalWidget() is None
        finally:
            overlay.close()
            main.close()
            app.processEvents()


def test_switching_away_from_armed_credit_hides_without_disarming():
    app, main, calls, overlay = setup()
    credit = QDialog(main)
    dismissed = Mock(side_effect=credit.hide)
    credit._dismiss = dismissed
    main.credit_dialog = credit
    other = QDialog(main)

    def show(widget):
        widget.show()
        return widget

    overlay.panel_openers = {"credit_btn": lambda: show(credit), "drop_btn": lambda: show(other)}
    with patch("droidops.game_button_overlay.place_native", return_value=True):
        try:
            overlay.update()
            activate_dock(overlay, calls)
            overlay.dock.buttons["credit_btn"].click()
            assert credit.isVisible()
            overlay.dock.buttons["drop_btn"].click()
            dismissed.assert_called_once()
            assert not credit.isVisible() and other.isVisible()
        finally:
            overlay.close()
            main.close()
            app.processEvents()


def test_alt_tab_window_is_independent_and_activatable():
    from droidops.game_button_overlay import alt_tab_style

    app, main, calls, overlay = setup()
    with patch("droidops.game_button_overlay.place_native", return_value=True):
        try:
            overlay.update()
            assert overlay.dock.parentWidget() is None
            assert overlay.dock.windowTitle() == "DroidOps Overlays"
            assert overlay.dock.windowType() == Qt.WindowType.Window
            assert not overlay.dock.windowFlags() & Qt.WindowType.WindowDoesNotAcceptFocus
            assert overlay.dock.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
            native = alt_tab_style(0x08000080 | 0x80000)
            assert native & 0x00040000 and not native & 0x08000080 and native & 0x80000
            calls.game = None
            calls.foreground = int(overlay.dock.winId())
            overlay.visible_probe = lambda *_: False
            overlay.update()
            assert overlay.dock.isVisible()
            assert not main.isVisible()
        finally:
            overlay.close()
            main.close()
            app.processEvents()


def test_credit_panel_reparents_to_overlay_without_losing_dashboard_owner():
    from droidops.credit_dialog import CreditDialog
    import threading

    app, main, _, overlay = setup()
    credit = CreditDialog(main)
    credit.session = threading.Event()  # no actual OCR thread in test
    try:
        credit.open_panel(overlay_parent=overlay.dock)
        assert credit.parentWidget() is overlay.dock
        assert credit.dashboard is main
        credit.open_panel()
        assert credit.parentWidget() is main
        assert credit.dashboard is main
    finally:
        credit.reject()
        overlay.close()
        main.close()
        app.processEvents()


def test_active_overlay_button_turns_red_and_clears_on_switch_close():
    app, main, calls, overlay = setup()
    first = QDialog(main)
    second = QDialog(main)

    def show(dlg):
        dlg.show()
        return dlg

    overlay.panel_openers = {
        "drop_btn": lambda: show(first),
        "watch_status_info_text_btn": lambda: show(second),
    }
    with patch("droidops.game_button_overlay.place_native", return_value=True):
        try:
            overlay.update()
            activate_dock(overlay, calls)
            overlay.dock.buttons["drop_btn"].click()
            assert overlay.dock.active_buttons == {"drop_btn"}
            assert overlay.dock.buttons["drop_btn"].property("overlayActive") is True
            overlay.dock.buttons["watch_status_info_text_btn"].click()
            assert overlay.dock.active_buttons == {"watch_status_info_text_btn"}
            assert not overlay.dock.buttons["drop_btn"].property("overlayActive")
            second.reject()
            app.processEvents()
            overlay.update()
            assert not overlay.dock.active_buttons
        finally:
            overlay.close()
            main.close()
            app.processEvents()


def test_running_and_armed_states_are_reflected_while_panels_hidden():
    from PySide6.QtWidgets import QLabel

    app, main, _, overlay = setup()
    main.count_label = QLabel("PULSES SENT")
    main.running = True
    main.credit_dialog = SimpleNamespace(target=object(), lobby=None)
    with patch("droidops.game_button_overlay.place_native", return_value=True):
        try:
            overlay.update()
            assert overlay.dock.active_buttons == {"start_btn", "credit_btn"}
            main.count_label.setText("CLAIM ATTEMPTS")
            overlay.update()
            assert overlay.dock.active_buttons == {"cb23_btn", "credit_btn"}
            main.running = False
            main.credit_dialog.target = None
            overlay.update()
            assert not overlay.dock.active_buttons
        finally:
            overlay.close()
            main.close()
            app.processEvents()


def test_initial_locked_position_restored_after_window_manager_moves_it(tmp_path):
    from PySide6.QtCore import QSettings

    app, main, calls, old = setup()
    old.close()
    calls.bounds = (0, 0, 1920, 1080)
    main.settings = QSettings(str(tmp_path / "startup.ini"), QSettings.Format.IniFormat)
    main.settings.setValue("gameButtons/horizontal", 740)
    main.settings.setValue("gameButtons/vertical", 240)
    main.settings.setValue("gameButtons/scale", 120)
    main.settings.setValue("gameButtons/locked", True)
    overlay = GameButtonOverlay(
        main,
        lambda: calls.game,
        lambda _: calls.bounds,
        lambda: calls.foreground,
        lambda _: calls.drawn,
        start=False,
    )
    state = {"pos": (0, 0)}

    def place(widget, position=None, topmost=True):
        if position is not None:
            state["pos"] = position
        return True

    with (
        patch("droidops.game_button_overlay.place_native", side_effect=place),
        patch("droidops.game_button_overlay.physical_position", side_effect=lambda _: state["pos"]),
        patch(
            "droidops.game_button_overlay.physical_size",
            side_effect=lambda w: (w.width(), w.height()),
        ),
    ):
        try:
            overlay.update()
            assert overlay.dock.locked
            expected = dock_position(
                calls.bounds, (overlay.dock.width(), overlay.dock.height()), 740, 240
            )
            assert state["pos"] == expected
            # Mimic Qt/Windows moving the newly shown native window after Show.
            state["pos"] = (20, 25)
            overlay.update()
            assert state["pos"] == expected
            assert overlay.locked and main.settings.value("gameButtons/locked", type=bool)
            assert main.settings.value("gameButtons/horizontal", type=int) == 740
            assert main.settings.value("gameButtons/vertical", type=int) == 240
        finally:
            overlay.close()
            main.close()
            app.processEvents()


def test_panel_placement_follows_dock_on_either_side_and_clamps_to_game_bounds():
    bounds = (0, 0, 1920, 1080)
    size = (500, 600)
    dock = (142, 322)
    assert panel_position(bounds, size, (1769, 379), dock) == (1257, 240)
    assert panel_position(bounds, size, (9, 379), dock) == (163, 240)
    assert panel_position(bounds, size, (1769, 9), dock) == (1257, 0)
    assert panel_position(bounds, size, (9, 749), dock) == (163, 480)
    # The full popup remains inside the game even when narrower than the popup/dock pair.
    assert panel_position((0, 0, 640, 360), (600, 340), (489, 9), (142, 322)) == (0, 0)


def test_reopen_armed_credit_from_dashboard_clears_overlay_placement():
    from droidops.credit_dialog import CreditDialog
    from droidops.credit_target import Target
    import threading

    app, main, calls, overlay = setup()
    credit = CreditDialog(main)
    token = credit.session = threading.Event()
    target = credit.target = Target(123456)
    main.credit_dialog = credit
    main.credit_btn.clicked.connect(credit.open_panel)
    overlay.panel_openers = {"credit_btn": lambda: credit.open_panel(overlay_parent=overlay.dock)}
    main.move(300, 200)
    main.resize(700, 500)
    with patch("droidops.game_button_overlay.place_native", return_value=True) as place:
        try:
            overlay.update()
            activate_dock(overlay, calls)
            overlay.dock.buttons["credit_btn"].click()
            assert credit in overlay.windows and credit.parentWidget() is overlay.dock
            # Main-window click while the overlay was previously active.
            calls.game = None
            calls.foreground = int(main.winId())
            main.credit_btn.click()
            place.reset_mock()
            app.processEvents()
            assert credit.isVisible() and credit.parentWidget() is main
            assert credit not in overlay.windows
            assert not any(c.args[0] is credit and len(c.args) > 1 for c in place.call_args_list)
            assert credit.session is token and credit.target is target
        finally:
            credit.reject()
            overlay.close()
            main.close()
            app.processEvents()


def test_auto_scrap_overlay_click_starts_then_stops_only_auto_scrap():
    import threading
    from PySide6.QtWidgets import QLabel

    app, main, calls, overlay = setup()
    main.stop_event = threading.Event()
    main.running = False
    main.count_label = QLabel("PULSES SENT")
    target = object()
    main.credit_dialog = SimpleNamespace(target=target, lobby=None)
    emergency_stop = Mock()
    main.stop_btn.clicked.connect(emergency_stop)

    def start():
        main.running = True
        main.stop_event.clear()
        main.start_btn.setEnabled(False)

    main.start_btn.clicked.connect(start)
    main.stop_auto_scrap = Mock(side_effect=main.stop_event.set)

    with patch("droidops.game_button_overlay.place_native", return_value=True):
        try:
            overlay.update()
            activate_dock(overlay, calls)
            button = overlay.dock.buttons["start_btn"]
            button.click()
            assert main.running and not main.start_btn.isEnabled()
            assert button.isEnabled() and button.property("overlayActive")
            button.click()
            main.stop_auto_scrap.assert_called_once()
            assert main.stop_event.is_set()
            assert main.credit_dialog.target is target
            assert not button.isEnabled()
            button.click()
            main.stop_auto_scrap.assert_called_once()
            emergency_stop.assert_not_called()
            # The worker is now fully stopped; the next click can start again.
            main.running = False
            main.start_btn.setEnabled(True)
            overlay.update()
            assert button.isEnabled() and not button.property("overlayActive")
            # A different running mode must never be stopped with Auto Scrap.
            main.running = True
            main.count_label.setText("CLAIM ATTEMPTS")
            main.start_btn.setEnabled(False)
            overlay.update()
            assert not button.isEnabled()
            button.click()
            main.stop_auto_scrap.assert_called_once()
        finally:
            overlay.close()
            main.close()
            app.processEvents()


def test_credit_overlay_label_remains_fixed_when_armed():
    app, main, _, overlay = setup()
    main.credit_dialog = SimpleNamespace(target=object(), lobby=None)
    main.credit_btn.setText("TARGET ARMED")
    try:
        overlay.update()
        button = overlay.dock.buttons["credit_btn"]
        assert button.text() == "CREDIT TARGET" and button.property("overlayActive")
        main.credit_btn.setText("SHUTDOWN  60s")
        overlay.update()
        assert button.text() == "CREDIT TARGET"
        main.credit_dialog.target = None
        overlay.update()
        assert button.text() == "CREDIT TARGET" and not button.property("overlayActive")
    finally:
        overlay.close()
        main.close()
        app.processEvents()


def test_watch_and_timers_stay_red_when_enabled_without_open_panels():
    app, main, _, overlay = setup()
    main.droid_alert = SimpleNamespace(active=False, watch_visible=True)
    main.timer_menu = SimpleNamespace(enabled=False, rebirth=False)
    main.drop_timers = SimpleNamespace(enabled=False)
    with patch("droidops.game_button_overlay.place_native", return_value=True):
        try:
            overlay.update()
            assert not overlay.dock.active_buttons
            main.droid_alert.active = True
            overlay.update()
            assert overlay.dock.active_buttons == {"watch_status_info_text_btn"}
            # A temporary obstruction does not turn off an enabled scanner.
            main.droid_alert.watch_visible = False
            overlay.update()
            assert overlay.dock.buttons["watch_status_info_text_btn"].property("overlayActive")
            for service, field in (
                (main.timer_menu, "enabled"),
                (main.timer_menu, "rebirth"),
                (main.drop_timers, "enabled"),
            ):
                setattr(service, field, True)
                overlay.update()
                assert overlay.dock.active_buttons == {"watch_status_info_text_btn", "drop_btn"}
                setattr(service, field, False)
                overlay.update()
                assert overlay.dock.active_buttons == {"watch_status_info_text_btn"}
            main.droid_alert.active = False
            main.drop_timers.enabled = True
            overlay.update()
            assert overlay.dock.active_buttons == {"drop_btn"}
            main.drop_timers.enabled = False
            overlay.update()
            assert not overlay.dock.active_buttons
        finally:
            overlay.close()
            main.close()
            app.processEvents()


def test_read_only_status_boxes_follow_real_state_and_scale():
    app, main, calls, overlay = setup()
    main.droid_alert = SimpleNamespace(active=True, watch_visible=True, health_degraded=False)
    main.timer_menu = SimpleNamespace(enabled=True, rebirth=False)
    main.drop_timers = SimpleNamespace(enabled=True)
    main._watch_footer_state = "ON"
    with patch("droidops.game_button_overlay.place_native", return_value=True):
        try:
            overlay.update()
            boxes = overlay.dock.status_boxes
            assert list(boxes) == ["watch", "mission", "drop", "rebirth"]
            layout = overlay.dock.layout()
            assert [layout.itemAt(i).widget() for i in range(layout.count())][-4:] == list(
                boxes.values()
            )
            assert all(
                box.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
                for box in boxes.values()
            )
            assert [b.value.text() for b in boxes.values()] == ["ON", "ON", "ON", "OFF"]
            assert boxes["watch"].value.font().pixelSize() < boxes["watch"].title.font().pixelSize()
            assert boxes["watch"].title.alignment() == Qt.AlignmentFlag.AlignCenter
            assert all(
                box.title.alignment() & Qt.AlignmentFlag.AlignLeft
                for box in list(boxes.values())[1:]
            )
            for state, expected in (
                ("ON (NOT VISIBLE)", "PAUSED"),
                ("ON (DELAYED)", "DELAYED"),
                ("ON (STALLED)", "STALLED"),
                ("ERROR", "ERROR"),
            ):
                main._watch_footer_state = state
                overlay.update()
                assert boxes["watch"].value.text() == expected
            main._watch_footer_state = "OFF"
            main.droid_alert.active = False
            main.timer_menu.enabled = main.drop_timers.enabled = False
            overlay.update()
            assert all(b.value.text() == "OFF" for b in boxes.values())
            for scale in (70, 100, 160):
                overlay.set_settings(scale=scale)
                app.processEvents()
                assert overlay.dock.width() == overlay.dock.buttons["stop_btn"].width()
                assert all(b.width() < overlay.dock.width() for b in boxes.values())
                # Only the three timer badges grow; Droid Watch remains compact.
                for box in list(boxes.values())[1:]:
                    assert box.width() >= boxes["watch"].width()
                    assert box.height() >= round(19 * overlay.dock.effective_scale / 100)
                    assert box.value.rendered_text_size()[1] <= box.value.height()
                assert boxes["watch"].height() == round(24 * overlay.dock.effective_scale / 100)
                assert (
                    boxes["watch"].y() - overlay.dock.buttons["stop_btn"].geometry().bottom()
                    > overlay.dock.layout().spacing()
                )

                assert (
                    len({b.value.geometry().center().x() + b.x() for b in list(boxes.values())[1:]})
                    == 1
                )
                assert (
                    len({b.title.geometry().center().x() + b.x() for b in list(boxes.values())[1:]})
                    == 1
                )
                assert all(
                    abs(b.geometry().center().x() - overlay.dock.rect().center().x()) <= 1
                    for b in boxes.values()
                )
                assert boxes["rebirth"].geometry().bottom() < overlay.dock.height()
                assert all(
                    b.title.rendered_text_size()[0] <= b.title.width() for b in boxes.values()
                )
        finally:
            overlay.close()
            main.close()
            app.processEvents()


def test_status_fonts_override_real_dashboard_global_stylesheet():
    from ui_support import load_view

    app = QApplication.instance() or QApplication([])
    previous = app.styleSheet()
    app.setStyleSheet(load_view().STYLE)
    app, main, _, overlay = setup()
    try:
        with patch("droidops.game_button_overlay.place_native", return_value=True):
            for scale in (70, 100, 160):
                overlay.set_settings(scale=scale)
                app.processEvents()
                for box in overlay.dock.status_boxes.values():
                    assert box.title.font().pixelSize() <= round(9 * scale / 100)
                    assert box.value.font().pixelSize() <= round(8.5 * scale / 100)
                    for label in (box.title, box.value):
                        assert box.rect().contains(label.geometry())
                        width, height = label.rendered_text_size()
                        assert 0 < width <= label.width()
                        assert 0 < height <= label.height()
                    # Exercise actual painting with the global stylesheet.
                    assert not box.grab().isNull()
                    if box.stacked:
                        assert box.value.font().pixelSize() < box.title.font().pixelSize()
    finally:
        overlay.close()
        main.close()
        app.setStyleSheet(previous)
        app.processEvents()


def test_status_label_fits_oversized_native_font():
    from droidops.game_button_overlay import FittedStatusLabel
    from PySide6.QtGui import QFont

    app = QApplication.instance() or QApplication([])
    label = FittedStatusLabel("WORLD MISSION TIMER", "WORLD MISSION TIMER")
    label.setFixedSize(62, 14)
    font = QFont("Segoe UI")
    font.setPixelSize(36)
    label.setFont(font)
    label.show()
    app.processEvents()
    try:
        assert label.fontMetrics().horizontalAdvance(label.text()) > label.width()
        width, height = label.rendered_text_size()
        assert 0 < width < label.width()
        assert 0 < height <= label.height()
        assert not label.grab().isNull()
    finally:
        label.close()


def test_gameplay_is_click_through_until_alt_tab_without_hiding_statuses():
    from droidops.game_button_overlay import passthrough_style, alt_tab_style

    assert passthrough_style(0x000C0000, True) == 0x000C0020
    assert passthrough_style(0x000C0020, False) == 0x000C0000
    assert alt_tab_style(0x000C0020) & 0x00000020
    app, main, calls, overlay = setup()
    action = Mock()
    main.start_btn.clicked.connect(action)
    with (
        patch("droidops.game_button_overlay.place_native", return_value=True),
        patch("droidops.game_button_overlay.set_native_passthrough", return_value=True) as native,
    ):
        try:
            overlay.update()
            assert overlay.dock.isVisible() and overlay.dock.mouse_passthrough
            assert overlay.dock.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            native.assert_called_with(overlay.dock, True)
            overlay.invoke("start_btn")
            action.assert_not_called()
            activate_dock(overlay, calls)
            assert not overlay.dock.mouse_passthrough
            assert not overlay.dock.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            native.assert_called_with(overlay.dock, False)
            overlay.dock.buttons["start_btn"].click()
            action.assert_called_once()
            # Focus-only timer relocks clicks immediately without the full poll.
            calls.game = 42
            calls.foreground = 42
            overlay._update_pointer_access()
            assert overlay.dock.mouse_passthrough and overlay.dock.isVisible()
            overlay.invoke("start_btn")
            action.assert_called_once()
            native.assert_called_with(overlay.dock, True)
        finally:
            overlay.close()
            main.close()
            app.processEvents()


def test_overlay_fits_common_resolutions_and_display_scaling():
    from ui_support import load_view

    app, main, calls, overlay = setup()
    previous = app.styleSheet()
    app.setStyleSheet(load_view().STYLE)
    try:
        with patch("droidops.game_button_overlay.place_native", return_value=True):
            for width, height in (
                (1280, 720),
                (1920, 1080),
                (2560, 1440),
                (3440, 1440),
                (3840, 2160),
            ):
                bounds = (-width, 100, 0, height + 100)
                for dpr in (1, 1.25, 1.5, 2):
                    with patch.object(overlay.dock, "devicePixelRatioF", return_value=dpr):
                        for scale in (70, 100, 160):
                            overlay.dock.set_layout(scale, 1000, 500, True)
                            overlay.dock._fit(bounds)
                            app.processEvents()
                            dock_width = round(overlay.dock.width() * dpr)
                            dock_height = round(overlay.dock.height() * dpr)
                            x, y = dock_position(bounds, (dock_width, dock_height))
                            assert x >= bounds[0] and x + dock_width <= bounds[2]
                            assert y >= bounds[1] and y + dock_height <= bounds[3]
                            for box in overlay.dock.status_boxes.values():
                                assert overlay.dock.rect().contains(box.geometry())
                                for label in (box.title, box.value):
                                    assert box.rect().contains(label.geometry())
                                    w, h = label.rendered_text_size()
                                    assert 0 < w <= label.width() and 0 < h <= label.height()
    finally:
        overlay.close()
        main.close()
        app.setStyleSheet(previous)
        app.processEvents()


def test_native_layered_window_pointer_style_when_available():
    import os
    import subprocess
    import sys
    import textwrap
    import pytest

    if os.name != "nt":
        pytest.skip("Requires Windows native window manager")

    # Most UI tests use Qt's offscreen plugin; its synthetic winId is not an
    # HWND. Exercise the actual production dock in a separate Windows Qt
    # process, rather than interpreting the synthetic ID as a native window.
    check = textwrap.dedent(
        """
        import ctypes
        from ctypes import wintypes
        from PySide6.QtWidgets import QApplication, QWidget, QPushButton
        from droidops.game_button_overlay import BUTTONS, GameButtonDock, set_native_passthrough

        app = QApplication([])
        assert app.platformName().lower() == 'windows', app.platformName()
        main = QWidget()
        dock = GameButtonDock({n: QPushButton(title, main) for n, title in BUTTONS}, lambda _: None)
        dock.show()
        app.processEvents()
        try:
            hwnd = int(dock.winId())
            user32 = ctypes.windll.user32
            is_window = user32.IsWindow
            is_window.argtypes = (wintypes.HWND,)
            is_window.restype = wintypes.BOOL
            assert is_window(hwnd), 'Qt must supply a real HWND'
            get_style = user32.GetWindowLongPtrW
            get_style.argtypes = (wintypes.HWND, ctypes.c_int)
            get_style.restype = ctypes.c_ssize_t
            before = get_style(hwnd, -20)
            assert before & 0x80000, hex(before)
            assert set_native_passthrough(dock, True)
            assert get_style(hwnd, -20) & 0x20
            assert get_style(hwnd, -20) & 0x80000
            assert set_native_passthrough(dock, False)
            assert not get_style(hwnd, -20) & 0x20
            assert get_style(hwnd, -20) & 0x80000
            # Confirm the dock's own production focus transitions use the flags.
            dock.set_mouse_passthrough(True)
            app.processEvents()
            assert get_style(hwnd, -20) & 0x20
            dock.set_mouse_passthrough(False)
            app.processEvents()
            assert not get_style(hwnd, -20) & 0x20
        finally:
            dock.close()
            app.processEvents()
        """
    )
    environment = dict(os.environ, QT_QPA_PLATFORM="windows")
    result = subprocess.run(
        [sys.executable, "-c", check],
        env=environment,
        capture_output=True,
        text=True,
        timeout=45,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_f7_shortcut_switches_only_between_game_and_overlay():
    app, main, calls, overlay = setup()
    action = Mock()
    main.start_btn.clicked.connect(action)

    def focus(hwnd):
        calls.foreground = hwnd
        calls.game = 42 if hwnd == 42 else None
        return True

    with (
        patch("droidops.game_button_overlay.place_native", return_value=True),
        patch("droidops.game_button_overlay.request_window_focus", side_effect=focus) as request,
    ):
        try:
            overlay.update()
            assert overlay.dock.mouse_passthrough
            hint = overlay.dock.focus_hint
            assert hint.press.text() == "Press" and hint.keys.text() == "F7 or Alt-Tab in/out"
            assert hint.geometry().bottom() < overlay.dock.buttons["srb_btn"].y()
            assert hint.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            assert overlay.toggle_focus_shortcut()
            request.assert_called_with(int(overlay.dock.winId()))
            assert not overlay.dock.mouse_passthrough
            overlay.dock.buttons["start_btn"].click()
            action.assert_called_once()
            assert overlay.toggle_focus_shortcut()
            request.assert_called_with(42)
            assert overlay.dock.mouse_passthrough
            overlay.dock.buttons["start_btn"].click()
            action.assert_called_once()
            # Focus elsewhere cannot be stolen by the shortcut.
            calls.game = None
            calls.foreground = 999
            request.reset_mock()
            assert not overlay.toggle_focus_shortcut()
            request.assert_not_called()
            # Foreground activation denied by Windows falls back to safe
            # click-through and the existing Alt-Tab workflow.
            calls.game = calls.foreground = 42
            overlay.update()
            request.side_effect = None
            request.return_value = False
            assert not overlay.toggle_focus_shortcut()
            assert overlay.dock.mouse_passthrough
        finally:
            overlay.close()
            main.close()
            app.processEvents()


def test_f7_registration_reserved_only_in_overlay_context():
    app, main, calls, overlay = setup()
    with (
        patch("droidops.game_button_overlay.place_native", return_value=True),
        patch("droidops.game_button_overlay.set_native_passthrough", return_value=True),
        patch("droidops.game_button_overlay.register_focus_hotkey", return_value=True) as register,
        patch("droidops.game_button_overlay.unregister_focus_hotkey") as unregister,
        patch("droidops.game_button_overlay.os", SimpleNamespace(name="nt")),
        patch("droidops.game_button_overlay.ensure_alt_tab_window"),
        patch("droidops.game_button_overlay.physical_position", return_value=(0, 0)),
        patch(
            "droidops.game_button_overlay.physical_size",
            side_effect=lambda w: (w.width(), w.height()),
        ),
        patch("droidops.game_button_overlay.screen_for_game", return_value=None),
    ):
        try:
            overlay.hotkey_filter = (
                object()
            )  # simulate live controller without installing native filter
            overlay.update()
            register.assert_called_once()
            assert overlay.hotkey_registered
            activate_dock(overlay, calls)
            register.assert_called_once()
            assert overlay.hotkey_registered
            calls.game = None
            calls.foreground = 999
            overlay._update_pointer_access()
            unregister.assert_called_once()
            assert not overlay.hotkey_registered
            # An occupied F7 doesn't cause repeated registration attempts.
            calls.game = calls.foreground = 42
            register.return_value = False
            overlay.update()
            assert not overlay.hotkey_registered
            assert overlay.dock.focus_hint.keys.text() == "Alt-Tab in/out"
            overlay.update()
            assert register.call_count == 2
        finally:
            overlay.hotkey_filter = None
            overlay.close()
            main.close()
            app.processEvents()
