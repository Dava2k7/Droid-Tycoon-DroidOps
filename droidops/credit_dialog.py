"""Optional, session-only credit target. Only the GUI thread can request shutdown."""

from .ui_text import tr, fit_dialog_height
from .locale import current_language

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
from .lobby_detection import LobbyGuard, LobbyScan, MAX_GAP
from .shutdown_overlay import ShutdownOverlay, watch_protection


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
    lobby_audio_ready = Signal(object, str, object)

    def __init__(self, parent):
        super().__init__(parent)
        self.dashboard = parent
        self.setObjectName("credit")
        self.setWindowTitle(tr("DroidOps | Credit Target | Live reader"))
        self.setStyleSheet(STYLE)
        self.setFixedWidth(516)
        self.target = None
        self.session = None
        self.armed_at = 0
        self.armed_event = threading.Event()
        self.lobby = None
        self.game_bounds = None
        self.lobby_protected = ()
        self.shutdown_overlay = ShutdownOverlay(lambda: self.cancel())
        self.lobby_audio_ready.connect(self._play_lobby_audio)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(25, 22, 25, 24)
        layout.setSpacing(11)

        def label(text, name=""):
            item = QLabel(tr(text))
            item.setObjectName(name)
            item.setWordWrap(True)
            layout.addWidget(item)
            return item

        label(tr("CREDIT TARGET    /    PC SHUTDOWN"), "tag")
        label(tr("Shut down at a credit balance"), "title")
        label(tr("LIVE GAME BALANCE"), "tag")
        self.balance = label(tr("Looking for Fortnite"), "balance")
        self.preview = label(tr(""))
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setFixedHeight(56)
        self.preview.setText(tr("The gold icon and white digits will appear here."))
        layout.addSpacing(3)
        label(tr("Target amount and unit"))
        fields = QHBoxLayout()
        self.amount = QLineEdit()
        self.amount.setAccessibleName(tr("Target amount"))
        self.amount.setPlaceholderText(tr("e.g. 1.70"))
        self.amount.setMaxLength(64)
        self.unit = QComboBox()
        self.unit.setAccessibleName(tr("Credit unit"))
        self.unit.setStyleSheet(
            f'QComboBox::down-arrow {{ image: url("{asset_path("chevron.png").as_posix()}");'
            " width: 16px; height: 16px; }"
        )
        for marker, name in UNIT_NAMES.items():
            self.unit.addItem(tr(f"{marker}  –  {name}" if marker else name), marker)
        self.unit.setCurrentIndex(self.unit.findData("Qt"))
        self.unit.setFixedWidth(276)
        fields.addWidget(self.amount, 1)
        fields.addWidget(self.unit)
        layout.addLayout(fields)
        self.equivalent = label(tr("Each unit is 1,000 times the one before it."))
        self.amount.textChanged.connect(self._preview_target)
        self.unit.currentIndexChanged.connect(self._preview_target)
        self.amount.editingFinished.connect(self._normalise)
        self.state = label(tr("Preview only. Shutdown is off."), "state")
        self.state.setMinimumHeight(44)
        warning = label(
            tr(
                "Save your work first. After three readings at or above the target, "
                "you have 60 seconds to cancel before Windows forces apps to close. "
                "A confirmed return to the lobby also starts the cancellable warning. "
                "Closing this window keeps an armed target watching in the background. "
                "F8 stops automation and cancels shutdown."
            )
        )
        # The shutdown warning is safety-critical. A wrapped label's default
        # size hint can underestimate its height on a narrow dialog.
        warning.ensurePolished()
        warning.setMinimumHeight(warning.heightForWidth(466) + 6)
        layout.addSpacing(4)
        row = QHBoxLayout()
        self.dismiss = QPushButton(tr("Close"))
        self.action = QPushButton(tr("Arm PC shutdown"))
        self.action.setObjectName("arm")
        for button in (self.dismiss, self.action):
            button.setAutoDefault(False)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            row.addWidget(button)
        layout.addLayout(row)
        self.dismiss.clicked.connect(self._dismiss)
        self.action.clicked.connect(self._toggle)
        self.reading.connect(self._receive)
        # Reserve enough vertical room for three lines of countdown/state text.
        self.state.ensurePolished()
        self.state.setMinimumHeight(max(44, self.state.fontMetrics().lineSpacing() * 3 + 4))
        self.adjustSize()
        self.watchdog = QTimer(self)
        self.watchdog.setInterval(250)
        self.watchdog.timeout.connect(self._check_time)

    def open_panel(self, *, overlay_parent=None):
        owner = overlay_parent if overlay_parent is not None else self.dashboard
        if self.parentWidget() is not owner:
            self.setParent(owner, Qt.WindowType.Dialog)
            if overlay_parent is None:
                self.move(owner.frameGeometry().center() - self.rect().center())
        if current_language() != "en":
            fit_dialog_height(self)
        self.show()
        self.raise_()
        self.activateWindow()
        if self.session is not None:
            return self
        token = self.session = threading.Event()
        self.balance.setText(tr("Looking for Fortnite"))
        self.preview.setText(tr("Checking the lower-left corner of Fortnite."))

        def scan():
            def publish(result, stamp):
                if not token.is_set():
                    self.reading.emit(token, result, stamp, "")

            try:
                monitor_balance(token, publish, self.armed_event)
            except Exception:
                if not token.is_set():
                    self.reading.emit(token, None, time.monotonic(), "Capture unavailable")

        threading.Thread(target=scan, name="CreditTarget", daemon=True).start()
        self.watchdog.start()
        return self

    def _preview_target(self):
        try:
            _, _, value = parse_target(self.amount.text(), self.unit.currentData())
        except ValueError:
            self.equivalent.setText(tr("Enter a number and choose the credit unit."))
        else:
            self.equivalent.setText(tr(f"Your target  •  {value:,} credits"))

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
            self.state.setText(tr(str(exc)))
            return
        self.armed_at = time.monotonic()
        self.target = Target(value)
        self.lobby = LobbyGuard(WARNING_SECONDS)
        self.armed_event.set()
        self.amount.setEnabled(False)
        self.unit.setEnabled(False)
        self.action.setText(tr("Cancel shutdown"))
        self.dismiss.setText(tr("Watch in background"))
        self.state.setText(tr("Armed. Waiting for the target."))
        self.state_changed.emit(True, "TARGET ARMED")

    def cancel(self, message="Cancelled. Shutdown is off."):
        self.target = None
        self.armed_event.clear()
        self.lobby = None
        self._cancel_lobby_audio()
        self.shutdown_overlay.hide()
        self.amount.setEnabled(True)
        self.unit.setEnabled(True)
        self.action.setText(tr("Arm PC shutdown"))
        self.dismiss.setText(tr("Close"))
        self.dismiss.setEnabled(True)
        self.state.setText(tr(message))
        self.state_changed.emit(False, "CREDIT TARGET")
        if not self.isVisible():
            self._end_scan()

    def _cancel_lobby_audio(self):
        app = QApplication.instance()
        if app is not None and hasattr(app, "_alert_audio"):
            app._alert_audio.cancel("lobby-guard", stop=True)

    def _queue_lobby_audio(self, event):
        from .lobby_audio import render_alert

        guard = self.lobby
        self._cancel_lobby_audio()

        def render():
            try:
                clip = render_alert(event)
            except (OSError, ValueError):
                clip = None
            self.lobby_audio_ready.emit(guard, event, clip)

        threading.Thread(target=render, name="LobbyVoice", daemon=True).start()

    def _play_lobby_audio(self, guard, event, clip):
        if guard is None or guard is not self.lobby:
            return
        from .alert_audio import audio

        def valid():
            return guard is self.lobby and (
                guard.deadline is not None
                if event == "recognised"
                else guard.warned and guard.deadline is None
            )

        if valid():
            audio().enqueue("lobby-guard", clip, valid)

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

    def closeEvent(self, event):
        # The window X is navigation, not an explicit shutdown cancellation.
        # The dashboard's own closeEvent calls reject() directly to disarm.
        if self.target is not None:
            self.hide()
            event.ignore()
            return
        super().closeEvent(event)

    def keyPressEvent(self, event):
        if self.target is not None and event.key() == Qt.Key.Key_Escape:
            self.hide()
            event.accept()
            return
        super().keyPressEvent(event)

    def reject(self):
        self.cancel("Preview only. Shutdown is off.")
        self._end_scan()
        super().reject()

    def _receive(self, token, result, stamp, error):
        if token is None or token is not self.session:
            return
        now = time.monotonic()
        if error:
            self.balance.setText(tr(error))
            self.preview.clear()
            self.cancel("Shutdown off. Reopen Credit Target to retry.")
            self._end_scan()
            return
        status = "Waiting for credits"
        lobby_scan = None
        if now - stamp > 2:
            result = BalanceScan(None, "Reading delayed")
        if isinstance(result, BalanceScan):
            lobby_scan = result.lobby
            self.game_bounds = result.game_bounds
            self.lobby_protected = lobby_scan.protected if lobby_scan else ()
            status = result.status
            if result.preview:
                image = QImage(result.preview, 288, 56, 288 * 3, QImage.Format.Format_RGB888)
                self.preview.setPixmap(QPixmap.fromImage(image.copy()))
            else:
                self.preview.setText(
                    tr(
                        {
                            "Credit area covered": "Move other windows away from the gold icon and balance.",
                            "Fortnite not visible": "Open or restore the Fortnite window.",
                            "Blank game capture": "Try Fortnite in windowed fullscreen mode.",
                            "Gold icon not found": "Make sure the gold credit icon is on screen.",
                        }.get(status, "Waiting for a fresh game frame.")
                    )
                )
            result = result.result
        self.balance.setText(tr(f"{result[0]} {result[1] or 'credits'}" if result else status))
        if not self.target or stamp <= self.armed_at:
            return
        value = credits(*result, reading=True) if result else None
        previous = self.target.deadline
        lobby_event = None
        if self.lobby is not None:
            old_deadline, old_warned = self.lobby.deadline, self.lobby.warned
            lobby_event = self.lobby.observe(value is not None, lobby_scan or LobbyScan(), stamp)
            if (old_deadline is not None and self.lobby.deadline is None) or (
                old_warned and not self.lobby.warned
            ):
                self._cancel_lobby_audio()
        if self.target.observe(value, stamp) or lobby_event == "shutdown":
            self.cancel("Requesting Windows shutdown.")
            self._end_scan()
            self.dashboard.stop()
            try:
                request_shutdown()
            except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
                self.state.setText(tr(f"Shutdown failed. {exc}"))
            return
        if lobby_event == "recognised":
            self.lobby.deadline = now + WARNING_SECONDS
            self.dismiss.setEnabled(False)
            self._show_warning(WARNING_SECONDS, True)
            QApplication.alert(self, 60000)
            self._queue_lobby_audio(lobby_event)
        elif lobby_event == "not_detected":
            self._queue_lobby_audio(lobby_event)
            QApplication.alert(self, 30000)
        if self.lobby and self.lobby.deadline is not None:
            self._check_time()
            return
        if self.target.deadline is None:
            self.shutdown_overlay.hide()
            self.dismiss.setEnabled(True)
            self.state_changed.emit(True, "TARGET ARMED" if result else "NO READING")
            if self.target.count:
                self.state.setText(
                    tr(f"Checking target  •  {self.target.count} of {CONFIRMATIONS}")
                )
            elif result:
                self.state.setText(tr("Armed. Balance below target."))
            elif self.lobby and self.lobby.confirmed_since is not None:
                self.state.setText(tr("Confirming lobby menu. Shutdown remains armed."))
            elif self.lobby and self.lobby.warned:
                self.state.setText(tr("Lobby menu not detected. Shutdown remains armed."))
                self.state_changed.emit(True, "LOBBY NOT DETECTED")
            else:
                self.state.setText(tr(f"Armed. {status}. Countdown paused."))
        elif previous is None:
            # Start the warning from when it is actually shown, not the frame time.
            self.target.deadline = now + WARNING_SECONDS
            self.dismiss.setEnabled(False)
            self._show_warning(WARNING_SECONDS, False)
            QApplication.alert(self, 60000)
            from .alert_audio import audio

            target = self.target
            audio().enqueue(
                "credit", None, lambda: self.target is target and target.deadline is not None
            )
            self._check_time()

    def _show_warning(self, seconds, lobby):
        protected = self.lobby_protected
        watch = getattr(self.dashboard, "droid_alert", None)
        if watch is not None:
            try:
                from .droid_alert import WATCH_MARGIN

                protected = tuple(protected) + watch_protection(
                    self.game_bounds, watch.saved_target(), WATCH_MARGIN
                )
            except (AttributeError, RuntimeError, ValueError):
                pass
        if not self.shutdown_overlay.present(seconds, lobby, self.game_bounds, protected):
            if not self.isVisible():
                self.showNormal()
                self.raise_()

    def _check_time(self):
        if not self.target:
            return
        now = time.monotonic()
        if self.lobby and self.lobby.deadline is not None:
            if now - self.lobby.last > MAX_GAP:
                self.lobby.deadline = self.lobby.confirmed_since = None
                self._cancel_lobby_audio()
                self.shutdown_overlay.hide()
                self.dismiss.setEnabled(True)
                self.state.setText(
                    tr("Lobby reading lost. Shutdown warning cancelled; still armed.")
                )
                self.state_changed.emit(True, "TARGET ARMED")
                return
            seconds = max(0, math.ceil(self.lobby.deadline - now))
            self._show_warning(seconds, True)
            self.state.setText(
                tr(f"Lobby menu recognised. Shutdown in {seconds} seconds. Cancel or press F8.")
            )
            self.state_changed.emit(True, f"SHUTDOWN  {seconds}s")
            return
        if self.target.deadline is None:
            return
        if now - self.target.last > 3:
            self.cancel("Credit readings stopped. Shutdown cancelled.")
            return
        seconds = max(0, math.ceil(self.target.deadline - now))
        self._show_warning(seconds, False)
        self.state.setText(
            tr(f"Forced shutdown in {seconds} seconds. Use Cancel shutdown or press F8.")
        )
        self.state_changed.emit(True, f"SHUTDOWN  {seconds}s")
