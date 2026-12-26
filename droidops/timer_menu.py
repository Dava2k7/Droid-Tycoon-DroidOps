"""Independent settings for the UTC overlay and the on-screen mission clock."""

from .ui_text import tr

from .alert_audio import audio
from .rebirth import RebirthGate, monitor as watch_ready
import threading
import time

from PySide6.QtCore import QObject, QRectF, QSignalBlocker, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)
from .drop_overlay import STYLE
from .drop_timers import countdown_text
from .world_mission import MissionGate, monitor


def panel(parent, title):
    dlg = QDialog(parent)
    dlg.setObjectName("dropSettings")
    dlg.setWindowTitle("DroidOps | " + tr(title))
    dlg.setStyleSheet(
        STYLE
        + """
    QDialog#dropSettings QPushButton { min-height: 26px; padding: 6px 14px; }
    QDialog#dropSettings QLabel#clock { color: #56f5c0; background: #091b1b;
      border: 1px solid #22685e; border-radius: 6px; font: bold 17px 'Consolas'; padding: 11px; }
    QDialog#dropSettings QPushButton#choice { text-align: left; font: bold 16px 'Segoe UI';
      background: #251922; border: 1px solid #784055; border-radius: 6px; padding: 14px; }
    QDialog#dropSettings QPushButton#choice:hover { background: #472034; }
    QDialog#dropSettings QLabel#choiceTitle { color: #fff6f8; font: bold 16px 'Segoe UI'; }
    QDialog#dropSettings QLabel#choiceStatus { color: #e8e5ee; font: bold 14px 'Segoe UI'; }
    QDialog#dropSettings QLabel#choiceWarning { color: #e7b976; font: bold 12px 'Segoe UI'; }
    QDialog#dropSettings QCheckBox#timerSwitch { background: transparent; border: none; padding: 0; margin: 0; }
    """
    )
    dlg.setMinimumWidth(445)
    layout = QVBoxLayout(dlg)
    layout.setContentsMargins(22, 20, 22, 20)
    layout.setSpacing(13)
    heading = QLabel(tr(title))
    heading.setObjectName("dropTitle")
    layout.addWidget(heading)
    return dlg, layout


class TimerSwitch(QCheckBox):
    """Theme-independent pill with a checked position, keyboard focus and accessible state."""

    def __init__(self, title, parent=None):
        super().__init__(parent)
        self.setObjectName("timerSwitch")
        self.setFixedSize(49, 26)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName(tr(f"{title} enabled"))
        self.toggled.connect(self.update)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        on = self.isChecked()
        track = QColor("#26884e" if on else "#44444c")
        edge = QColor("#58bc80" if on else "#777780")
        if self.underMouse():
            track = track.lighter(112)
        painter.setPen(QPen(edge, 1))
        painter.setBrush(track)
        painter.drawRoundedRect(QRectF(0.5, 0.5, 48, 25), 12.5, 12.5)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#f4f9f5" if on else "#b7b7be"))
        painter.drawEllipse(QRectF(27 if on else 4, 4, 18, 18))
        if self.hasFocus():
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor("#f4e8ed"), 1, Qt.PenStyle.DotLine))
            painter.drawRoundedRect(QRectF(1.5, 1.5, 46, 23), 11.5, 11.5)


class TimerChoice(QPushButton):
    """A settings button with a separate, directly actionable switch."""

    def __init__(self, title, parent=None, warning=False):
        super().__init__(parent)
        self.setObjectName("choice")
        self.setMinimumHeight(56)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName(tr(f"{title} settings"))
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 0, 16, 0)
        row.setSpacing(14)
        self.title = QLabel(tr(title), self)
        self.title.setObjectName("choiceTitle")
        self.detail = QLabel(tr(""), self)
        self.detail.setObjectName("choiceWarning" if warning else "choiceStatus")
        self.detail.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        for label in (self.title, self.detail):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.switch = TimerSwitch(title, self)
        row.addWidget(self.title)
        row.addStretch(1)
        row.addWidget(self.detail)
        row.addSpacing(2)
        row.addWidget(self.switch, 0, Qt.AlignmentFlag.AlignVCenter)

    def set_state(self, enabled, detail=""):
        # Reflect state without retriggering application actions.
        with QSignalBlocker(self.switch):
            self.switch.setChecked(bool(enabled))
        self.detail.setText(tr(detail))
        self.switch.setToolTip(tr("Turn off" if enabled else "Turn on"))
        self.setAccessibleDescription(tr(detail))


class TimerMenu(QObject):
    ready_read = Signal(object, object, float, str)
    reading = Signal(object, object, float, str)

    def __init__(self, window, drops):
        super().__init__(window)
        self.window, self.drops = window, drops
        self.settings = window.settings
        self.enabled = str(self.settings.value("worldMission/enabled", False)).lower() in (
            "true",
            "1",
        )
        try:
            self.threshold = max(0, min(5999, int(self.settings.value("worldMission/seconds", 60))))
        except (TypeError, ValueError):
            self.threshold = 60
        self.token = self.clock = self.home = None
        self._home_modeless = False
        self._edit_child = None
        self.rebirth = self.settings.value("rebirth/enabled", False, type=bool)
        self.watcher = self.preview = None
        self.rebirth_gate = RebirthGate()
        self.ready_text = "Waiting for READY!"
        self.ready_read.connect(self.receive_ready)
        if self.rebirth:
            self.start_ready()
        self.last_text = "Looking for the green mission timer"
        self.gate = MissionGate()
        self.reading.connect(self.receive)
        window.drop_btn.clicked.connect(self.open)
        window.timer_status.clicked.connect(self.open)
        self.status()
        if self.enabled:
            self.start()

    def status(self):
        active = []
        if self.drops.enabled:
            active.append("DROPS")
        if self.enabled:
            active.append("MISSION")
        if self.rebirth:
            active.append("REBIRTH")
        self.window.timer_status.setText(tr(" + ".join(active) if active else "TIMERS/ALERTS OFF"))
        self.window.timer_status.setToolTip(
            tr(
                "World Mission • "
                + (self.last_text if self.enabled else "Off")
                + "\nDroid Drop • "
                + ("On" if self.drops.enabled else "Off")
            )
        )
        self.window.timer_status.setToolTip(
            tr(
                self.window.timer_status.toolTip()
                + "\nRebirth · "
                + (self.ready_text if self.rebirth else "Off")
            )
        )
        if self.home:
            self.rebirth_button.set_state(self.rebirth)
            self.mission_button.set_state(self.enabled, countdown_text(self.threshold))
            self.drop_button.set_state(self.drops.enabled)

    def update_watch_status(self):
        if self.home is not None:
            state = self.window._watch_footer_state
            detail = {
                "ON (DELAYED)": "Delayed",
                "ON (STALLED)": "Stalled",
                "ON (NOT VISIBLE)": "Not visible",
                "ERROR": "Error",
            }.get(state, "")
            self.watch_button.set_state(self.window.droid_alert.active, detail)
            self.watch_button.setToolTip(tr(state))

    def set_watch_enabled(self, enabled):
        watch = self.window.droid_alert
        if not enabled:
            watch.stop()
        elif not watch.active:
            if not watch.saved_target() or not watch.enabled_pairs:
                # A first-use switch must not pretend monitoring can start.
                self.update_watch_status()
                if self._home_modeless and self._edit_child is not None:
                    self._edit_child(lambda: watch.configure(self.home, modeless=True))
                else:
                    watch.configure(self.home)
            elif not watch.start_saved():
                self.update_watch_status()
                QMessageBox.information(
                    self.home,
                    tr("Droid Watch"),
                    tr("The scanner could not start. Try again in a moment."),
                )
        self.update_watch_status()

    def set_mission_enabled(self, enabled):
        self.enabled = bool(enabled)
        self.settings.setValue("worldMission/enabled", self.enabled)
        self.settings.sync()
        self.gate = MissionGate()
        if self.enabled:
            self.start()
        else:
            self.stop()
        self.status()

    def set_drop_enabled(self, enabled):
        self.drops.enabled = bool(enabled)
        self.drops.save()
        self.status()

    def set_rebirth_enabled(self, enabled):
        self.rebirth = bool(enabled)
        self.settings.setValue("rebirth/enabled", self.rebirth)
        self.settings.sync()
        if self.rebirth:
            self.start_ready()
        else:
            self.stop_ready()
        self.status()

    def start(self):
        if self.token is not None:
            return
        token = self.token = threading.Event()

        def publish(value, stamp, status):
            if not token.is_set():
                self.reading.emit(token, value, stamp, status)

        def run():
            try:
                monitor(token, publish)
            except Exception:
                publish(None, time.monotonic(), "Capture unavailable. Reopen to retry.")

        threading.Thread(target=run, name="WorldMission", daemon=True).start()

    def stop(self):
        if self.token is not None:
            self.token.set()
            self.token = None
        audio().cancel("mission")
        self.gate = MissionGate()
        self.last_text = "Looking for the green mission timer"

    def receive(self, token, value, stamp, status):
        if token is not self.token or token.is_set() or time.monotonic() - stamp > 2:
            return
        if status.startswith("Capture unavailable"):
            token.set()
            self.token = None
        if value is not None:
            self.last_text = "World mission   " + countdown_text(value)
            if self.enabled and self.gate.observe(value, stamp, self.threshold):
                self.play()
        else:
            self.last_text = status
        self.refresh()

    def refresh(self):
        if self.clock is not None:
            self.clock.setText(tr(self.last_text))
        self.status()

    def play(self):
        audio().enqueue("mission", "world_mission.wav", error=self.sound_error)

    def sound_error(self):
        self.last_text = "Voice unavailable. Check audio output."
        self.refresh()

    def start_ready(self):
        if self.watcher is not None:
            return
        token = self.watcher = threading.Event()

        def publish(state, stamp, status):
            if not token.is_set():
                self.ready_read.emit(token, state, stamp, status)

        def run():
            try:
                watch_ready(token, publish)
            except Exception:
                publish(None, time.monotonic(), "Capture unavailable. Reopen to retry.")

        threading.Thread(target=run, name="Rebirth", daemon=True).start()

    def stop_ready(self):
        if self.watcher:
            self.watcher.set()
            self.watcher = None
        audio().cancel("rebirth", stop=True)
        self.rebirth_gate = RebirthGate()
        self.ready_text = "Waiting for READY!"

    def receive_ready(self, token, state, stamp, status):
        if token is not self.watcher or token.is_set() or time.monotonic() - stamp > 1.5:
            return
        self.ready_text = status
        if status.startswith("Capture unavailable"):
            token.set()
            self.watcher = None
        gate = self.rebirth_gate
        if self.rebirth and gate.observe(state, stamp):
            episode = gate.episode

            def valid():
                return (
                    self.rebirth
                    and gate is self.rebirth_gate
                    and gate.claim(episode, time.monotonic())
                )

            audio().enqueue("rebirth", "rebirth.wav", valid)
        if self.preview is not None:
            self.preview.setText(tr(status))
        self.status()

    def configure_ready(self, *, modeless=False):
        dlg, layout = panel(self.home, "Rebirth Alert")
        self.preview = QLabel(tr(self.ready_text))
        self.preview.setObjectName("clock")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.preview)
        enabled = QCheckBox(tr("Alert me when my base is ready to rebirth"))
        enabled.setChecked(self.rebirth)
        layout.addWidget(enabled)
        info = QLabel(
            tr(
                "Keep the green READY! text visible at the bottom centre of Fortnite. "
                "You will hear one alert straight away and one more after a minute if it is still visible. "
                "This preview checks the game even when alerts are off."
            )
        )
        info.setWordWrap(True)
        layout.addWidget(info)
        actions = QHBoxLayout()
        back, test, save = (
            QPushButton(tr("Back")),
            QPushButton(tr("Test voice")),
            QPushButton(tr("Save")),
        )
        back.clicked.connect(dlg.reject)
        test.clicked.connect(lambda: audio().enqueue("preview", "rebirth.wav"))
        save.clicked.connect(dlg.accept)
        for button in (back, test, save):
            actions.addWidget(button)
        layout.addLayout(actions)
        self.start_ready()

        def finish(result):
            if result:
                self.rebirth = enabled.isChecked()
                self.settings.setValue("rebirth/enabled", self.rebirth)
                self.settings.sync()
            self.preview = None
            if self.rebirth:
                self.start_ready()
            else:
                self.stop_ready()
            self.status()
            dlg.deleteLater()

        if modeless:
            dlg.setWindowModality(Qt.WindowModality.NonModal)
            dlg.finished.connect(finish)
            dlg.show()
            return dlg
        finish(dlg.exec())

    def open(self, *, modeless=False, panel_parent=None):
        dlg, layout = panel(
            panel_parent if panel_parent is not None else self.window, "Timers/Alerts"
        )
        self.home = dlg
        self._home_modeless = modeless
        self.watch_button = TimerChoice("Droid Watch", dlg, warning=True)
        self.mission_button = TimerChoice("World Mission Timer", dlg)
        self.drop_button = TimerChoice("Droid Drop Timer", dlg)
        self.rebirth_button = TimerChoice("Rebirth Alert", dlg)

        child = None

        def close_child():
            nonlocal child
            if child is not None:
                prior, child = child, None
                try:
                    if prior.isVisible():
                        prior.reject()
                except RuntimeError:
                    pass

        def edit(opener):
            nonlocal child
            close_child()
            child = opener()
            self.status()
            self.update_watch_status()
            if child is not None:
                child.finished.connect(lambda *_: (self.status(), self.update_watch_status()))

        self._edit_child = edit
        self.watch_button.clicked.connect(
            lambda: edit(lambda: self.window.droid_alert.configure(dlg, modeless=modeless))
        )
        self.rebirth_button.clicked.connect(
            lambda: edit(lambda: self.configure_ready(modeless=modeless))
        )
        self.mission_button.clicked.connect(
            lambda: edit(lambda: self.configure_mission(modeless=modeless))
        )
        self.drop_button.clicked.connect(
            lambda: edit(lambda: self.drops.configure(modeless=modeless, parent=dlg))
        )
        for button, handler in (
            (self.watch_button, self.set_watch_enabled),
            (self.mission_button, self.set_mission_enabled),
            (self.drop_button, self.set_drop_enabled),
            (self.rebirth_button, self.set_rebirth_enabled),
        ):
            button.switch.toggled.connect(handler)
            layout.addWidget(button)
        close = QPushButton(tr("Close"))
        close.clicked.connect(dlg.accept)
        layout.addWidget(close, 0, Qt.AlignmentFlag.AlignRight)
        self.status()
        self.update_watch_status()

        def cleanup(*_):
            close_child()
            self.home = None
            self._home_modeless = False
            self._edit_child = None
            dlg.deleteLater()

        if modeless:
            dlg.setWindowModality(Qt.WindowModality.NonModal)
            dlg.finished.connect(cleanup)
            dlg.show()
            return dlg
        try:
            dlg.exec()
        finally:
            cleanup()

    def configure_mission(self, *, modeless=False):
        dlg, layout = panel(self.home, "World Mission Timer")
        self.clock = QLabel(tr(self.last_text))
        self.clock.setObjectName("clock")
        self.clock.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.clock)
        enabled = QCheckBox(tr("Speak once per mission countdown"))
        enabled.setChecked(self.enabled)
        layout.addWidget(enabled)
        row = QHBoxLayout()
        row.addWidget(QLabel(tr("Alert with")))
        minutes, seconds = QSpinBox(), QSpinBox()
        for spin, limit, unit, value in (
            (minutes, 99, "min", self.threshold // 60),
            (seconds, 59, "sec", self.threshold % 60),
        ):
            spin.setRange(0, limit)
            spin.setSuffix(" " + unit)
            spin.setAccessibleName(tr("Alert " + unit))
            spin.setValue(value)
            row.addWidget(spin)
        row.addWidget(QLabel(tr("remaining")))
        layout.addLayout(row)
        info = QLabel(
            tr(
                "Keep the green globe and countdown visible in Fortnite. "
                "DroidOps checks the game window while this preview is open or the alert is on. "
                "If the timer is already below your setting, the next confirmed tick triggers the alert."
            )
        )
        info.setWordWrap(True)
        layout.addWidget(info)
        actions = QHBoxLayout()
        back, test, save = (
            QPushButton(tr("Back")),
            QPushButton(tr("Test voice")),
            QPushButton(tr("Save")),
        )
        back.clicked.connect(dlg.reject)
        test.clicked.connect(self.play)
        save.clicked.connect(dlg.accept)
        for button in (back, test, save):
            actions.addWidget(button)
        layout.addLayout(actions)
        self.start()

        def finish(result):
            if result:
                threshold = minutes.value() * 60 + seconds.value()
                if threshold != self.threshold or self.enabled != enabled.isChecked():
                    self.gate = MissionGate()
                self.enabled, self.threshold = enabled.isChecked(), threshold
                self.settings.setValue("worldMission/enabled", self.enabled)
                self.settings.setValue("worldMission/seconds", self.threshold)
                self.settings.sync()
            self.clock = None
            if not self.enabled:
                self.stop()
            else:
                self.start()
            self.status()
            dlg.deleteLater()

        if modeless:
            dlg.setWindowModality(Qt.WindowModality.NonModal)
            dlg.finished.connect(finish)
            dlg.show()
            return dlg
        finish(dlg.exec())

    def close(self):
        self.stop()
        self.stop_ready()
        for key in ("mission", "preview", "credit"):
            audio().cancel(key, stop=True)
