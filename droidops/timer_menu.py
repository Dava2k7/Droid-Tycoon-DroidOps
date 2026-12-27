"""Independent settings for the UTC overlay and the on-screen mission clock."""

from .ui_text import tr, fit_dialog_height

from .alert_audio import audio
from .rebirth import RebirthGate, monitor as watch_ready
import threading
import time
import math
import subprocess
from .credit_target import BalanceScan, monitor_balance, WARNING_SECONDS
from .lobby_detection import LobbyGuard, LobbyScan, MAX_GAP
from .shutdown_overlay import ShutdownOverlay, watch_protection
from .credit_dialog import request_shutdown

from PySide6.QtCore import QObject, QRectF, QSignalBlocker, Qt, Signal, QTimer
from PySide6.QtGui import QColor, QPainter, QPen, QIntValidator
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFrame,
    QApplication,
    QLineEdit,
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


_SHUTDOWN_UI = {
    "en": (
        "Shutdown in",
        "Days",
        "Hours",
        "Minutes",
        "ARMED • {0} remaining",
        "Shutdown on timer expiry or confirmed Fortnite lobby. 60-second cancel warning. F8 cancels.",
        "Cancel the armed Credit Target first.",
        "Enter a shutdown duration above zero.",
        "SHUTDOWN TIMER COMPLETE",
        "PC shutdown in {0}s",
        "Shutdown failed.",
    ),
    "es": (
        "Apagar en",
        "Días",
        "Horas",
        "Minutos",
        "ACTIVO • quedan {0}",
        "Apagado al terminar el tiempo o confirmar el lobby. Aviso de 60 s. F8 cancela.",
        "Cancela primero el objetivo de créditos.",
        "Introduce una duración mayor que cero.",
        "TEMPORIZADOR FINALIZADO",
        "Apagado en {0}s",
        "Error de apagado.",
    ),
    "fr": (
        "Arrêt dans",
        "Jours",
        "Heures",
        "Minutes",
        "ACTIF • reste {0}",
        "Arrêt à la fin du délai ou au salon confirmé. Préavis de 60 s. F8 annule.",
        "Annulez d’abord l’objectif de crédits.",
        "Entrez une durée supérieure à zéro.",
        "MINUTEUR TERMINÉ",
        "Arrêt du PC dans {0}s",
        "Échec de l’arrêt.",
    ),
    "de": (
        "Herunterfahren in",
        "Tage",
        "Stunden",
        "Minuten",
        "AKTIV • noch {0}",
        "Herunterfahren bei Ablauf oder bestätigter Lobby. 60 s Warnung. F8 bricht ab.",
        "Zuerst das Credit-Ziel abbrechen.",
        "Eine Dauer größer als null eingeben.",
        "TIMER ABGELAUFEN",
        "PC aus in {0}s",
        "Herunterfahren fehlgeschlagen.",
    ),
    "pt-BR": (
        "Desligar em",
        "Dias",
        "Horas",
        "Minutos",
        "ATIVO • faltam {0}",
        "Desliga ao fim do tempo ou lobby confirmado. Aviso de 60 s. F8 cancela.",
        "Cancele primeiro a meta de créditos.",
        "Insira uma duração superior a zero.",
        "TEMPORIZADOR CONCLUÍDO",
        "PC desliga em {0}s",
        "Falha no desligamento.",
    ),
    "it": (
        "Spegni tra",
        "Giorni",
        "Ore",
        "Minuti",
        "ATTIVO • restano {0}",
        "Spegne allo scadere del tempo o lobby confermata. Avviso di 60 s. F8 annulla.",
        "Annulla prima l’obiettivo crediti.",
        "Inserisci una durata maggiore di zero.",
        "TIMER TERMINATO",
        "Spegnimento tra {0}s",
        "Spegnimento non riuscito.",
    ),
}


def _shutdown_text(i, *args):
    from .locale import current_language

    return _SHUTDOWN_UI.get(current_language(), _SHUTDOWN_UI["en"])[i].format(*args)


class TimedShutdown(QObject):
    """A session-only, explicitly armed duration and independent lobby guard."""

    reading = Signal(object, object, float, str)
    voice_ready = Signal(object, str, object)
    changed = Signal()

    def __init__(self, dashboard, parent=None):
        super().__init__(parent)
        self.dashboard = dashboard
        self.duration = (0, 0, 0)
        self.end = None
        self.warning_end = None
        self.warning_reason = None
        self.last_tick = None
        self.token = None
        self.armed_event = threading.Event()
        self.lobby_input_pause = threading.Event()
        self.lobby = None
        self.bounds = None
        self.protected = ()
        self.status_text = "OFF"
        self.overlay = ShutdownOverlay(self.cancel)
        self.clock = QTimer(self)
        self.clock.setInterval(250)
        self.clock.timeout.connect(self.tick)
        self.reading.connect(self.receive)
        self.voice_ready.connect(self._play_voice)

    @property
    def active(self):
        return self.end is not None

    def arm(self, days, hours, minutes):
        if self.active:
            return False
        if self.dashboard.credit_dialog.target is not None:
            self.status_text = _shutdown_text(6)
            self.changed.emit()
            return False
        if not (0 <= days <= 30 and 0 <= hours <= 23 and 0 <= minutes <= 59):
            self.status_text = _shutdown_text(7)
            self.changed.emit()
            return False
        seconds = days * 86400 + hours * 3600 + minutes * 60
        if not seconds:
            self.status_text = _shutdown_text(7)
            self.changed.emit()
            return False
        self.duration = (days, hours, minutes)
        now = time.monotonic()
        self.end = now + seconds
        self.warning_end = self.warning_reason = None
        self.last_tick = now
        self.lobby = LobbyGuard(WARNING_SECONDS)
        self.lobby_input_pause.clear()
        self.bounds = None
        self.protected = ()
        self.armed_event.set()
        token = self.token = threading.Event()

        def scan():
            try:
                monitor_balance(
                    token,
                    lambda result, stamp: (
                        self.reading.emit(token, result, stamp, "") if not token.is_set() else None
                    ),
                    self.armed_event,
                )
            except Exception:
                if not token.is_set():
                    self.reading.emit(token, None, time.monotonic(), "Capture unavailable")

        threading.Thread(target=scan, name="TimedShutdownLobby", daemon=True).start()
        self.clock.start()
        self.tick()
        return True

    def _cancel_audio(self):
        app = QApplication.instance()
        if app is not None and hasattr(app, "_alert_audio"):
            app._alert_audio.cancel("timed-lobby", stop=True)
            app._alert_audio.cancel("timed-expiry", stop=True)

    def cancel(self):
        was_active = self.active
        self.end = self.warning_end = self.warning_reason = None
        self.clock.stop()
        if self.token is not None:
            self.token.set()
            self.token = None
        self.armed_event.clear()
        self.lobby = None
        if self.lobby_input_pause.is_set():
            stop = getattr(self.dashboard, "stop_auto_scrap", None)
            if callable(stop):
                stop()
        self.lobby_input_pause.clear()
        self.overlay.hide()
        self._cancel_audio()
        self.status_text = "OFF"
        if was_active:
            self.changed.emit()

    def _voice(self, event):
        token = self.token

        def render():
            try:
                from .lobby_audio import render_alert

                clip = render_alert(event)
            except (OSError, ValueError):
                clip = None
            if token is not None and not token.is_set():
                self.voice_ready.emit(token, event, clip)

        threading.Thread(target=render, name="TimedShutdownVoice", daemon=True).start()

    def _play_voice(self, token, event, clip):
        if token is not self.token or not self.active:
            return

        def valid():
            return (
                token is self.token
                and self.active
                and (
                    self.warning_reason == "lobby"
                    if event == "recognised"
                    else self.lobby and self.lobby.warned and self.warning_reason is None
                )
            )

        if valid():
            audio().enqueue("timed-lobby", clip, valid)

    def receive(self, token, result, stamp, error):
        if token is not self.token or not self.active:
            return
        now = time.monotonic()
        if error or now - stamp > 2:
            return
        if not isinstance(result, BalanceScan):
            return
        self.bounds = result.game_bounds
        scan = result.lobby or LobbyScan()
        self.protected = scan.protected
        if self.lobby.last is not None and stamp <= self.lobby.last:
            return
        has_balance = result.result is not None
        if has_balance and self.warning_reason != "timer":
            self.lobby_input_pause.clear()
        elif scan.valid_frame and scan.recognised and self.lobby.play_seen:
            self.lobby_input_pause.set()
        was_warning = self.lobby.deadline is not None
        event = self.lobby.observe(has_balance, scan, stamp)
        if was_warning and self.lobby.deadline is None and self.warning_reason == "lobby":
            self._clear_warning()
        if event == "recognised" and self.warning_reason is None:
            self._begin_warning("lobby", now)
            self.lobby.deadline = self.warning_end
            self._voice(event)
        elif event == "not_detected" and self.warning_reason is None:
            self._voice(event)
        # LobbyGuard's "shutdown" event is not itself sufficient: the GUI
        # countdown, fresh lobby state and visible cancel UI must also pass.
        self.tick()

    def _clear_warning(self):
        self.warning_end = self.warning_reason = None
        self.overlay.hide()
        self._cancel_audio()

    def _begin_warning(self, reason, now):
        self.warning_reason = reason
        self.warning_end = now + WARNING_SECONDS
        self.lobby_input_pause.set()
        if reason == "timer":
            self._cancel_audio()
            audio().enqueue(
                "timed-expiry", None, lambda: self.active and self.warning_reason == "timer"
            )
        QApplication.alert(self.dashboard, 60000)

    def _show_warning(self, seconds):
        lobby = self.warning_reason == "lobby"
        protected = self.protected
        watch = getattr(self.dashboard, "droid_alert", None)
        if watch is not None:
            try:
                from .droid_alert import WATCH_MARGIN

                protected = tuple(protected) + watch_protection(
                    self.bounds, watch.saved_target(), WATCH_MARGIN
                )
            except (AttributeError, RuntimeError, ValueError):
                pass
        shown = self.overlay.present(seconds, lobby, self.bounds, protected)
        self.overlay.reason.setText(tr("LOBBY MENU RECOGNISED") if lobby else _shutdown_text(8))
        if not shown:
            screen = self.dashboard.screen() or QApplication.primaryScreen()
            if screen is None:
                return False
            self.overlay.adjustSize()
            self.overlay.move(screen.availableGeometry().center() - self.overlay.rect().center())
            self.overlay.show()
        return self.overlay.isVisible()

    def tick(self):
        if not self.active:
            return
        now = time.monotonic()
        gap = now - self.last_tick if self.last_tick is not None else 0
        self.last_tick = now
        if self.warning_reason == "lobby" and (
            not self.lobby
            or self.lobby.last is None
            or now - self.lobby.last > MAX_GAP
            or self.lobby.deadline is None
        ):
            self._clear_warning()
        if self.warning_reason is None and now >= self.end:
            self._begin_warning("timer", now)
        previous_status = self.status_text
        if self.warning_end is not None:
            self.lobby_input_pause.set()
            # A stalled/suspended GUI must show a fresh warning, not shut down
            # immediately on resume.
            if gap > 5:
                self.warning_end = now + WARNING_SECONDS
                if self.warning_reason == "lobby":
                    self.lobby.deadline = self.warning_end
                    self.lobby.fired = False
            seconds = max(0, math.ceil(self.warning_end - now))
            visible = self._show_warning(seconds)
            self.status_text = _shutdown_text(9, seconds)
            if not visible:
                self.warning_end = now + WARNING_SECONDS
                if self.warning_reason == "lobby":
                    self.lobby.deadline = self.warning_end
                    self.lobby.fired = False
            elif seconds == 0:
                self.cancel()
                self.dashboard.stop()
                try:
                    request_shutdown()
                except (OSError, RuntimeError, subprocess.SubprocessError):
                    self.status_text = _shutdown_text(10)
                    self.changed.emit()
                return
        else:
            self.status_text = _shutdown_text(4, _shutdown_duration(self.end - now))
        if self.active and self.status_text != previous_status:
            self.changed.emit()


def _shutdown_duration(seconds):
    seconds = max(0, math.ceil(seconds))
    days, rem = divmod(seconds, 86400)
    hours, rem = divmod(rem, 3600)
    mins, secs = divmod(rem, 60)
    parts = []
    if days:
        parts.append(f"{days}d")
    if hours:
        parts.append(f"{hours}hr")
    if mins:
        parts.append(f"{mins}m")
    if not days and not hours:
        parts.append(f"{secs}s")
    return " ".join(parts) or "0s"


class ShutdownTimerChoice(QFrame):
    def __init__(self, controller, parent):
        super().__init__(parent)
        self.controller = controller
        self.setObjectName("shutdownChoice")
        self.setStyleSheet(
            "QFrame#shutdownChoice {background:#251922;border:1px solid #784055;border-radius:6px;}"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 16, 10)
        layout.setSpacing(7)
        row = QHBoxLayout()
        title = QLabel(_shutdown_text(0))
        title.setObjectName("choiceTitle")
        row.addWidget(title)
        row.addStretch(1)
        self.switch = TimerSwitch("Shutdown timer", self)
        row.addWidget(self.switch)
        layout.addLayout(row)
        fields = QHBoxLayout()
        fields.setSpacing(8)
        self.boxes = []
        for text, value, cap in zip(
            (_shutdown_text(1), _shutdown_text(2), _shutdown_text(3)),
            controller.duration,
            (30, 23, 59),
        ):
            col = QVBoxLayout()
            col.setSpacing(3)
            caption = QLabel(tr(text))
            caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
            col.addWidget(caption)
            spin = QLineEdit(str(value))
            spin.setValidator(QIntValidator(0, cap, spin))
            spin.setMaxLength(2)
            spin.setAlignment(Qt.AlignmentFlag.AlignCenter)
            spin.setAccessibleName(text)
            spin.setFixedHeight(36)
            spin.setStyleSheet(
                "QLineEdit { background:#171820;color:#fff6f8;border:1px solid #675260;border-radius:4px;padding:3px;font:bold 16px Consolas;} QLineEdit:read-only {color:#e2d1d8;}"
            )
            col.addWidget(spin)
            fields.addLayout(col, 1)
            self.boxes.append(spin)
        layout.addLayout(fields)
        layout.addSpacing(5)
        self.state = QLabel()
        self.state.setStyleSheet("color:#68e1a1;font:bold 13px Segoe UI;")
        self.state.setWordWrap(True)
        self.state.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.state.setMinimumHeight(25)
        self.state.setContentsMargins(0, 4, 0, 0)
        layout.addWidget(self.state)
        note = QLabel(_shutdown_text(5))
        note.setWordWrap(True)
        note.setStyleSheet("color:#dcb77f;font:12px Segoe UI;")
        note.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(note)
        self.switch.toggled.connect(self.toggle)
        for spin in self.boxes:
            spin.textChanged.connect(self._store_duration)
        controller.changed.connect(self.refresh)
        self.refresh()

    def _store_duration(self, *_):
        if not self.controller.active:
            self.controller.duration = tuple(int(spin.text() or 0) for spin in self.boxes)

    def toggle(self, enabled):
        if enabled:
            self.controller.arm(*(int(spin.text() or 0) for spin in self.boxes))
        else:
            self.controller.cancel()
        self.refresh()

    def refresh(self):
        active = self.controller.active
        with QSignalBlocker(self.switch):
            self.switch.setChecked(active)
        for box in self.boxes:
            box.setReadOnly(active)
        self.state.setText(tr(self.controller.status_text))


class TimerMenu(QObject):
    ready_read = Signal(object, object, float, str)
    reading = Signal(object, object, float, str)

    def __init__(self, window, drops):
        super().__init__(window)
        self.window, self.drops = window, drops
        self.timed_shutdown = TimedShutdown(window, self)
        self.timed_shutdown.changed.connect(self._timed_status)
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

    def _timed_status(self):
        self.window.stop_btn.setEnabled(
            self.window.running
            or self.timed_shutdown.active
            or self.window.credit_dialog.target is not None
        )
        self.status()

    def status(self):
        active = []
        if self.drops.enabled:
            active.append("DROPS")
        if self.enabled:
            active.append("MISSION")
        if self.rebirth:
            active.append("REBIRTH")
        if self.timed_shutdown.active:
            from .locale import current_language

            active.append(
                {
                    "en": "SHUTDOWN",
                    "es": "APAGADO",
                    "fr": "ARRÊT",
                    "de": "ABSCHALTEN",
                    "pt-BR": "DESLIGAR",
                    "it": "SPEGNI",
                }.get(current_language(), "SHUTDOWN")
            )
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
        if self.timed_shutdown.active:
            self.window.timer_status.setToolTip(
                self.window.timer_status.toolTip() + "\n" + tr(self.timed_shutdown.status_text)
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
        shutdown = ShutdownTimerChoice(self.timed_shutdown, dlg)
        layout.addWidget(shutdown)
        close = QPushButton(tr("Close"))
        close.clicked.connect(dlg.accept)
        layout.addWidget(close, 0, Qt.AlignmentFlag.AlignRight)
        fit_dialog_height(dlg)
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
        self.timed_shutdown.cancel()
        self.stop()
        self.stop_ready()
        for key in ("mission", "preview", "credit"):
            audio().cancel(key, stop=True)
