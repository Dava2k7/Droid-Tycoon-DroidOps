"""Optional, session-only credit target. Only the GUI thread can request shutdown."""

import math
import os
from pathlib import Path
import subprocess
import threading
import time

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)

from .credit_target import (
    BalanceScan,
    CONFIRMATIONS,
    UNIT_NAMES,
    WARNING_SECONDS,
    Target,
    credits,
    monitor_balance,
    parse_target,
)
from .resources import asset_path


def request_shutdown():
    if os.environ.get("DROIDOPS_HEALTH_CHECK"):
        raise RuntimeError("Shutdown disabled during diagnostics.")
    # The cancellable countdown runs in DroidOps. Only request Windows
    # shutdown once it expires, then force-close apps that could block it.
    exe = Path(os.environ["SystemRoot"]) / "System32" / "shutdown.exe"
    subprocess.run(
        [str(exe), "/s", "/f", "/t", "0"],
        check=True,
        timeout=5,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )


STYLE = """
QDialog#credit { background: #111219; }
QDialog#credit QLabel { font: 14px 'Segoe UI'; color: #c6c4ce; }
QDialog#credit QLabel#title { font: bold 24px 'Bahnschrift'; color: #fff6f8; }
QDialog#credit QLabel#tag { font: bold 12px 'Consolas'; color: #ff879e; }
QDialog#credit QLabel#balance {
  font: bold 23px 'Consolas'; color: #ffd886; padding: 12px 14px;
  background: #201e22; border: 1px solid #574332; border-radius: 6px;
}
QDialog#credit QLabel#state { font: bold 15px 'Segoe UI'; color: #ff9bad; }
QDialog#credit QLineEdit, QDialog#credit QComboBox {
  background: #0c0d11; color: #fff6f8; border: 1px solid #65525c;
  border-radius: 5px; padding: 8px; font: bold 19px 'Consolas'; min-height: 24px;
}
QDialog#credit QLineEdit:focus, QDialog#credit QComboBox:focus {border-color: #ff7193;}
QDialog#credit QComboBox QAbstractItemView {color: white; background: #24232c;}
QDialog#credit QPushButton { font: bold 14px 'Segoe UI'; padding: 8px 16px; min-height: 24px; }
QDialog#credit QPushButton#arm { background: #ac1839; border: 1px solid #f45976; color: white; }
QDialog#credit QPushButton#arm:hover { background: #c82045; }
"""


class CreditDialog(QDialog):
    reading = Signal(object, object, float, str)
    state_changed = Signal(bool, str)

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("credit")
        self.setWindowTitle("DroidOps | Credit Target | Live reader")
        self.setStyleSheet(STYLE)
        self.setFixedWidth(516)
        self.target = None
        self.session = None
        self.armed_at = 0
        layout = QVBoxLayout(self)
        layout.setContentsMargins(25, 22, 25, 24)
        layout.setSpacing(11)

        def label(text, name=""):
            item = QLabel(text)
            item.setObjectName(name)
            item.setWordWrap(True)
            layout.addWidget(item)
            return item

        label("CREDIT TARGET    /    PC SHUTDOWN", "tag")
        label("Shut down at a credit balance", "title")
        label("LIVE GAME BALANCE", "tag")
        self.balance = label("Looking for Fortnite", "balance")
        self.preview = label("")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setFixedHeight(56)
        self.preview.setText("The gold icon and white digits will appear here.")
        layout.addSpacing(3)
        label("Target amount and unit")
        fields = QHBoxLayout()
        self.amount = QLineEdit()
        self.amount.setAccessibleName("Target amount")
        self.amount.setPlaceholderText("e.g. 1.70")
        self.amount.setMaxLength(64)
        self.unit = QComboBox()
        self.unit.setAccessibleName("Credit unit")
        self.unit.setStyleSheet(
            f'QComboBox::down-arrow {{ image: url("{asset_path("chevron.png").as_posix()}");'
            " width: 16px; height: 16px; }"
        )
        for marker, name in UNIT_NAMES.items():
            self.unit.addItem(f"{marker}  –  {name}" if marker else name, marker)
        self.unit.setCurrentIndex(self.unit.findData("Qt"))
        self.unit.setFixedWidth(244)
        fields.addWidget(self.amount, 1)
        fields.addWidget(self.unit)
        layout.addLayout(fields)
        self.equivalent = label("Each unit is 1,000 times the one before it.")
        self.amount.textChanged.connect(self._preview_target)
        self.unit.currentIndexChanged.connect(self._preview_target)
        self.amount.editingFinished.connect(self._normalise)
        self.state = label("Preview only. Shutdown is off.", "state")
        self.state.setMinimumHeight(44)
        label(
            "Save your work first. After three readings at or above the target, "
            "you have 60 seconds to cancel before Windows forces apps to close. "
            "F8 also stops automation and cancels shutdown."
        )
        layout.addSpacing(4)
        row = QHBoxLayout()
        self.dismiss = QPushButton("Close")
        self.action = QPushButton("Arm PC shutdown")
        self.action.setObjectName("arm")
        for button in (self.dismiss, self.action):
            button.setAutoDefault(False)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            row.addWidget(button)
        layout.addLayout(row)
        self.dismiss.clicked.connect(self._dismiss)
        self.action.clicked.connect(self._toggle)
        self.reading.connect(self._receive)
        self.watchdog = QTimer(self)
        self.watchdog.setInterval(250)
        self.watchdog.timeout.connect(self._check_time)

    def open_panel(self):
        self.show()
        self.raise_()
        self.activateWindow()
        if self.session is not None:
            return
        token = self.session = threading.Event()
        self.balance.setText("Looking for Fortnite")
        self.preview.setText("Checking the lower-left corner of Fortnite.")

        def scan():
            def publish(result, stamp):
                if not token.is_set():
                    self.reading.emit(token, result, stamp, "")

            try:
                monitor_balance(token, publish)
            except Exception:
                if not token.is_set():
                    self.reading.emit(token, None, time.monotonic(), "Capture unavailable")

        threading.Thread(target=scan, name="CreditTarget", daemon=True).start()
        self.watchdog.start()

    def _preview_target(self):
        try:
            _, _, value = parse_target(self.amount.text(), self.unit.currentData())
        except ValueError:
            self.equivalent.setText("Enter a number and choose the credit unit.")
        else:
            self.equivalent.setText(f"Your target  •  {value:,} credits")

    def _normalise(self):
        try:
            amount, unit, _ = parse_target(self.amount.text(), self.unit.currentData())
        except ValueError:
            return
        self.unit.setCurrentIndex(self.unit.findData(unit))
        self.amount.setText(amount)

    def _toggle(self):
        if self.target:
            self.cancel()
            return
        if not self.session:
            self.open_panel()
        try:
            self._normalise()
            _, _, value = parse_target(self.amount.text(), self.unit.currentData())
        except ValueError as exc:
            self.state.setText(str(exc))
            return
        self.armed_at = time.monotonic()
        self.target = Target(value)
        self.amount.setEnabled(False)
        self.unit.setEnabled(False)
        self.action.setText("Cancel shutdown")
        self.dismiss.setText("Watch in background")
        self.state.setText("Armed. Waiting for the target.")
        self.state_changed.emit(True, "TARGET ARMED")

    def cancel(self, message="Cancelled. Shutdown is off."):
        self.target = None
        self.amount.setEnabled(True)
        self.unit.setEnabled(True)
        self.action.setText("Arm PC shutdown")
        self.dismiss.setText("Close")
        self.dismiss.setEnabled(True)
        self.state.setText(message)
        self.state_changed.emit(False, "CREDIT TARGET")
        if not self.isVisible():
            self._end_scan()

    def _end_scan(self):
        self.watchdog.stop()
        if self.session:
            self.session.set()
            self.session = None

    def _dismiss(self):
        if self.target:
            self.hide()
        else:
            self.reject()

    def reject(self):
        self.cancel("Preview only. Shutdown is off.")
        self._end_scan()
        super().reject()

    def _receive(self, token, result, stamp, error):
        if token is None or token is not self.session:
            return
        now = time.monotonic()
        if error:
            self.balance.setText(error)
            self.preview.clear()
            self.cancel("Shutdown off. Reopen Credit Target to retry.")
            self._end_scan()
            return
        status = "Waiting for credits"
        if now - stamp > 2:
            result = BalanceScan(None, "Reading delayed")
        if isinstance(result, BalanceScan):
            status = result.status
            if result.preview:
                image = QImage(result.preview, 288, 56, 288 * 3, QImage.Format.Format_RGB888)
                self.preview.setPixmap(QPixmap.fromImage(image.copy()))
            else:
                self.preview.setText(
                    {
                        "Credit area covered": "Move other windows away from the gold icon and balance.",
                        "Fortnite not visible": "Open or restore the Fortnite window.",
                        "Blank game capture": "Try Fortnite in windowed fullscreen mode.",
                        "Gold icon not found": "Make sure the gold credit icon is on screen.",
                    }.get(status, "Waiting for a fresh game frame.")
                )
            result = result.result
        self.balance.setText(f"{result[0]} {result[1] or 'credits'}" if result else status)
        if not self.target or stamp <= self.armed_at:
            return
        value = credits(*result, reading=True) if result else None
        previous = self.target.deadline
        if self.target.observe(value, stamp):
            self.cancel("Requesting Windows shutdown.")
            self._end_scan()
            self.parent().stop()
            try:
                request_shutdown()
            except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
                self.state.setText(f"Shutdown failed. {exc}")
            return
        if self.target.deadline is None:
            self.dismiss.setEnabled(True)
            self.state_changed.emit(True, "TARGET ARMED" if result else "NO READING")
            if self.target.count:
                self.state.setText(f"Checking target  •  {self.target.count} of {CONFIRMATIONS}")
            elif result:
                self.state.setText("Armed. Balance below target.")
            else:
                self.state.setText(f"Armed. {status}. Countdown paused.")
        elif previous is None:
            # Start the warning from when it is actually shown, not the frame time.
            self.target.deadline = now + WARNING_SECONDS
            self.dismiss.setEnabled(False)
            self.showNormal()
            self.raise_()
            QApplication.alert(self, 60000)
            from .alert_audio import audio

            target = self.target
            audio().enqueue(
                "credit", None, lambda: self.target is target and target.deadline is not None
            )
            self._check_time()

    def _check_time(self):
        if not self.target or self.target.deadline is None:
            return
        now = time.monotonic()
        if now - self.target.last > 3:
            self.cancel("Credit readings stopped. Shutdown cancelled.")
            return
        seconds = max(0, math.ceil(self.target.deadline - now))
        self.state.setText(
            f"Forced shutdown in {seconds} seconds. Use Cancel shutdown or press F8."
        )
        self.state_changed.emit(True, f"SHUTDOWN  {seconds}s")
