"""Test the actual rendered checkboxes instead of relying on Windows defaults."""

import pytest

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QStyle,
    QStyleFactory,
    QStyleOptionButton,
    QVBoxLayout,
)

from droidops.checkbox_style import alert_checkbox_style
from droidops.drop_overlay import STYLE


@pytest.mark.parametrize("style_name", ["Fusion", "Windows"])
@pytest.mark.parametrize("dark_palette", [True, False])
@pytest.mark.parametrize("dialog_name", ["dropSettings", "rareDroidAlarm"])
def test_alert_boxes_render_visible_and_toggle(style_name, dark_palette, dialog_name):
    app = QApplication.instance() or QApplication([])
    if style_name not in QStyleFactory.keys():
        pytest.skip(f"{style_name} unavailable")
    original_style = app.style().objectName()
    original_palette = app.palette()
    try:
        app.setStyle(style_name)
        palette = QPalette()
        dark, light = QColor("#111219"), QColor("#ffffff")
        palette.setColor(QPalette.ColorRole.Window, dark if dark_palette else light)
        palette.setColor(QPalette.ColorRole.WindowText, light if dark_palette else dark)
        palette.setColor(QPalette.ColorRole.Base, dark if dark_palette else light)
        palette.setColor(QPalette.ColorRole.Text, light if dark_palette else dark)
        app.setPalette(palette)
        dlg = QDialog()
        dlg.setObjectName(dialog_name)
        dlg.setStyleSheet(
            STYLE
            if dialog_name == "dropSettings"
            else "QDialog#rareDroidAlarm { background: #18151a; }" + alert_checkbox_style()
        )
        row = QVBoxLayout(dlg)
        box = QCheckBox("Speak once per mission countdown")
        row.addWidget(box)
        dlg.show()
        app.processEvents()
        opt = QStyleOptionButton()
        box.initStyleOption(opt)
        rect = box.style().subElementRect(QStyle.SubElement.SE_CheckBoxIndicator, opt, box)
        assert rect.width() >= 16 and rect.height() >= 16
        assert box.rect().contains(rect)

        def pixels():
            app.processEvents()
            pixmap = box.grab()
            img = pixmap.toImage()
            dpr = pixmap.devicePixelRatio()
            return [
                img.pixelColor(int(x * dpr), int(y * dpr))
                for x in range(rect.left(), rect.right() + 1)
                for y in range(rect.top(), rect.bottom() + 1)
            ]

        unchecked = pixels()
        assert sum(c.red() > 150 and c.green() > 130 and c.blue() > 140 for c in unchecked) >= 40
        QTest.mouseClick(box, Qt.MouseButton.LeftButton, pos=rect.center())
        assert box.isChecked()
        checked = pixels()
        assert sum(c.red() > 120 and c.green() < 100 and c.blue() < 150 for c in checked) >= 40
        assert sum(c.red() > 235 and c.green() > 235 and c.blue() > 235 for c in checked) >= 6
        QTest.keyClick(box, Qt.Key.Key_Space)
        assert not box.isChecked()
        dlg.close()
    finally:
        app.setStyle(original_style)
        app.setPalette(original_palette)
