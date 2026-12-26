import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QSettings, QRect
from PySide6.QtGui import QFontMetricsF, QPalette
from PySide6.QtWidgets import QApplication, QDialog, QLabel, QVBoxLayout
from droidops.locale import LANGUAGES, current_language, set_language
from droidops.ui_text import fit_dialog_height, load_installed_language, tr
from ui_support import load_view


@pytest.fixture(autouse=True)
def reset_language():
    yield
    set_language("en")


def test_install_locale_is_only_startup_source(tmp_path, monkeypatch):
    from droidops import ui_text

    monkeypatch.setattr(ui_text, "__file__", str(tmp_path / "droidops" / "ui_text.py"))
    monkeypatch.setattr(ui_text.sys, "frozen", False, raising=False)
    assert load_installed_language() == "en"
    (tmp_path / "installed-language.txt").write_bytes(b"pt-BR\r\n")
    assert load_installed_language() == current_language() == "pt-BR"
    (tmp_path / "installed-language.txt").write_bytes(b"bad\r\n")
    assert load_installed_language() == "en"


@pytest.mark.parametrize("lang", LANGUAGES)
def test_all_languages_preserve_controller_data_and_shutdown_state(lang, monkeypatch, tmp_path):
    view = load_view()
    qt = QApplication.instance() or QApplication([])
    qt.setStyleSheet(view.STYLE)
    set_language(lang)
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    monkeypatch.setattr(view, "QSettings", lambda *args: settings)
    monkeypatch.setattr(view.Clicker, "poll_hotkey", lambda self: None)
    monkeypatch.setattr(
        view.Clicker, "dashboard_available_geometry", lambda self: QRect(0, 0, 1920, 1040)
    )
    window = view.Clicker()
    window.game_buttons.locate_game = lambda: None
    window.drop_timers.game_window = lambda: None
    try:
        window.show()
        qt.processEvents()
        assert current_language() == lang
        assert window.control.currentData() == "Right Trigger"
        assert window.control.currentText() == tr("Right Trigger")
        assert window.credit_btn.text() == tr("CREDIT TARGET")
        assert window.stop_btn.text() == tr("F8  ·  STOP")
        for n, control in enumerate(view.CONTROLS):
            assert window.control.itemData(n) == control
            assert window.control.itemText(n) == tr(control)
        window._watch_footer_state = "OFF"
        window.update_alarm_button("Off")
        assert tr("OFF") in window.watch_status_info_text_btn.text()
        assert window.credit_dialog.action.text() == tr("Arm PC shutdown")
        assert "60" in tr("Forced shutdown in 60 seconds. Use Cancel shutdown or press F8.")
        assert window.dashboard_root.width() == 1080
        for area, dpr in (
            (QRect(0, 0, 1280, 680), 1),
            (QRect(0, 0, 1536, 824), 1.25),
            (QRect(0, 0, 1920, 1040), 1),
            (QRect(0, 0, 1920, 1040), 2),
        ):
            window.fit_dashboard_to_rect(area, dpr)
            qt.processEvents()
            assert area.contains(window.geometry())
            assert not window.grab().isNull()
        for field in (window.config_title, window.config_manual, window.hint_label, window.badge):
            assert (
                QFontMetricsF(field.font(), field).horizontalAdvance(field.text())
                <= field.width() + 2
            )
        dock = window.game_buttons.dock
        dock._fit((0, 0, 1920, 1080))
        dock.show()
        qt.processEvents()
        assert dock.buttons["credit_btn"].text() == tr("CREDIT TARGET")
        dock.status_boxes["watch"].set_state("DELAYED")
        assert dock.status_boxes["watch"].state == "DELAYED"
        assert dock.status_boxes["watch"].value.text() == tr("DELAYED")
        for box in dock.status_boxes.values():
            painted_w, painted_h = box.title.rendered_text_size()
            assert painted_w <= box.title.width()
            assert painted_h <= box.title.height()
        dock.hide()
        # Internal session type remains tied to a stable English identifier
        # through locale-matched display values.
        window.running = True
        window.count_label.setText(tr("PULSES SENT"))
        assert window.game_buttons._auto_scrap_running()
        window.count_label.setText(tr("CLAIM ATTEMPTS"))
        assert not window.game_buttons._auto_scrap_running()
        window.running = False
    finally:
        window.close()
        window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        qt.processEvents()


def test_short_localized_dialog_scroll_preserves_controls():
    app = QApplication.instance() or QApplication([])
    dialog = QDialog()
    layout = QVBoxLayout(dialog)
    labels = [QLabel(str(i)) for i in range(10)]
    for label in labels:
        label.setMinimumHeight(70)
        layout.addWidget(label)
    dialog.setMinimumSize(400, 760)
    fit_dialog_height(dialog, 600)
    dialog.show()
    app.processEvents()
    try:
        assert dialog.height() <= 556
        scroll = dialog._i18n_scroll
        assert scroll.verticalScrollBar().maximum() > 0
        # Dark foreground text must never be painted onto the light platform
        # default QScrollArea viewport or content palette.
        for surface in (scroll.viewport(), scroll.widget()):
            assert surface.palette().color(QPalette.ColorRole.Base).lightness() < 60
            assert surface.palette().color(QPalette.ColorRole.WindowText).lightness() > 180
        assert all(dialog.isAncestorOf(label) for label in labels)
    finally:
        dialog.close()


@pytest.mark.parametrize("lang", tuple(x for x in LANGUAGES if x != "en"))
def test_critical_warning_translations_present(lang):
    set_language(lang)
    for value in (
        "PC shutdown in 60s",
        "Forced shutdown in 60 seconds. Use Cancel shutdown or press F8.",
        "Lobby menu recognised. Shutdown in 60 seconds. Cancel or press F8.",
        "Cancel shutdown",
        "Lobby menu not detected. Shutdown remains armed.",
        "Droid Watch cannot see the notification area. Keep Fortnite visible.",
    ):
        translated = tr(value)
        assert translated != value
        if "60" in value:
            assert "60" in translated
        if "F8" in value:
            assert "F8" in translated


def test_repeated_resize_of_scroll_dialog_keeps_original_controls():
    app = QApplication.instance() or QApplication([])
    dialog = QDialog()
    layout = QVBoxLayout(dialog)
    label = QLabel("Éléments correctement alignés / Eingabe überprüfen")
    label.setMinimumSize(680, 800)
    layout.addWidget(label)
    fit_dialog_height(dialog, 800, 1000)
    dialog.show()
    app.processEvents()
    scroll = dialog._i18n_scroll
    fit_dialog_height(dialog, 580, 580)
    app.processEvents()
    try:
        assert dialog._i18n_scroll is scroll
        assert dialog.height() <= 536
        assert dialog.width() <= 556
        assert scroll.verticalScrollBar().maximum() > 0
        assert scroll.horizontalScrollBar().maximum() > 0
        assert dialog.isAncestorOf(label)
        # Returning to a larger monitor should make more content visible.
        fit_dialog_height(dialog, 1060, 1400)
        app.processEvents()
        assert dialog.width() > 556
        assert dialog.height() > 536
    finally:
        dialog.close()
