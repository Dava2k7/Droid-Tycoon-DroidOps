"""Independent settings for the UTC overlay and the on-screen mission clock."""

from .alert_audio import audio
from .rebirth import RebirthGate, monitor as watch_ready
import threading
import time

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QLabel,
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
    dlg.setWindowTitle("DroidOps | " + title)
    dlg.setStyleSheet(
        STYLE
        + """
    QDialog#dropSettings QPushButton { min-height: 26px; padding: 6px 14px; }
    QDialog#dropSettings QLabel#clock { color: #56f5c0; background: #091b1b;
      border: 1px solid #22685e; border-radius: 6px; font: bold 17px 'Consolas'; padding: 11px; }
    QDialog#dropSettings QPushButton#choice { text-align: left; font: bold 16px 'Segoe UI';
      background: #251922; border: 1px solid #784055; border-radius: 6px; padding: 14px; }
    QDialog#dropSettings QPushButton#choice:hover { background: #472034; }
    """
    )
    dlg.setMinimumWidth(445)
    layout = QVBoxLayout(dlg)
    layout.setContentsMargins(22, 20, 22, 20)
    layout.setSpacing(13)
    heading = QLabel(title)
    heading.setObjectName("dropTitle")
    layout.addWidget(heading)
    return dlg, layout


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
        self.window.timer_status.setText(" + ".join(active) if active else "TIMERS/ALERTS OFF")
        self.window.timer_status.setToolTip(
            "World Mission • "
            + (self.last_text if self.enabled else "Off")
            + "\nDroid Drop • "
            + ("On" if self.drops.enabled else "Off")
        )
        self.window.timer_status.setToolTip(
            self.window.timer_status.toolTip()
            + "\nRebirth · "
            + (self.ready_text if self.rebirth else "Off")
        )
        if self.home:
            self.rebirth_button.setText(
                "Rebirth Alert                 " + ("ON" if self.rebirth else "OFF")
            )
            self.mission_button.setText(
                "World Mission Timer     "
                + ("ON   " + countdown_text(self.threshold) if self.enabled else "OFF")
            )
            self.drop_button.setText(
                "Droid Drop Timer          " + ("ON" if self.drops.enabled else "OFF")
            )

    def update_watch_status(self):
        if self.home is not None:
            state = self.window._watch_footer_state
            self.watch_button.setText(f"Droid Watch                  {state}")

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
            self.clock.setText(self.last_text)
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
            self.preview.setText(status)
        self.status()

    def configure_ready(self):
        dlg, layout = panel(self.home, "Rebirth Alert")
        self.preview = QLabel(self.ready_text)
        self.preview.setObjectName("clock")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.preview)
        enabled = QCheckBox("Alert me when my base is ready to rebirth")
        enabled.setChecked(self.rebirth)
        layout.addWidget(enabled)
        info = QLabel(
            "Keep the green READY! text visible at the bottom centre of Fortnite. "
            "You will hear one alert straight away and one more after a minute if it is still visible. "
            "This preview checks the game even when alerts are off."
        )
        info.setWordWrap(True)
        layout.addWidget(info)
        actions = QHBoxLayout()
        back, test, save = QPushButton("Back"), QPushButton("Test voice"), QPushButton("Save")
        back.clicked.connect(dlg.reject)
        test.clicked.connect(lambda: audio().enqueue("preview", "rebirth.wav"))
        save.clicked.connect(dlg.accept)
        for button in (back, test, save):
            actions.addWidget(button)
        layout.addLayout(actions)
        self.start_ready()
        if dlg.exec():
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

    def open(self):
        dlg, layout = panel(self.window, "Timers/Alerts")
        self.home = dlg
        self.mission_button = QPushButton()
        self.drop_button = QPushButton()
        self.rebirth_button = QPushButton()
        self.watch_button = QPushButton()
        self.watch_button.setAccessibleName("Droid Watch settings")
        self.watch_button.clicked.connect(lambda: self.window.droid_alert.configure(dlg))
        self.rebirth_button.clicked.connect(self.configure_ready)
        for button in (
            self.watch_button,
            self.mission_button,
            self.drop_button,
            self.rebirth_button,
        ):
            button.setObjectName("choice")
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            layout.addWidget(button)
        self.mission_button.clicked.connect(self.configure_mission)

        def edit_drops():
            self.drops.configure()
            self.status()

        self.drop_button.clicked.connect(edit_drops)
        close = QPushButton("Close")
        close.clicked.connect(dlg.accept)
        layout.addWidget(close, 0, Qt.AlignmentFlag.AlignRight)
        self.status()
        self.update_watch_status()
        try:
            dlg.exec()
        finally:
            self.home = None
            dlg.deleteLater()

    def configure_mission(self):
        dlg, layout = panel(self.home, "World Mission Timer")
        self.clock = QLabel(self.last_text)
        self.clock.setObjectName("clock")
        self.clock.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.clock)
        enabled = QCheckBox("Speak once per mission countdown")
        enabled.setChecked(self.enabled)
        layout.addWidget(enabled)
        row = QHBoxLayout()
        row.addWidget(QLabel("Alert with"))
        minutes, seconds = QSpinBox(), QSpinBox()
        for spin, limit, unit, value in (
            (minutes, 99, "min", self.threshold // 60),
            (seconds, 59, "sec", self.threshold % 60),
        ):
            spin.setRange(0, limit)
            spin.setSuffix(" " + unit)
            spin.setAccessibleName("Alert " + unit)
            spin.setValue(value)
            row.addWidget(spin)
        row.addWidget(QLabel("remaining"))
        layout.addLayout(row)
        info = QLabel(
            "Keep the green globe and countdown visible in Fortnite. "
            "DroidOps checks the game window while this preview is open or the alert is on. "
            "If the timer is already below your setting, the next confirmed tick triggers the alert."
        )
        info.setWordWrap(True)
        layout.addWidget(info)
        actions = QHBoxLayout()
        back, test, save = QPushButton("Back"), QPushButton("Test voice"), QPushButton("Save")
        back.clicked.connect(dlg.reject)
        test.clicked.connect(self.play)
        save.clicked.connect(dlg.accept)
        for button in (back, test, save):
            actions.addWidget(button)
        layout.addLayout(actions)
        self.start()
        if dlg.exec():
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

    def close(self):
        self.stop()
        self.stop_ready()
        for key in ("mission", "preview", "credit"):
            audio().cancel(key, stop=True)
