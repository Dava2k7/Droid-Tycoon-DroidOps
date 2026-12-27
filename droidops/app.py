"""Droid Tycoon DroidOps — automation, missions and visual droid monitoring."""

from .ui_text import tr, load_installed_language
from .locale import current_language

import os
import sys
import time
import math
import threading
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

from PySide6.QtCore import (
    QEasingCurve,
    QVariantAnimation,
    Qt,
    QTimer,
    Signal,
    QObject,
    QRect,
    QRectF,
    QPoint,
    QPointF,
    QSize,
    QEvent,
    QSettings,
    QUrl,
)
from PySide6.QtGui import (
    QColor,
    QIcon,
    QPixmap,
    QImage,
    QDesktopServices,
    QPainter,
    QPen,
    QFont,
    QFontMetricsF,
    QFontDatabase,
    QRadialGradient,
    QLinearGradient,
    QPainterPath,
)
from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QComboBox,
    QCheckBox,
    QSpinBox,
    QAbstractSpinBox,
    QFrame,
    QMessageBox,
    QSizePolicy,
    QDialog,
    QFormLayout,
    QGraphicsView,
    QGraphicsScene,
)

if os.name != "nt":
    raise SystemExit("This application requires Windows.")

import ctypes

from .droid_alert import DroidAlert, FortniteVisibility, client_area
from .drop_overlay import DropTimers
from .timer_menu import TimerMenu
from .playtime_reward import RewardNudge
from .pickaxe_guard import PickaxeGuard
from .credit_dialog import CreditDialog, dashboard_credit_forecast
from .game_button_overlay import GameButtonOverlay, timed_shutdown_readout
from .cb23_turn import run_right_stick_turn
from .xinput_status import TurnObservation
from .resources import asset_path
from .srb_reference import close_references, open_reference_menu


user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
user32.GetForegroundWindow.restype = ctypes.c_void_p
user32.GetWindowTextW.argtypes = (ctypes.c_void_p, ctypes.POINTER(ctypes.c_wchar), ctypes.c_int)
user32.GetWindowThreadProcessId.argtypes = (ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong))
user32.mouse_event.argtypes = (
    ctypes.c_ulong,
    ctypes.c_long,
    ctypes.c_long,
    ctypes.c_ulong,
    ctypes.c_size_t,
)
user32.mouse_event.restype = None
kernel32.OpenProcess.argtypes = (ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong)
kernel32.OpenProcess.restype = ctypes.c_void_p
kernel32.QueryFullProcessImageNameW.argtypes = (
    ctypes.c_void_p,
    ctypes.c_ulong,
    ctypes.POINTER(ctypes.c_wchar),
    ctypes.POINTER(ctypes.c_ulong),
)
kernel32.CloseHandle.argtypes = (ctypes.c_void_p,)
VK_F8 = 0x77
VK_F9 = 0x78
VK_F10 = 0x79  # Test the saved CB-23 left turn from inside Fortnite.
NUDGE_INTERVAL = 15.0
NUDGE_HOLD = 0.035
NUDGE_STRENGTH = 0.60
CB23_RESTART_DELAY = 10
CB23_FOCUS_TIMEOUT = 30
CB23_TURN_QUIET_TIME = 1.0
PICKAXE_STARTUP_GRACE = 1.25
APP_USER_MODEL_ID = "DaneVanzino.DroidTycoonAutoClickerV1"
CONTROLS = [
    "Right Trigger",
    "Left Trigger",
    "A",
    "B",
    "X",
    "Y",
    "Right Bumper",
    "Left Bumper",
    "D-Pad Up",
    "D-Pad Down",
    "D-Pad Left",
    "D-Pad Right",
    "Start",
    "Back",
    "Left Stick Click",
    "Right Stick Click",
]


def controller_buttons(vg):
    return {
        "A": vg.XUSB_BUTTON.XUSB_GAMEPAD_A,
        "B": vg.XUSB_BUTTON.XUSB_GAMEPAD_B,
        "X": vg.XUSB_BUTTON.XUSB_GAMEPAD_X,
        "Y": vg.XUSB_BUTTON.XUSB_GAMEPAD_Y,
        "Left Bumper": vg.XUSB_BUTTON.XUSB_GAMEPAD_LEFT_SHOULDER,
        "Right Bumper": vg.XUSB_BUTTON.XUSB_GAMEPAD_RIGHT_SHOULDER,
        "D-Pad Up": vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_UP,
        "D-Pad Down": vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_DOWN,
        "D-Pad Left": vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_LEFT,
        "D-Pad Right": vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_RIGHT,
        "Start": vg.XUSB_BUTTON.XUSB_GAMEPAD_START,
        "Back": vg.XUSB_BUTTON.XUSB_GAMEPAD_BACK,
        "Left Stick Click": vg.XUSB_BUTTON.XUSB_GAMEPAD_LEFT_THUMB,
        "Right Stick Click": vg.XUSB_BUTTON.XUSB_GAMEPAD_RIGHT_THUMB,
    }


def resource(name):
    return asset_path(name)


@dataclass(frozen=True)
class CB23Settings:
    wait_seconds: int = 1110
    turn_ms: int = 500
    down_steps: int = 6
    interact: str = "X"
    hold_ms: int = 650
    select: str = "A"
    confirm: str = "None"
    camera_input: str = "Right Stick"
    mouse_counts: int = 450
    nudge_return_ms: int = 45


def cb23_setting_key(key):
    # CB-23 is a different menu row. Keep the previous timing and controller bindings.
    if key in ("down_steps", "camera_input", "mouse_counts", "nudge_return_ms"):
        return f"cb23/{key}"
    return f"stellar/{key}"


def is_fortnite_window(window):
    if not window:
        return False
    pid = ctypes.c_ulong()
    user32.GetWindowThreadProcessId(window, ctypes.byref(pid))
    process = kernel32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
    if process:
        try:
            path = ctypes.create_unicode_buffer(1024)
            length = ctypes.c_ulong(len(path))
            if kernel32.QueryFullProcessImageNameW(process, 0, path, ctypes.byref(length)):
                name = Path(path.value).name.casefold()
                if name.startswith("fortniteclient-"):
                    return True
        finally:
            kernel32.CloseHandle(process)
    title = ctypes.create_unicode_buffer(256)
    user32.GetWindowTextW(window, title, len(title))
    return title.value.strip().casefold() == "fortnite"


def foreground_fortnite():
    window = user32.GetForegroundWindow()
    return window if is_fortnite_window(window) else None


class MissionFocusLost(Exception):
    pass


class Events(QObject):
    count = Signal(int)
    trace_edge = Signal(bool, float)
    finished = Signal(str)
    tested = Signal(str)
    error = Signal(str)
    mission_status = Signal(str)


class ArtworkWidget(QWidget):
    """The supplied droid artwork with a subtle animated chest glow."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(370)
        # Keep the original pixels; QIcon.pixmap(380, 330) would rasterise the
        # artwork at 1x and let Windows enlarge it on high-DPI monitors.
        self.pixmap = QPixmap(str(resource("hero_droid.png")))
        self.phase = 0.0
        self._started_at = time.monotonic()
        self._scaled_art = None
        self._scaled_art_key = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.advance)
        self.timer.start(90)

    def advance(self):
        if not self.isVisible() or self.window().isMinimized():
            return
        self.phase = ((time.monotonic() - self._started_at) * (0.095 / 0.055)) % (2 * math.pi)
        self.update()

    def resizeEvent(self, event):
        self._scaled_art = None
        self._scaled_art_key = None
        super().resizeEvent(event)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        art_h = min(self.height(), self.width() * self.pixmap.height() / self.pixmap.width())
        art_w = art_h * self.pixmap.width() / self.pixmap.height()
        # Fit the full supplied droid without distortion and centre its image.
        x = (self.width() - art_w) / 2
        y = (self.height() - art_h) / 2
        # Resampling a multi-megapixel PNG on each 55 ms glow tick is costly.
        # Keep a single device-resolution bitmap until size or DPI changes.
        dpr = self.devicePixelRatioF()
        key = (max(1, round(art_w * dpr)), max(1, round(art_h * dpr)), round(dpr, 4))
        if self._scaled_art is None or self._scaled_art_key != key:
            self._scaled_art = self.pixmap.scaled(
                key[0],
                key[1],
                Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            self._scaled_art.setDevicePixelRatio(dpr)
            self._scaled_art_key = key
        p.drawPixmap(QPointF(x, y), self._scaled_art)
        alpha = 15 + int((math.sin(self.phase) + 1) * 8)
        centre_x = x + art_w * 0.60
        centre_y = y + art_h * 0.52
        halo = QRadialGradient(centre_x, centre_y, 44)
        halo.setColorAt(0, QColor(255, 45, 64, alpha))
        halo.setColorAt(1, QColor(255, 45, 64, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(halo)
        p.drawEllipse(QRectF(centre_x - 44, centre_y - 44, 88, 88))
        p.end()


class ModeIndicator(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(23, 23)
        self.mode = "idle"
        self.phase = 0.0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.advance)

    def advance(self):
        self.phase = (self.phase + 0.16) % (2 * math.pi)
        self.update()

    def set_mode(self, mode):
        self.mode = mode
        self.timer.start(60) if mode == "active" else self.timer.stop()
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        level = 0.65 + 0.35 * math.sin(self.phase) if self.mode == "active" else 1
        color = QColor(
            "#f6475e"
            if self.mode == "active"
            else "#d65162"
            if self.mode in ("ready", "stopped")
            else "#8c858c"
        )
        color.setAlphaF(level)
        p.setPen(Qt.PenStyle.NoPen)
        bezel = QLinearGradient(0, 1, 0, 22)
        bezel.setColorAt(0, QColor("#b2a5ac"))
        bezel.setColorAt(0.5, QColor("#302c33"))
        bezel.setColorAt(1, QColor("#080a0e"))
        p.setBrush(bezel)
        p.drawEllipse(QRectF(1, 1, 21, 21))
        p.setBrush(QColor("#090b10"))
        p.drawEllipse(QRectF(3, 3, 17, 17))
        p.setPen(QPen(color, 1.5))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QRectF(4, 4, 15, 15))
        p.setPen(Qt.PenStyle.NoPen)
        core = QRadialGradient(10, 9, 8)
        core.setColorAt(0, QColor("#fff5f6"))
        core.setColorAt(0.38, color)
        core.setColorAt(1, QColor("#3b0714"))
        p.setBrush(core)
        p.drawEllipse(QRectF(7, 7, 9, 9))
        p.end()


class TraceSwitch(QCheckBox):
    """Keyboard-accessible toggle; its presentation never affects game input."""

    def __init__(self, parent):
        super().__init__("Trace", parent)
        self.setFixedSize(77, 22)
        self.setAccessibleName(tr("Pulse trace"))
        self.setToolTip(tr("Show or hide the moving pulse trace. Controller inputs are unchanged."))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)

    def hitButton(self, position):
        return self.rect().contains(position)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setFont(QFont("Segoe UI", 9, QFont.Weight.DemiBold))
        p.setPen(QColor("#e7ced5" if self.underMouse() else "#bcabb5"))
        p.drawText(QRectF(0, 0, 40, 22), Qt.AlignmentFlag.AlignVCenter, tr("Trace"))
        on = self.isChecked()
        track = QRectF(41.5, 3.5, 32, 15)
        p.setBrush(QColor("#792f43" if on else "#28242d"))
        p.setPen(QPen(QColor("#ffb8c9" if self.hasFocus() else "#925265" if on else "#635866"), 1))
        p.drawRoundedRect(track, 7.5, 7.5)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#ffe0e8" if on else "#aa9ba7"))
        p.drawEllipse(QPointF(65 if on else 50, 11), 4.8, 4.8)
        p.end()


class CreditMiniLabel(QLabel):
    """Scale actual glyphs rather than relying on native small-font substitution."""

    def __init__(self, text):
        super().__init__(text)
        self.family = "Segoe UI"
        self.requested = 10
        self.color = "#cdb4c1"
        self.setStyleSheet("background:transparent;border:none;")

    def _metrics(self):
        font = QFont(self.family)
        font.setBold(True)
        font.setPixelSize(max(18, 3 * self.requested))
        metrics = QFontMetricsF(font, self)
        lines = self.text().split("\n")
        width = max(1, max(metrics.horizontalAdvance(line) for line in lines))
        height = max(1, metrics.height() * len(lines))
        scale = min(
            self.requested / font.pixelSize(),
            max(0, self.width() - 2) / width,
            max(0, self.height() - 1) / height,
        )
        return font, metrics, lines, scale

    def rendered_text_size(self):
        _, metrics, lines, scale = self._metrics()
        return max(
            metrics.horizontalAdvance(line) for line in lines
        ) * scale, metrics.height() * len(lines) * scale

    def paintEvent(self, event):
        font, metrics, lines, scale = self._metrics()
        if scale <= 0:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        p.setFont(font)
        p.setPen(QColor(self.color))
        p.translate(0, (self.height() - metrics.height() * len(lines) * scale) / 2)
        p.scale(scale, scale)
        for i, line in enumerate(lines):
            x = (self.width() / scale - metrics.horizontalAdvance(line)) / 2
            p.drawText(QPointF(x, metrics.ascent() + i * metrics.height()), line)
        p.end()


class CreditDashboardReadout(QFrame):
    """Transparent status readout centred between the visible status and Connect."""

    LABELS = {
        "en": ("TIME REMAINING", "EST. ARRIVAL"),
        "es": ("TIEMPO RESTANTE", "LLEGADA EST."),
        "fr": ("TEMPS RESTANT", "ARRIVÉE EST."),
        "de": ("RESTZEIT", "VORAUSS. ANKUNFT"),
        "pt-BR": ("TEMPO RESTANTE", "CHEGADA EST."),
        "it": ("TEMPO RIMASTO", "ARRIVO STIMATO"),
    }
    SHORT_LABELS = {
        "en": ("REMAINING", "ARRIVAL"),
        "es": ("RESTANTE", "LLEGADA"),
        "fr": ("RESTANT", "ARRIVÉE"),
        "de": ("RESTZEIT", "ANKUNFT"),
        "pt-BR": ("RESTANTE", "CHEGADA"),
        "it": ("RIMASTO", "ARRIVO"),
    }

    def __init__(self, dashboard):
        super().__init__(dashboard.status_panel)
        self.dashboard = dashboard
        self.setObjectName("creditDashboardReadout")
        self.setStyleSheet(
            "QFrame#creditDashboardReadout {background:transparent;border:none;}"
            "QLabel {background:transparent;border:none;}"
        )
        self.setFixedHeight(61)
        self.setMinimumWidth(0)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(5)
        credit_row = QWidget(self)
        credit_row.setStyleSheet("background:transparent;border:none;")
        credit_row.setFixedHeight(37)
        layout = QHBoxLayout(credit_row)
        layout.setContentsMargins(3, 0, 3, 0)
        layout.setSpacing(6)
        outer.addWidget(credit_row)
        self.shutdown_line = CreditMiniLabel("")
        self.shutdown_line.setFixedHeight(19)
        self.shutdown_line.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        outer.addWidget(self.shutdown_line)
        self._positioning = False
        self.headings = []
        self.values = []
        self._styles = {}
        self.long_headings = self.LABELS.get(current_language(), self.LABELS["en"])
        for text in self.long_headings:
            col = QVBoxLayout()
            col.setSpacing(7)
            caption = CreditMiniLabel(text)
            value = CreditMiniLabel("—")
            for label in (caption, value):
                label.setAlignment(Qt.AlignmentFlag.AlignCenter)
                label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
                if label is caption:
                    label.setFixedHeight(13)
                    col.addWidget(label, 0)
                else:
                    label.setFixedHeight(17)
                    col.addWidget(label, 1)
            self.headings.append(caption)
            self.values.append(value)
            layout.addLayout(col, 1)
        self._styles = {}
        self.timer = QTimer(self)
        self.timer.setInterval(250)
        self.timer.timeout.connect(self.refresh)
        self.timer.start()
        self.refresh()

    def _fit_label(self, label, text, maximum, bold_color, family):
        key = (maximum, bold_color, family)
        if self._styles.get(label) != key:
            self._styles[label] = key
            label.requested = maximum
            label.family = family
            label.color = bold_color
            label.update()
        if label.text() != text:
            label.setText(text)

    def _visible_text_right(self, widget, title=False):
        # Match DepthLabel's actual custom glyph path, not its invisible allocated width.
        rect = widget.contentsRect()
        font = widget.font()
        if title:
            if widget.property("reference_condensed"):
                font.setStretch(78)
            font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.25)
            path = QPainterPath()
            path.addText(0, 0, font, widget.text())
            width = path.boundingRect().width()
            if current_language() != "en":
                while width > max(1, rect.width() - 8) and font.pixelSize() > 14:
                    font.setPixelSize(font.pixelSize() - 1)
                    path = QPainterPath()
                    path.addText(0, 0, font, widget.text())
                    width = path.boundingRect().width()
            width += 5  # visible depth/outline
        else:
            metrics = QFontMetricsF(font, widget)
            width = max(
                (metrics.horizontalAdvance(line) for line in widget.text().split("\n")), default=0
            )
        return widget.x() + rect.x() + min(rect.width(), width)

    def recenter(self):
        d = self.dashboard
        if self._positioning or not hasattr(d, "connect_btn"):
            return
        self._positioning = True
        try:
            left = max(self._visible_text_right(d.status, True), self._visible_text_right(d.detail))
            right = d.connect_btn.geometry().left()
            # Equal padding around the actual words at both ends.
            width = max(1, min(230, round(right - left - 24)))
            x = round((left + right - width) / 2)
            top = (
                round(
                    (d.status.geometry().top() + d.detail.geometry().bottom() + 1 - self.height())
                    / 2
                )
                - 1
            )
            top = max(15, min(d.status_panel.height() - self.height() - 8, top))
            if self.geometry().getRect() != (x, top, width, self.height()):
                self.setGeometry(x, top, width, self.height())
            self.raise_()
        finally:
            self._positioning = False

    def resizeEvent(self, event):
        super().resizeEvent(event)

    def refresh(self):
        if not hasattr(self, "values"):
            return
        self.recenter()
        dialog = getattr(self.dashboard, "credit_dialog", None)
        values = dashboard_credit_forecast(dialog)
        timer = getattr(getattr(self.dashboard, "timer_menu", None), "timed_shutdown", None)
        title, countdown = timed_shutdown_readout(timer)
        self._fit_label(
            self.shutdown_line,
            f"{title}   {countdown}" if countdown else "",
            13,
            "#ffb8b3",
            "Segoe UI",
        )
        if self.isVisible() and not self.window().isMinimized():
            # Fit both labels to their actual width so next-day dates never clip.
            short = self.SHORT_LABELS.get(current_language(), self.SHORT_LABELS["en"])
            for i, label in enumerate(self.headings):
                text = self.long_headings[i] if label.width() >= 75 else short[i]
                self._fit_label(label, text, 10, "#cdb4c1", "Segoe UI")
            for i, (label, text) in enumerate(zip(self.values, values)):
                if i == 1:
                    text = text.replace(", ", " ")
                self._fit_label(label, text, 15, "#ffd886", "Consolas")
        else:
            for label, text in zip(self.values, values):
                if label.text() != text:
                    label.setText(text)


class PulseCanvas(QWidget):
    """Rectangular pulse history, drawn only from actual input events."""

    WINDOW = 2.6

    def __init__(self):
        super().__init__()
        self.interval, self.pulse = 500, 45
        self.edges = []
        self.trace_enabled = True
        self.setFixedHeight(94)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAccessibleName(tr("Controller pulse history"))
        self.timer = QTimer(self)
        self.timer.setInterval(25)
        self.timer.timeout.connect(self.tick)
        self.trace_switch = TraceSwitch(self)
        self.trace_switch.setChecked(True)
        self.trace_switch.toggled.connect(self.set_trace_enabled)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.trace_switch.move(
            (self.width() - self.trace_switch.width()) // 2,
            self.height() - self.trace_switch.height() - 3,
        )

    def set_trace_enabled(self, enabled):
        self.trace_enabled = enabled
        if not enabled:
            self.edges.clear()
            self.timer.stop()
        self.update()

    def tick(self):
        cutoff = time.perf_counter() - self.WINDOW
        while len(self.edges) > 1 and self.edges[1][0] <= cutoff:
            self.edges.pop(0)
        if self.edges and self.edges[-1][0] <= cutoff and not self.edges[-1][1]:
            self.edges.clear()
        if self.edges and self.edges[-1][1] and time.perf_counter() - self.edges[-1][0] > 61:
            self.edges.clear()
        if not self.edges:
            self.timer.stop()
        if self.isVisible() and not self.window().isMinimized():
            self.update()

    def record_edge(self, pressed, timestamp):
        if not self.trace_enabled or (not pressed and not self.edges):
            return
        self.edges.append((timestamp, pressed))
        if not self.timer.isActive():
            self.timer.start()
        self.update()

    def set_state(self, running):
        if running:
            self.edges.clear()
            self.timer.stop()
        elif self.edges and self.edges[-1][1]:
            self.record_edge(False, time.perf_counter())
        self.update()

    def set_values(self, interval, pulse):
        self.interval, self.pulse = interval, pulse
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        p.setFont(QFont("Segoe UI", 9, QFont.Weight.DemiBold))
        p.setPen(QColor("#b5aab0"))
        p.drawText(QRectF(0, 0, w, 20), Qt.AlignmentFlag.AlignVCenter, tr("PULSE TRACE"))
        p.drawText(
            QRectF(0, 0, w, 20),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
            f"{self.pulse} ms / {self.interval} ms",
        )
        panel = QRectF(0.5, 22.5, max(1, w - 1), max(1, h - 50))
        p.setPen(QPen(QColor("#403641"), 1))
        p.setBrush(QColor("#0e1016"))
        p.drawRoundedRect(panel, 7, 7)
        plot = panel.adjusted(6, 5, -6, -7)
        if plot.width() <= 1 or plot.height() <= 1:
            p.end()
            return
        p.setPen(QPen(QColor("#5c4b58"), 1))
        p.drawLine(plot.bottomLeft(), plot.bottomRight())
        if self.edges:
            now = time.perf_counter()
            cutoff = now - self.WINDOW
            start = None
            p.save()
            p.setClipRect(plot)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#be5c74"))
            for stamp, pressed in (*self.edges, (now, False)):
                if pressed:
                    start = stamp
                elif start is not None:
                    if stamp >= cutoff:
                        x1 = (
                            plot.left() + (max(cutoff, start) - cutoff) / self.WINDOW * plot.width()
                        )
                        x2 = plot.left() + (min(now, stamp) - cutoff) / self.WINDOW * plot.width()
                        p.drawRect(QRectF(x1, plot.top(), max(1.5, x2 - x1), plot.height()))
                    start = None
            p.restore()
        p.end()


class MonoWalker(QWidget):
    """The user's Mono pet: stationary idle pose and a rhythmic arm-strike loop."""

    FRAME_WIDTH = 192
    FRAME_HEIGHT = 208
    CROP_X = 20
    CROP_WIDTH = 152

    def __init__(self):
        super().__init__()
        sheet = QPixmap(str(resource("mono_spritesheet.png")))
        if sheet.isNull() or sheet.width() != 1536 or sheet.height() != 2288:
            raise RuntimeError("Mono Walker animation sheet is missing or invalid.")
        self.idle = sheet.copy(QRect(self.CROP_X, 0, self.CROP_WIDTH, self.FRAME_HEIGHT))
        # Alternate the pet's left- and right-arm work poses with its high
        # waving pose. All frames come from the user's original Mono atlas.
        sequence = ((7, 0), (7, 1), (7, 2), (7, 3), (7, 4), (3, 2), (7, 5), (7, 3))
        self.whack = [
            sheet.copy(
                QRect(
                    col * self.FRAME_WIDTH + self.CROP_X,
                    row * self.FRAME_HEIGHT,
                    self.CROP_WIDTH,
                    self.FRAME_HEIGHT,
                )
            )
            for row, col in sequence
        ]
        self.frame = 0
        self.running = False
        self._animation_started_at = time.monotonic()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.advance)
        self.setFixedWidth(100)
        self.setAccessibleName(tr("Mono Walker animation"))

    def set_running(self, running):
        self.running = running
        self.frame = 0
        self._animation_started_at = time.monotonic()
        self.timer.start(90) if running else self.timer.stop()
        self.update()

    def advance(self):
        if not self.isVisible() or self.window().isMinimized():
            return
        # Prevent the creature slowing down if Qt misses a callback. The
        # actual 90ms frame cadence and eight authored poses are unchanged.
        frame = int((time.monotonic() - self._animation_started_at) / 0.09) % len(self.whack)
        if frame != self.frame:
            self.frame = frame
            self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        w, h = self.width(), self.height()
        p.setPen(QPen(QColor("#6e2535"), 1))
        p.drawLine(QPointF(1, 15), QPointF(1, max(16, h - 12)))
        p.setPen(QColor("#bfa9b1"))
        p.setFont(QFont("Consolas", 9, QFont.Weight.Bold))
        p.drawText(QRectF(5, 2, w - 10, 17), Qt.AlignmentFlag.AlignCenter, tr("MONO WALKER"))
        frame = self.whack[self.frame] if self.running else self.idle
        available_h = max(40, h - 27)
        height = min(available_h, (w - 4) * self.FRAME_HEIGHT / self.FRAME_WIDTH)
        width = height * self.FRAME_WIDTH / self.FRAME_HEIGHT
        x = (w - width) / 2
        y = h - height - 5
        p.drawPixmap(QRectF(x, y, width, height), frame, QRectF(frame.rect()))
        if self.running and self.frame in (3, 7):
            # Brief contact sparks make the downward arm swing read as a hit.
            centre = QPointF(w * (0.32 if self.frame == 3 else 0.72), h * 0.58)
            p.setPen(QPen(QColor(255, 78, 103, 180), 1.7))
            for dx, dy in ((-11, -3), (-7, -10), (9, -8), (12, 2)):
                p.drawLine(centre + QPointF(dx * 0.48, dy * 0.48), centre + QPointF(dx, dy))
        p.setPen(QPen(QColor("#7b2738"), 1))
        p.drawLine(QPointF(w * 0.18, h - 3), QPointF(w * 0.82, h - 3))
        p.end()


class GlossButton(QPushButton):
    """Smooth control with a tactile press and a single, hover-triggered shine."""

    COLOURS = {
        "primary": ("#88384a", "#4a1b28", "#b86578"),
        "connect": ("#6c3543", "#351a26", "#a96376"),
        "secondary": ("#393a43", "#202127", "#686670"),
        "danger": ("#5c333d", "#301d25", "#8a5a66"),
    }

    def __init__(self, text, role, parent=None):
        super().__init__(text, parent)
        self.role = role
        self.setObjectName(role)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)

        self.press_motion = QVariantAnimation(self)
        self.press_motion.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._press_depth = 0.0
        self.press_motion.valueChanged.connect(self._set_press_depth)
        self.pressed.connect(lambda: self._animate_press(1.0, 75))
        self.released.connect(lambda: self._animate_press(0.0, 150))

        self.shine_motion = QVariantAnimation(self)
        self.shine_motion.setDuration(520)
        self.shine_motion.setStartValue(0.0)
        self.shine_motion.setEndValue(1.0)
        self.shine_motion.valueChanged.connect(self._set_shine_position)
        self.shine_motion.finished.connect(self._clear_shine)
        self._shine_position = None

    def _set_press_depth(self, depth):
        self._press_depth = depth
        self.update()

    def _animate_press(self, target, duration):
        self.press_motion.stop()
        self.press_motion.setDuration(duration)
        self.press_motion.setStartValue(self._press_depth)
        self.press_motion.setEndValue(target)
        self.press_motion.start()

    def _set_shine_position(self, position):
        self._shine_position = position
        self.update()

    def _clear_shine(self):
        self._shine_position = None
        self.update()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.EnabledChange and not self.isEnabled():
            self.press_motion.stop()
            self.shine_motion.stop()
            self._press_depth = 0.0
            self._clear_shine()

    def enterEvent(self, event):
        super().enterEvent(event)
        if self.isEnabled():
            self.shine_motion.stop()
            self._shine_position = 0.0
            self.shine_motion.start()
        self.update()

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.shine_motion.stop()
        self._clear_shine()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        enabled, pressed = self.isEnabled(), self.isDown()
        depression = max(0.45 if pressed else 0.0, self._press_depth) if enabled else 0.0
        hovering = self.underMouse() and enabled
        top, bottom, edge = self.COLOURS[self.role]
        if not enabled:
            top, bottom, edge = "#29272e", "#1b1a20", "#48414a"
        face = QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -4.0).translated(0, 2.5 * depression)
        finish = QLinearGradient(0, face.top(), 0, face.bottom())
        finish.setColorAt(
            0, QColor(top).lighter(110 if hovering else 100).darker(100 + round(18 * depression))
        )
        finish.setColorAt(
            1, QColor(bottom).lighter(108 if hovering else 100).darker(100 + round(18 * depression))
        )
        p.setBrush(finish)
        p.setPen(QPen(QColor(edge), 1))
        p.drawRoundedRect(face, 8, 8)
        if enabled and self._shine_position is not None:
            shine = self._shine_position
            x = face.left() - 35 + (face.width() + 70) * shine
            gradient = QLinearGradient(x - 20, 0, x + 20, 0)
            gradient.setColorAt(0, QColor(255, 226, 238, 0))
            gradient.setColorAt(0.5, QColor(255, 226, 238, 32))
            gradient.setColorAt(1, QColor(255, 226, 238, 0))
            mask = QPainterPath()
            mask.addRoundedRect(face.adjusted(1, 1, -1, -1), 7, 7)
            p.save()
            p.setClipPath(mask)
            p.fillRect(face, gradient)
            p.restore()
        if enabled and self.hasFocus():
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor("#f6adbd"), 1))
            p.drawRoundedRect(face.adjusted(2, 2, -2, -2), 6, 6)

        font = self.font()
        font.setBold(True)
        font.setPointSize(11 if self.role == "primary" else 10)
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.45)
        if current_language() != "en":
            available = max(1, face.width() - 16)
            metrics = QFontMetricsF(font, self)
            while metrics.horizontalAdvance(self.text()) > available and font.pointSizeF() > 7:
                font.setPointSizeF(font.pointSizeF() - 0.25)
                metrics = QFontMetricsF(font, self)
        p.setFont(font)
        ink = "#fff2f5" if enabled else "#a49ca5"
        if self.role == "connect" and self.text() == tr("CONNECTED"):
            ink = "#ffd5dd"
        p.setPen(QColor(ink))
        p.drawText(face.adjusted(7, 0, -7, 0), Qt.AlignmentFlag.AlignCenter, self.text())
        p.end()


class FrameControlButton(QPushButton):
    """An illuminated segment within the header's shared control housing."""

    def __init__(self, action, parent=None):
        super().__init__(parent)
        self.action = action
        self.setFixedSize(44, 30)
        self.setStyleSheet(
            "QPushButton { min-width: 0px; min-height: 0px; padding: 0px; border: none; }"
        )
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.setToolTip(
            tr({"min": "Minimise", "max": "Maximise or restore", "close": "Close"}[action])
        )
        self.setAccessibleName(tr(self.toolTip()))
        self.sweep = QTimer(self)
        self.sweep.timeout.connect(self._animate)
        self.sweep.start(100)

    def _animate(self):
        t = (
            (time.monotonic() * 1000 + {"min": 0, "max": 900, "close": 1800}[self.action])
            % 6400
            / 6400
        )
        if self.isVisible() and t < 0.18:
            self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        hover = self.underMouse()
        fill = QLinearGradient(0, 2, 0, h - 1)
        top = "#a7354b" if self.action == "close" and hover else "#65414c" if hover else "#282a32"
        bottom = (
            "#4b1020" if self.action == "close" and hover else "#222027" if hover else "#101116"
        )
        fill.setColorAt(0, QColor(top))
        fill.setColorAt(0.46, QColor("#24232b"))
        fill.setColorAt(1, QColor(bottom))
        p.fillRect(QRectF(0, 1, w, h - 2), fill)
        p.setPen(QPen(QColor(255, 255, 255, 38 if hover else 18), 1))
        p.drawLine(QPointF(2, 2), QPointF(w - 3, 2))
        if self.action != "min":
            p.setPen(QPen(QColor("#51444e"), 1))
            p.drawLine(QPointF(0, 4), QPointF(0, h - 4))
        t = (
            (time.monotonic() * 1000 + {"min": 0, "max": 900, "close": 1800}[self.action])
            % 6400
            / 6400
        )
        if t < 0.18:
            x = -20 + (w + 40) * t / 0.18
            shine = QLinearGradient(x - 10, 0, x + 10, 0)
            shine.setColorAt(0, QColor(255, 255, 255, 0))
            shine.setColorAt(0.5, QColor(255, 235, 239, 80 if hover else 35))
            shine.setColorAt(1, QColor(255, 255, 255, 0))
            p.fillRect(QRectF(0, 2, w, h - 4), shine)
        p.setPen(
            QPen(
                QColor("#fff3f5" if hover else "#c9b9bf"),
                1.7,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.SquareCap,
                Qt.PenJoinStyle.MiterJoin,
            )
        )
        # Centre the symbols in the actual resized button, not a 44x30 slot.
        glyph_scale = min(w / 44, h / 30)
        p.translate(w / 2, h / 2)
        p.scale(glyph_scale, glyph_scale)
        p.translate(-22, -15)
        if self.action == "min":
            p.drawLine(QPointF(16, 15), QPointF(28, 15))
        elif self.action == "max":
            if self.window().isMaximized():
                p.drawRect(QRectF(17, 12, 10, 8))
                p.drawLine(QPointF(20, 10), QPointF(29, 10))
                p.drawLine(QPointF(29, 10), QPointF(29, 17))
            else:
                p.drawRect(QRectF(16, 10, 12, 10))
        else:
            p.drawLine(QPointF(16, 10), QPointF(28, 20))
            p.drawLine(QPointF(28, 10), QPointF(16, 20))
        p.end()


class FrameControlBar(QWidget):
    """Three seamless controls nested in the header's top-right dock."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(140, 34)
        row = QHBoxLayout(self)
        row.setContentsMargins(4, 2, 4, 2)
        row.setSpacing(0)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        border = QPainterPath()
        border.moveTo(1, 7)
        border.lineTo(7, 1)
        border.lineTo(w - 9, 1)
        border.lineTo(w - 1, 9)
        border.lineTo(w - 1, h - 6)
        border.lineTo(w - 7, h - 1)
        border.lineTo(7, h - 1)
        border.lineTo(1, h - 7)
        border.closeSubpath()
        metal = QLinearGradient(0, 1, 0, h - 1)
        metal.setColorAt(0, QColor("#78757e"))
        metal.setColorAt(0.22, QColor("#3c3d47"))
        metal.setColorAt(1, QColor("#15151b"))
        p.fillPath(border, metal)
        p.setPen(QPen(QColor("#9b727e"), 1))
        p.drawPath(border)
        p.end()


class RootSurface(QWidget):
    """A continuous metallic perimeter that contains the whole interface."""

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        base = QLinearGradient(0, 0, w, h)
        base.setColorAt(0, QColor("#12151a"))
        base.setColorAt(0.35, QColor("#050609"))
        base.setColorAt(1, QColor("#0d0d12"))
        p.fillRect(self.rect(), base)
        p.setPen(QPen(QColor("#60616b"), 2))
        p.drawRect(QRectF(1.5, 1.5, w - 3, h - 3))
        p.setPen(QPen(QColor(255, 255, 255, 40), 1))
        p.drawLine(QPointF(6, 3), QPointF(w - 7, 3))
        p.drawLine(QPointF(3, 6), QPointF(3, h - 8))
        p.setPen(QPen(QColor(0, 0, 0, 210), 2))
        p.drawLine(QPointF(6, h - 5), QPointF(w - 7, h - 5))
        p.end()


class RoundInfoButton(QPushButton):
    """A circular info control, independent of platform button styling."""

    def __init__(self, parent=None):
        super().__init__("i", parent)
        self.setStyleSheet(
            "QPushButton { min-height: 21px; max-height: 21px; padding: 0; border: 0; }"
        )
        self.setFixedSize(21, 21)
        self.setAttribute(Qt.WidgetAttribute.WA_LayoutUsesWidgetRect)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        faces = "#7a1a2f" if self.isDown() else "#b93754" if self.underMouse() else "#92243e"
        ring = "#ffafbc" if self.hasFocus() else "#d9506c"
        p.setBrush(QColor(faces))
        p.setPen(QPen(QColor(ring), 1))
        circle = QRectF(1.5, 1.5, 18, 18)
        p.drawEllipse(circle)
        font = QFont("Segoe UI", 9, QFont.Weight.Bold)
        p.setFont(font)
        p.setPen(QColor("#fff0f3"))
        p.drawText(circle, Qt.AlignmentFlag.AlignCenter, tr("i"))
        p.end()


class FooterRail(QWidget):
    """A shallow footer housing for keyboard guidance and product identity."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(39)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        shape = QPainterPath()
        shape.moveTo(1, 7)
        shape.lineTo(7, 1)
        shape.lineTo(w - 8, 1)
        shape.lineTo(w - 1, 8)
        shape.lineTo(w - 1, h - 7)
        shape.lineTo(w - 7, h - 1)
        shape.lineTo(7, h - 1)
        shape.lineTo(1, h - 7)
        shape.closeSubpath()
        fill = QLinearGradient(0, 1, 0, h - 1)
        fill.setColorAt(0, QColor("#393943"))
        fill.setColorAt(0.16, QColor("#17191f"))
        fill.setColorAt(1, QColor("#090b10"))
        p.fillPath(shape, fill)
        p.setPen(QPen(QColor("#565660"), 1))
        p.drawPath(shape)
        p.setPen(QPen(QColor(255, 255, 255, 42), 1))
        p.drawLine(QPointF(12, 3), QPointF(w - 15, 3))
        p.end()


class ChromePanel(QFrame):
    """Native, resolution-independent instrument housing with cut corners."""

    def __init__(self, kind="module", parent=None):
        super().__init__(parent)
        self.kind = kind
        self._static_panel = None
        self._static_key = None
        self.scan_phase = {"header": 0.0, "config": 0.38, "monitor": 0.68}.get(kind, 0.3)
        self.scan_timer = QTimer(self)
        self.scan_timer.timeout.connect(self.advance_scan)
        if kind in ("header", "config", "monitor"):
            self.scan_timer.start(90)

    def advance_scan(self):
        previous = self.scan_phase
        self.scan_phase = (self.scan_phase + 0.012) % 1.0
        if self.isVisible() and (self.scan_phase < 0.2 or previous < 0.2):
            # Only the first 9px of the rail animates. Avoid repainting the
            # whole gradient panel (up to thousands of pixels wide).
            self.update(QRect(0, 0, self.width(), 18))

    def resizeEvent(self, event):
        self._static_panel = None
        self._static_key = None
        super().resizeEvent(event)

    def _paint_static(self, p):
        """Complex bevels, gradients and markings never change between frames."""
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        cut = 15 if self.kind != "header" else 11
        shape = QPainterPath()
        shape.moveTo(1, cut)
        shape.lineTo(cut, 1)
        shape.lineTo(w - 34, 1)
        shape.lineTo(w - 19, cut)
        shape.lineTo(w - 1, cut)
        shape.lineTo(w - 1, h - cut)
        shape.lineTo(w - cut, h - 1)
        shape.lineTo(18, h - 1)
        shape.lineTo(1, h - 18)
        shape.closeSubpath()
        body = QLinearGradient(0, 0, w, h)
        body.setColorAt(0, QColor("#70737a"))
        body.setColorAt(0.09, QColor("#2d3138"))
        body.setColorAt(0.6, QColor("#14171d"))
        body.setColorAt(1, QColor("#44404a"))
        p.fillPath(shape, body)
        p.setPen(QPen(QColor("#535860"), 1.4))
        p.drawPath(shape)

        well = QPainterPath()
        well.moveTo(8, cut + 3)
        well.lineTo(cut + 3, 8)
        well.lineTo(w - 38, 8)
        well.lineTo(w - 25, cut + 3)
        well.lineTo(w - 8, cut + 3)
        well.lineTo(w - 8, h - cut - 2)
        well.lineTo(w - cut - 2, h - 8)
        well.lineTo(22, h - 8)
        well.lineTo(8, h - 22)
        well.closeSubpath()
        inset = QLinearGradient(0, 8, w, h)
        inset.setColorAt(0, QColor("#11151b"))
        inset.setColorAt(0.46, QColor("#080a0e"))
        inset.setColorAt(1, QColor("#040508"))
        p.fillPath(well, inset)
        p.setPen(QPen(QColor("#090b0f"), 2))
        p.drawPath(well)
        p.save()
        p.setClipPath(well)
        ambient = QRadialGradient(w * 0.1, h * 0.08, max(w, h) * 0.8)
        ambient.setColorAt(0, QColor(147, 22, 41, 29))
        ambient.setColorAt(1, QColor(147, 22, 41, 0))
        p.fillRect(QRectF(8, 8, w - 16, h - 16), ambient)
        p.restore()
        p.setPen(QPen(QColor(255, 255, 255, 39), 1))
        rail_end = (
            max(21, self.window_controls.x() - 30)
            if self.kind == "header" and hasattr(self, "window_controls")
            else max(21, w - 39)
        )
        p.drawLine(QPoint(21, 3), QPoint(rail_end, 3))
        p.setPen(QPen(QColor(0, 0, 0, 130), 2))
        p.drawLine(QPoint(12, h - 10), QPoint(w - 26, h - 10))

        # Layered industrial lip and broken neon tracer, inspired by the
        # reference's hardware language rather than using its bitmap parts.
        p.setPen(QPen(QColor("#71737a"), 2))
        p.drawLine(QPoint(20, 5), QPoint(rail_end, 5))
        p.setPen(QPen(QColor("#20262c"), 5))
        p.drawLine(QPoint(19, 12), QPoint(rail_end + 3, 12))
        if self.kind == "header":
            # The upper rail descends into a full-width right-hand control dock.
            p.setPen(QPen(QColor("#74717a"), 2))
            p.drawLine(QPoint(rail_end, 5), QPoint(rail_end + 15, 17))

    def paintEvent(self, event):
        dpr = self.devicePixelRatioF()
        rail_x = (
            self.window_controls.x()
            if self.kind == "header" and hasattr(self, "window_controls")
            else None
        )
        key = (self.width(), self.height(), round(dpr, 4), self.window().width(), rail_x)
        if self._static_panel is None or self._static_key != key:
            base = QPixmap(max(1, round(self.width() * dpr)), max(1, round(self.height() * dpr)))
            base.setDevicePixelRatio(dpr)
            base.fill(Qt.GlobalColor.transparent)
            offscreen = QPainter(base)
            self._paint_static(offscreen)
            offscreen.end()
            self._static_panel = base
            self._static_key = key
        p = QPainter(self)
        p.drawPixmap(0, 0, self._static_panel)
        if self.scan_phase < 0.2 and self.kind in ("header", "config", "monitor"):
            # The strip is the only changing part of ChromePanel; its cached
            # static panel is shared across all cosmetic timer callbacks.
            w = self.width()
            rail_end = (
                max(21, self.window_controls.x() - 30)
                if self.kind == "header" and hasattr(self, "window_controls")
                else max(21, w - 39)
            )
            progress = self.scan_phase / 0.2
            # Begin and end inside the straight rail; fade before the bevel.
            x = 60 + max(0, rail_end - 100) * progress
            strength = int(130 * math.sin(math.pi * progress))
            shine = QLinearGradient(x - 40, 0, x + 40, 0)
            shine.setColorAt(0, QColor(255, 230, 235, 0))
            shine.setColorAt(0.5, QColor(255, 230, 235, strength))
            shine.setColorAt(1, QColor(255, 230, 235, 0))
            p.save()
            p.setClipRect(QRectF(20, 3, max(1, rail_end - 20), 6))
            p.fillRect(QRectF(x - 40, 3, 80, 6), shine)
            p.restore()
        p.end()


class DutyDial(QWidget):
    """Segmented duty-cycle instrument, drawn at the screen's pixel density."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(108, 108)
        self.percent = 9.0
        self.running = False
        self.phase = 0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.advance)

    def advance(self):
        self.phase = (self.phase + 1) % 32
        self.update()

    def set_values(self, interval, pulse):
        self.percent = min(100, 100 * pulse / max(1, interval))
        self.update()

    def set_state(self, running):
        self.running = running
        self.timer.start(70) if running else self.timer.stop()
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.scale(self.width() / 108, self.height() / 108)
        cx = cy = 54
        p.setPen(Qt.PenStyle.NoPen)
        outer = QRadialGradient(42, 34, 58)
        outer.setColorAt(0, QColor("#393d46"))
        outer.setColorAt(0.68, QColor("#151820"))
        outer.setColorAt(1, QColor("#030407"))
        p.setBrush(outer)
        p.drawEllipse(QRectF(11, 11, 86, 86))
        p.setPen(QPen(QColor("#666b74"), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(12, 12, 84, 84), 42 * 16, 102 * 16)
        p.setPen(QPen(QColor("#2d101b"), 2))
        p.drawEllipse(QRectF(21, 21, 66, 66))
        active = max(1, round(32 * self.percent / 100))
        for i in range(32):
            angle = math.radians(-225 + i * 270 / 31)
            inner, outer = 39, 48
            colour = QColor("#f53049" if i < active else "#31343b")
            if self.running and i == self.phase:
                colour = QColor("#ffc5ca")
            p.setPen(
                QPen(colour, 4 if i < active else 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap)
            )
            p.drawLine(
                QPointF(cx + inner * math.cos(angle), cy + inner * math.sin(angle)),
                QPointF(cx + outer * math.cos(angle), cy + outer * math.sin(angle)),
            )
        glass = QLinearGradient(24, 27, 85, 86)
        glass.setColorAt(0, QColor("#262a32"))
        glass.setColorAt(0.45, QColor("#0c0e14"))
        glass.setColorAt(1, QColor("#030407"))
        p.setPen(QPen(QColor("#8b283d"), 1))
        p.setBrush(glass)
        p.drawEllipse(QRectF(27, 27, 54, 54))
        p.setPen(QPen(QColor(255, 255, 255, 30), 1))
        p.drawArc(QRectF(29, 29, 50, 50), 38 * 16, 100 * 16)
        p.setPen(QColor("#10050a"))
        p.setFont(QFont("Bahnschrift SemiCondensed", 15, QFont.Weight.Bold))
        p.drawText(QRectF(18, 37, 72, 27), Qt.AlignmentFlag.AlignCenter, f"{self.percent:.0f}%")
        p.setPen(QColor("#fff5f6"))
        p.drawText(QRectF(18, 35, 72, 27), Qt.AlignmentFlag.AlignCenter, f"{self.percent:.0f}%")
        p.setPen(QColor("#b3828d"))
        p.setFont(QFont("Consolas", 7, QFont.Weight.Bold))
        p.drawText(QRectF(18, 62, 72, 20), Qt.AlignmentFlag.AlignCenter, tr("DUTY"))
        p.end()


class ChevronRail(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(105, 34)
        self.phase = 0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.advance)
        self.timer.start(330)

    def advance(self):
        self.phase = (self.phase + 1) % 12
        if self.isVisible():
            self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.scale(self.height() / 34, self.height() / 34)
        for i in range(3):
            x = 4 + i * 35
            path = QPainterPath()
            path.moveTo(x, 5)
            path.lineTo(x + 13, 5)
            path.lineTo(x + 25, 17)
            path.lineTo(x + 13, 29)
            path.lineTo(x, 29)
            path.lineTo(x + 12, 17)
            path.closeSubpath()
            bright = (self.phase // 4) == i
            p.fillPath(path, QColor("#ed2944" if bright else "#591627"))
            p.setPen(QPen(QColor("#ff8190" if bright else "#9d293c"), 1))
            p.drawPath(path)
        p.end()


class DepthLabel(QLabel):
    """Extruded display lettering with a quiet, clipped specular pass."""

    DISPLAY = {"headerTitle", "brandLine", "moduleTitle", "section", "statusTitle", "count"}

    def __init__(self, text):
        super().__init__(text)
        self.phase = 0.0
        self.sweep = QTimer(self)
        self.sweep.timeout.connect(self.advance)

    def advance(self):
        old = self.phase
        self.phase = (self.phase + 0.016875) % 1.0
        if self.isVisible() and (self.phase < 0.29 or old < 0.29):
            self.update()

    def setObjectName(self, name):
        super().setObjectName(name)
        if name in ("headerTitle", "brandLine", "moduleTitle"):
            self.sweep.start(90)

    def sizeHint(self):
        size = super().sizeHint()
        if self.objectName() in self.DISPLAY:
            width = size.width() + int(len(self.text()) * 1.5) + 6
            if current_language() != "en" and self.objectName() == "statusTitle":
                width = min(width, 330)
            return QSize(width, size.height() + 3)
        return size

    def minimumSizeHint(self):
        return self.sizeHint()

    def paintEvent(self, event):
        if self.objectName() not in self.DISPLAY or self.wordWrap():
            # Small captions retain their native shaping and line wrapping.
            p = QPainter(self)
            p.setPen(QColor(0, 0, 0, 175))
            flags = self.alignment() | (
                Qt.TextFlag.TextWordWrap if self.wordWrap() else Qt.TextFlag(0)
            )
            p.setFont(self.font())
            p.drawText(self.contentsRect().translated(0, 1), flags, self.text())
            p.end()
            super().paintEvent(event)
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        font = self.font()
        if self.property("reference_condensed"):
            font.setStretch(78)
        font.setLetterSpacing(
            QFont.SpacingType.AbsoluteSpacing, 1.25 if self.objectName() != "count" else 0.2
        )
        path = QPainterPath()
        path.addText(0, 0, font, self.text())
        bounds = path.boundingRect()
        area = self.contentsRect()
        if current_language() != "en" and self.objectName() == "statusTitle":
            max_width = max(1, area.width() - 8)
            while bounds.width() > max_width and font.pixelSize() > 14:
                font.setPixelSize(font.pixelSize() - 1)
                path = QPainterPath()
                path.addText(0, 0, font, self.text())
                bounds = path.boundingRect()
        align = self.alignment()
        if align & Qt.AlignmentFlag.AlignHCenter:
            x = area.center().x() - bounds.width() / 2 - bounds.left()
        elif align & Qt.AlignmentFlag.AlignRight:
            x = area.right() - bounds.right() - 3
        else:
            x = area.left() - bounds.left() + 1
        if align & Qt.AlignmentFlag.AlignVCenter:
            y = area.center().y() - bounds.height() / 2 - bounds.top()
        elif align & Qt.AlignmentFlag.AlignBottom:
            y = area.bottom() - bounds.bottom() - 3
        else:
            y = area.top() - bounds.top() + 2
        path.translate(x, y)
        if self.objectName() == "count":
            top, mid, low = "#ffc1c8", "#ff405a", "#821629"
        elif self.objectName() == "brandLine":
            top, mid, low = "#ffc9d1", "#ed6a7d", "#82253a"
        else:
            top, mid, low = "#ffffff", "#e5dce1", "#9b939c"
        p.fillPath(path.translated(2, 3), QColor(0, 0, 0, 205))
        p.fillPath(path.translated(1, 2), QColor(101, 14, 31, 145))
        metal = QLinearGradient(0, path.boundingRect().top(), 0, path.boundingRect().bottom())
        metal.setColorAt(0, QColor(top))
        metal.setColorAt(0.34, QColor(mid))
        metal.setColorAt(0.5, QColor(low))
        metal.setColorAt(0.56, QColor(mid))
        metal.setColorAt(1, QColor(low))
        p.fillPath(path, metal)
        p.setPen(QPen(QColor(255, 241, 244, 65), 0.65))
        p.drawPath(path)
        if self.phase < 0.29 and self.objectName() in ("headerTitle", "brandLine", "moduleTitle"):
            rect = path.boundingRect()
            pos = rect.left() + (rect.width() + 40) * self.phase / 0.29 - 20
            light = QLinearGradient(pos - 20, 0, pos + 20, 0)
            light.setColorAt(0, QColor(255, 255, 255, 0))
            light.setColorAt(0.5, QColor(255, 255, 255, 120))
            light.setColorAt(1, QColor(255, 255, 255, 0))
            p.save()
            p.setClipPath(path)
            p.fillRect(rect, light)
            p.restore()
        p.end()


class CreatorCredit(DepthLabel):
    """Reveal the creator's name after fifty deliberate clicks on the credit."""

    SECRET = "亗--DムNKラY--亗"
    REVEALED = "Created by Dava2K7"

    def __init__(self):
        super().__init__(self.SECRET)
        self.setObjectName("creatorCredit")
        font_id = QFontDatabase.addApplicationFont(str(resource("credit_font.ttf")))
        families = QFontDatabase.applicationFontFamilies(font_id) if font_id >= 0 else []
        self.font_family = families[0] if families else "Segoe UI Symbol"
        self.setFont(QFont(self.font_family))
        self._hidden_font_family = self.font_family
        self._hidden_style = self.styleSheet()
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.click_count = 0
        self.reveal_timer = QTimer(self)
        self.reveal_timer.setSingleShot(True)
        self.reveal_timer.timeout.connect(self._hide_credit)

    def _hide_credit(self):
        self.font_family = self._hidden_font_family
        self.setFont(QFont(self.font_family))
        self.setStyleSheet(self._hidden_style)
        self.setText(tr(self.SECRET))
        self.click_count = 0
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(
            event.position().toPoint()
        ):
            if self.click_count < 50:
                self.click_count += 1
                if self.click_count == 50:
                    self._hidden_style = self.styleSheet()
                    self.font_family = "Segoe UI"
                    self.setFont(QFont(self.font_family))
                    self.setStyleSheet(f'{self._hidden_style} font-family: "Segoe UI";')
                    self.setText(tr(self.REVEALED))
                    self.setCursor(Qt.CursorShape.ArrowCursor)
                    self.reveal_timer.start(5000)
            event.accept()
            return
        super().mouseReleaseEvent(event)


class DepthComboBox(QComboBox):
    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setPen(QPen(QColor(255, 255, 255, 48), 1))
        p.drawLine(5, 2, self.width() - 38, 2)
        p.setPen(QPen(QColor(0, 0, 0, 180), 2))
        p.drawLine(4, self.height() - 2, self.width() - 3, self.height() - 2)
        p.end()


class DepthSpinBox(QSpinBox):
    def event(self, event):
        result = super().event(event)
        if event.type() in (QEvent.Type.StyleChange, QEvent.Type.PolishRequest):
            QTimer.singleShot(0, self, self._fit_editor)
        return result

    def _fit_editor(self):
        # Some native styles collapse SC_SpinBoxEditField to one pixel when
        # buttons are hidden and custom padding is applied. Size the editor
        # explicitly so the visible value is also the mouse/keyboard target.
        self.lineEdit().setGeometry(self.rect().adjusted(18, 4, -12, -4))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit_editor()

    def showEvent(self, event):
        super().showEvent(event)
        self._fit_editor()

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setPen(QPen(QColor(255, 255, 255, 48), 1))
        p.drawLine(5, 2, self.width() - 5, 2)
        p.setPen(QPen(QColor(0, 0, 0, 180), 2))
        p.drawLine(4, self.height() - 2, self.width() - 3, self.height() - 2)
        p.end()


STYLE = """
QWidget { color: #f5f0f1; font-family: 'Bahnschrift', 'Segoe UI'; font-size: 14px; }
QMainWindow { background: #050609; }
QLabel { background: transparent; }
QLabel#headerTitle { color: #fff7f8; font-family: 'Bahnschrift SemiCondensed', 'Segoe UI'; font-size: 29px; font-weight: 800; }
QLabel#brandLine { color: #f28091; font-family: 'Bahnschrift SemiCondensed', 'Segoe UI'; font-size: 15px; font-weight: 800; }
QLabel#micro { color: #d7384d; font-family: 'Consolas'; font-size: 11px; font-weight: 700; }
QLabel#code { color: #8d8e98; font-family: 'Consolas'; font-size: 11px; }
QLabel#moduleTitle { color: #f4eff1; font-family: 'Bahnschrift SemiCondensed', 'Segoe UI'; font-size: 19px; font-weight: 700; }
QLabel#section { color: #f8f3f4; font-family: 'Bahnschrift SemiCondensed', 'Segoe UI'; font-size: 21px; font-weight: 700; }
QLabel#fieldLabel { color: #d09aa6; font-family: 'Consolas'; font-size: 11px; font-weight: 700; }
QLabel#hint { color: #8d8990; font-size: 12px; }
QLabel#statusTitle { color: #fff7f8; font-family: 'Bahnschrift SemiCondensed', 'Segoe UI'; font-size: 27px; font-weight: 700; }
QLabel#detail { color: #aaa5ae; font-size: 12px; }
QLabel#badge { color: #ff5870; font-family: 'Consolas'; font-size: 11px; font-weight: 700; }
QLabel#count { color: #ff344f; font-family: 'Bahnschrift SemiCondensed', 'Segoe UI'; font-size: 42px; font-weight: 700; }
QLabel#monitorValue { color: #f8e8eb; font-family: 'Consolas'; font-size: 12px; font-weight: 700; }
QLabel#footer { color: #b8aab2; font-family: 'Consolas'; font-size: 10px; }
/* Explicit affordances: interactive footer captions should look like buttons. */
QPushButton#footerInfoText, QPushButton#footerAction {
    color: #f0c1cb;
    font-family: 'Consolas'; font-size: 11px; font-weight: 700;
    border: 1px solid #833447; border-radius: 5px;
    background: #28171e; padding: 0px 9px; min-height: 21px; max-height: 21px;
}
QPushButton#footerInfoText:hover, QPushButton#footerAction:hover {
    color: #fff3f5; border-color: #ef617b; background: #502331;
}
QPushButton#footerInfoText:pressed, QPushButton#footerAction:pressed {
    background: #742b42;
}
QPushButton#footerInfoText:focus, QPushButton#footerAction:focus {
    border-color: #ff8396;
}
QPushButton#footerAction:disabled { color: #826e75; border-color: #402d34; background: #1a1518; }
/* Settings, selection and history dialogues use visually obvious controls. */
QDialog QPushButton {
    color: #ffe8ed; font-size: 12px; font-weight: 700;
    background: #502130; border: 1px solid #b54860;
    border-radius: 5px; min-height: 23px; padding: 6px 11px;
}
QDialog QPushButton:hover { background: #802d46; border-color: #ff7189; }
QDialog QPushButton:pressed { background: #982f4a; }
QDialog QPushButton:disabled { color: #86727b; background: #272027; border-color: #493641; }
QLabel#creatorCredit { color: #df9fac; font-family: 'Droid Credit Symbols'; font-size: 13px; }
QLabel#artCaption { color: #bb9ca5; font-family: 'Consolas'; font-size: 10px; font-weight: 700; }
QPushButton { background: transparent; border: none; min-height: 25px; padding: 9px 12px; font-size: 14px; font-weight: 700; }
QComboBox, QSpinBox { color: #f8f0f2; font-family: 'Bahnschrift SemiCondensed', 'Bahnschrift', 'Segoe UI'; font-size: 15px; font-weight: 600; background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #4b444d,stop:.07 #272a32,stop:.38 #191b22,stop:.62 #0e1016,stop:1 #07090c); border: 1px solid #5e5b64; border-left: 3px solid #bd2039; border-bottom: 2px solid #040408; border-radius: 0px; padding: 8px 12px; min-height: 25px; }
QComboBox:hover, QSpinBox:hover { border-color: #ed4159; }
QComboBox:focus, QSpinBox:focus { border-color: #ff657b; }
QComboBox:disabled, QSpinBox:disabled { color: #897e86; background: #18191e; border-color: #343039; }
QComboBox::drop-down { border: none; width: 32px; background: #18191e; }
QComboBox QAbstractItemView { background: #15171c; color: #f9edf0; border: 1px solid #923046; selection-background-color: #9f1d35; }
QToolTip { color: #fff7f8; background: #281820; border: 1px solid #a7364a; }
"""


def label(text, name=None, wrap=False):
    w = DepthLabel(text)
    if name:
        w.setObjectName(name)
    w.setWordWrap(wrap)
    return w


class PintSupportButton(QPushButton):
    """Optional dashboard-only creator support link."""

    base_height = 32
    support_url = "https://paypal.me/Movbuster"
    glass = QRectF(175, 27, 209, 376)
    caption = QRectF(87, 406, 384, 43)

    def __init__(self):
        super().__init__("")
        self.setObjectName("pintSupportButton")
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setStyleSheet("background: transparent; border: none; padding: 0;")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        name = {
            "es": "Invítame a una cerveza (PayPal)",
            "fr": "Offrez-moi une bière (PayPal)",
            "de": "Spendiere mir ein Bier (PayPal)",
            "pt-BR": "Pague-me uma cerveja (PayPal)",
            "it": "Offrimi una birra (PayPal)",
        }.get(current_language(), "Buy me a pint (PayPal)")
        self.setAccessibleName(name)
        self.setToolTip(name)
        self.art = QImage(str(asset_path("overlay_pint.png")))
        self.available = (
            not self.art.isNull()
            and self.art.size().width() == 560
            and self.art.size().height() == 512
        )
        self.fit(100)
        self.set_interactive(True)
        self.clicked.connect(self.open_support_page)

    def fit(self, scale):
        f = scale / 100
        self.setFixedSize(max(30, round(74 * f)), max(13, round(self.base_height * f)))

    def set_interactive(self, enabled):
        enabled = bool(enabled and self.available)
        self.setEnabled(enabled)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, not enabled)

    def open_support_page(self):
        if self.available and self.isEnabled() and self.isVisible():
            return QDesktopServices.openUrl(QUrl(self.support_url))
        return False

    def paintEvent(self, event):
        if not self.available:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        f = self.height() / self.base_height
        p.translate(self.width() / 2, 0)
        p.scale(f, f)
        h = 30
        w = h * self.glass.width() / self.glass.height()
        p.drawImage(QRectF(-w / 2, 1, w, h), self.art, self.glass)
        tw = 59
        th = tw * self.caption.height() / self.caption.width()
        x, y = -tw / 2, 16 - th / 2
        p.drawImage(QRectF(x, y, tw, th), self.art, self.caption)
        p.end()


class Clicker(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.MSWindowsFixedSizeDialogHint
        )
        self.setWindowTitle(tr("Droid Tycoon DroidOps"))
        self.setWindowIcon(QIcon(str(resource("app.ico"))))
        self.setFixedSize(1080, 780)
        self._dashboard_view = None
        self._dashboard_scene = None
        self._dashboard_proxy = None
        self._dashboard_screen = None
        self._dashboard_fit_key = None
        self.pad = None
        self.pad_lock = threading.Lock()
        self.stop_event = threading.Event()
        self.worker = None
        self.running = False
        self.f8_down = False
        self.f9_down = False
        self.f10_down = False
        self._manual_drag = None
        self._manual_resize = None
        self.events = Events()
        self.events.count.connect(self.on_count)
        self.events.finished.connect(self.on_finished)
        self.events.tested.connect(self.on_tested)
        self.events.error.connect(self.on_error)
        self.events.mission_status.connect(self.on_mission_status)
        self.settings = QSettings("Dane Vanzino", "Droid Tycoon Auto Clicker V1")
        self.droid_alert = DroidAlert(
            self, self.settings, foreground_fortnite, is_fortnite_window, resource
        )
        self.build_ui()
        self.drop_timers = DropTimers(
            self, self.settings, self.drop_btn, foreground_fortnite, client_area, is_fortnite_window
        )
        self.timer_menu = TimerMenu(self, self.drop_timers)
        self._game_button_visibility = None
        self.game_buttons = GameButtonOverlay(
            self,
            foreground_fortnite,
            client_area,
            lambda: user32.GetForegroundWindow(),
            lambda hwnd: user32.IsWindowVisible(hwnd) and not user32.IsIconic(hwnd),
            visible_probe=self._button_game_point,
            locate_game=lambda: self.drop_timers.game_window(),
            panel_openers={
                "srb_btn": lambda: open_reference_menu(self, owner=self.game_buttons.dock),
                "credit_btn": lambda: self.credit_dialog.open_panel(
                    overlay_parent=self.game_buttons.dock
                ),
                "drop_btn": lambda: self.timer_menu.open(
                    modeless=True, panel_parent=self.game_buttons.dock
                ),
                "cb23_btn": lambda: self.configure_cb23(
                    modeless=True, panel_parent=self.game_buttons.dock
                ),
                "watch_status_info_text_btn": lambda: self.droid_alert.configure(
                    self.game_buttons.dock, modeless=True
                ),
                "alert_history_btn": lambda: self.droid_alert.show_history(
                    modeless=True, parent=self.game_buttons.dock
                ),
            },
            start=not bool(os.environ.get("DROIDOPS_HEALTH_CHECK")),
        )
        self.overlay_btn.clicked.connect(self.game_buttons.open_settings)
        # Optional per-user preference. A remembered notification crop follows
        # the Fortnite client and never needs to be redrawn after installation.
        if (
            not os.environ.get("DROIDOPS_HEALTH_CHECK")
            and self.droid_alert.auto_start_enabled
            and self.droid_alert.saved_target()
        ):
            QTimer.singleShot(700, self.droid_alert.start_saved)
        self._install_frame_watchdog()
        QApplication.instance().installEventFilter(self)
        self.hotkey_timer = QTimer(self)
        self.hotkey_timer.timeout.connect(self.poll_hotkey)
        self.hotkey_timer.start(40)

    def _button_game_point(self, hwnd, x, y):
        if self._game_button_visibility is None:
            self._game_button_visibility = FortniteVisibility(is_fortnite_window)
        return self._game_button_visibility.window_at_centre((x, y, x + 1, y + 1)) == hwnd

    def build_ui(self):
        base = RootSurface()
        base.setObjectName("root")
        self.dashboard_root = base
        self.setCentralWidget(base)
        outer = QVBoxLayout(base)
        self.outer_layout = outer
        outer.setContentsMargins(9, 9, 9, 8)
        outer.setSpacing(8)

        header = ChromePanel("header")
        header.setFixedHeight(91)
        hb = QHBoxLayout(header)
        hb.setContentsMargins(25, 11, 28, 11)
        hb.setSpacing(14)
        self.header_layout = hb
        brand = QVBoxLayout()
        brand.setSpacing(0)
        brand.setContentsMargins(0, 4, 0, 0)  # Two-pixel optical nudge down.
        self.brand_line = label(tr("DROID TYCOON"), "brandLine")
        self.brand_line.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter)
        self.product_title = label(tr("DROIDOPS"), "headerTitle")
        self.product_title.setAlignment(
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter
        )
        brand.addStretch()
        brand.addWidget(self.brand_line)
        brand.addWidget(self.product_title)
        brand.addStretch()
        hb.addLayout(brand)
        hb.addStretch()
        self.header_input_status = QWidget(header)
        status_stack = QVBoxLayout(self.header_input_status)
        status_stack.setContentsMargins(0, 0, 4, 0)
        status_stack.setSpacing(2)
        status_row = QHBoxLayout()
        status_row.setSpacing(7)
        status_row.addStretch(1)
        self.orb = ModeIndicator()
        self.badge = label(tr("OFFLINE"), "badge")
        status_row.addWidget(self.orb, 0, Qt.AlignmentFlag.AlignVCenter)
        status_row.addWidget(self.badge, 0, Qt.AlignmentFlag.AlignVCenter)
        status_stack.addLayout(status_row)
        self.controller_caption = label(tr("VIRTUAL INPUT   //   XBOX 360"), "code")
        self.controller_caption.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        status_stack.addWidget(self.controller_caption)
        hb.addWidget(self.header_input_status, 0, Qt.AlignmentFlag.AlignVCenter)
        self.header = header
        controls = FrameControlBar(header)
        row = controls.layout()
        for action, handler in (
            ("min", self.showMinimized),
            ("max", self.toggle_maximize),
            ("close", self.close),
        ):
            button = FrameControlButton(action, controls)
            if action == "max":
                button.setEnabled(False)
                button.setToolTip(tr("Window size is fixed"))
                button.setAccessibleName(tr("Window size is fixed"))
            button.clicked.connect(handler)
            row.addWidget(button)
        header.window_controls = controls
        hb.addWidget(controls, 0, Qt.AlignmentFlag.AlignVCenter)
        outer.addWidget(header)

        body = QHBoxLayout()
        body.setSpacing(11)
        self.body_layout = body
        identity = ChromePanel("art")
        identity.setFixedWidth(375)
        self.identity_panel = identity
        iv = QVBoxLayout(identity)
        self.identity_layout = iv
        iv.setContentsMargins(24, 37, 24, 35)
        iv.setSpacing(8)
        iv.addStretch(1)
        self.art = ArtworkWidget()
        iv.addWidget(self.art)
        iv.addSpacing(10)
        self.creator_credit = CreatorCredit()
        self.creator_credit.setAlignment(
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter
        )
        self.creator_credit.setFixedHeight(36)
        iv.addWidget(self.creator_credit)
        self.pint_support = PintSupportButton()
        self.pint_support.setVisible(self.pint_support.available)
        self.creator_arrows = ChevronRail()
        self.creator_support_layout = QHBoxLayout()
        self.creator_support_layout.setContentsMargins(0, 0, 0, 0)
        self.creator_support_layout.setSpacing(10)
        self.creator_support_layout.addStretch(1)
        self.creator_support_layout.addWidget(self.creator_arrows, 0, Qt.AlignmentFlag.AlignVCenter)
        self.creator_support_layout.addWidget(self.pint_support, 0, Qt.AlignmentFlag.AlignVCenter)
        self.creator_support_layout.addStretch(1)
        iv.addLayout(self.creator_support_layout)
        iv.addStretch(1)
        # Share the right instrument column's full height: its lower border
        # must line up precisely with the Live Telemetry lower border.
        identity.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        body.addWidget(identity, 0)

        right = QVBoxLayout()
        right.setSpacing(0)
        self.right_layout = right
        statusPanel = ChromePanel("status")
        statusPanel.setFixedHeight(103)
        self.status_panel = statusPanel
        sr = QHBoxLayout(statusPanel)
        sr.setContentsMargins(23, 35, 22, 21)
        sr.setSpacing(12)
        self.status_layout = sr
        st = QVBoxLayout()
        st.setSpacing(1)
        self.status = label(tr("Not connected"), "statusTitle")
        self.detail = label(tr("Connect the virtual controller to begin."), "detail", True)
        st.addWidget(self.status)
        st.addWidget(self.detail)
        sr.addLayout(st, 1)
        self.credit_readout = CreditDashboardReadout(self)
        credit_space = QWidget(statusPanel)
        credit_space.setMinimumWidth(90)
        credit_space.setMaximumWidth(230)
        credit_space.setFixedHeight(48)
        credit_space.setStyleSheet("background:transparent;border:none;")
        credit_space.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        sr.addWidget(credit_space, 2, Qt.AlignmentFlag.AlignVCenter)
        self.connect_btn = GlossButton(tr("CONNECT"), "connect")
        self.connect_btn.setMinimumWidth(126)
        self.connect_btn.clicked.connect(self.connect_pad)
        right_slot = QHBoxLayout()
        right_slot.setContentsMargins(0, 0, 0, 0)
        right_slot.addStretch()
        right_slot.addWidget(self.connect_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        sr.addLayout(right_slot, 1)
        right.addWidget(statusPanel)
        right.addSpacing(9)
        self.after_status = right.itemAt(right.count() - 1).spacerItem()

        config = ChromePanel("config")
        config.setFixedHeight(252)
        self.config_panel = config
        cv = QVBoxLayout(config)
        cv.setContentsMargins(22, 33, 22, 23)
        cv.setSpacing(0)
        self.config_layout = cv
        titleRow = QHBoxLayout()
        self.config_title = label(tr("SIGNAL CONFIGURATION"), "micro")
        titleRow.addWidget(self.config_title)
        titleRow.addStretch()
        self.config_manual = label(tr("MANUAL OVERRIDE"), "code")
        titleRow.addWidget(self.config_manual)
        cv.addLayout(titleRow)
        cv.addSpacing(8)
        self.config_gap_1 = cv.itemAt(cv.count() - 1).spacerItem()
        self.input_label = label(tr("CONTROLLER INPUT"), "fieldLabel")
        cv.addWidget(self.input_label)
        cv.addSpacing(6)
        self.config_gap_2 = cv.itemAt(cv.count() - 1).spacerItem()
        self.control = DepthComboBox()
        for control in CONTROLS:
            self.control.addItem(tr(control), control)
        self.control.setStyleSheet(
            f'QComboBox::down-arrow {{ image: url("{resource("chevron.png").as_posix()}"); width: 16px; height: 16px; }}'
        )
        cv.addWidget(self.control)
        cv.addSpacing(6)
        self.config_gap_3 = cv.itemAt(cv.count() - 1).spacerItem()
        timing = QHBoxLayout()
        timing.setSpacing(14)
        self.timing_layout = timing
        c1 = QVBoxLayout()
        c1.setSpacing(5)
        self.interval_label = label(tr("INTERVAL  /  MS"), "fieldLabel")
        c1.addWidget(self.interval_label)
        self.interval = DepthSpinBox()
        self.interval.setRange(75, 60000)
        self.interval.setSingleStep(25)
        self.interval.setValue(self.settings.value("timing/interval_ms", 500, type=int))
        self.interval.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.interval.setKeyboardTracking(False)
        self.interval.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        c1.addWidget(self.interval)
        timing.addLayout(c1, 1)
        c2 = QVBoxLayout()
        c2.setSpacing(5)
        self.pulse_label = label(tr("PULSE  /  MS"), "fieldLabel")
        c2.addWidget(self.pulse_label)
        self.pulse = DepthSpinBox()
        self.pulse.setRange(10, 59999)
        self.pulse.setSingleStep(5)
        self.pulse.setValue(self.settings.value("timing/pulse_ms", 45, type=int))
        self.pulse.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.pulse.setKeyboardTracking(False)
        self.pulse.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        c2.addWidget(self.pulse)
        timing.addLayout(c2, 1)
        cv.addLayout(timing)
        self.timing_left = c1
        self.timing_right = c2
        cv.addSpacing(6)
        self.config_gap_4 = cv.itemAt(cv.count() - 1).spacerItem()
        self.hint_label = label(tr("PULSE DURATION MUST BE SHORTER THAN INTERVAL"), "hint")
        cv.addWidget(self.hint_label)
        cv.addStretch()
        right.addWidget(config)
        right.addSpacing(9)
        self.after_config = right.itemAt(right.count() - 1).spacerItem()

        monitor = ChromePanel("monitor")
        self.monitor_panel = monitor
        mv = QVBoxLayout(monitor)
        mv.setContentsMargins(22, 26, 22, 17)
        mv.setSpacing(0)
        self.monitor_layout = mv
        mh = QHBoxLayout()
        mh.addWidget(label(tr("LIVE TELEMETRY"), "micro"))
        mh.addStretch()
        self.control_readout = label(tr("Right Trigger"), "monitorValue")
        mh.addWidget(self.control_readout)
        mv.addLayout(mh)
        signal = QHBoxLayout()
        signal.setSpacing(9)
        countcol = QVBoxLayout()
        countcol.setSpacing(0)
        self.count = label(tr("0"), "count")
        countcol.addWidget(self.count)
        self.count_label = label(tr("PULSES SENT"), "fieldLabel")
        countcol.addWidget(self.count_label)
        countcol.addStretch()
        signal.addLayout(countcol)
        self.dial = DutyDial()
        signal.addWidget(self.dial)
        linecol = QVBoxLayout()
        linecol.setSpacing(0)
        self.visual = PulseCanvas()
        trace_key = "appearance/pulseGlow"
        self.visual.trace_switch.setChecked(self.settings.value(trace_key, True, type=bool))
        self.visual.trace_switch.toggled.connect(
            lambda enabled: self.settings.setValue(trace_key, enabled)
        )
        self.events.trace_edge.connect(self.visual.record_edge, Qt.ConnectionType.QueuedConnection)
        linecol.addWidget(self.visual)
        signal.addLayout(linecol, 1)
        self.mono = MonoWalker()
        signal.addWidget(self.mono, 0, Qt.AlignmentFlag.AlignVCenter)
        mv.addLayout(signal)
        # No trailing spacer: it previously placed Live Telemetry 9px above
        # the matching Actuation Device frame despite sharing one body row.
        right.addWidget(monitor, 1)
        self.interval.valueChanged.connect(self.update_visual)
        self.pulse.valueChanged.connect(self.update_visual)
        self.control.currentTextChanged.connect(self.update_visual)

        # Main actions span the complete window beneath both instrument panels.
        actions = QHBoxLayout()
        actions.setSpacing(9)
        self.actions_layout = actions
        self.srb_btn = GlossButton(tr("SRB PATH/FUSION"), "secondary")
        self.srb_btn.setToolTip(tr("Open the six SRB cycle paths and the Fusion Recipe Guide"))
        self.srb_btn.clicked.connect(lambda: open_reference_menu(self))
        self.start_btn = GlossButton(tr("▶   AUTO SCRAP"), "primary")
        self.start_btn.setToolTip(
            tr("Repeat the selected input. Nudge only while Playtime Reward is counting down.")
        )
        self.start_btn.clicked.connect(self.start)
        self.credit_btn = GlossButton(tr("CREDIT TARGET"), "secondary")
        self.credit_btn.setToolTip(tr("Preview your balance or arm PC shutdown at a credit target"))
        self.credit_dialog = CreditDialog(self)
        self.credit_dialog.state_changed.connect(self.credit_state)
        self.credit_btn.clicked.connect(self.credit_dialog.open_panel)
        self.drop_btn = GlossButton(tr("TIMERS/ALERTS"), "secondary")
        self.drop_btn.setToolTip(tr("Droid Watch, World Mission, Rebirth, and Droid Drop Timer"))
        self.cb23_btn = GlossButton(tr("F9  ·  CB-23 LOOP"), "secondary")
        self.cb23_btn.setToolTip(tr("Open CB-23 settings. F9 starts the loop with saved settings."))
        self.cb23_btn.clicked.connect(self.configure_cb23)
        self.stop_btn = GlossButton(tr("F8  ·  STOP"), "danger")
        self.stop_btn.setToolTip(tr("Stop the current action (F8)"))
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self.stop)
        for button in (
            self.srb_btn,
            self.start_btn,
            self.credit_btn,
            self.drop_btn,
            self.cb23_btn,
            self.stop_btn,
        ):
            actions.addWidget(button, 1)
        body.addLayout(right, 1)
        outer.addLayout(body, 1)
        outer.addLayout(actions)

        footerBar = FooterRail()
        self.footer_bar = footerBar
        footer = QHBoxLayout(footerBar)
        footer.setContentsMargins(17, 5, 17, 5)
        # The footer shows the live Watch status and opens its settings.
        # Keep the separate circled-i guide immediately to its right.
        self.watch_status_info_text_btn = QPushButton(tr("DROID WATCH INFO"))
        self.watch_status_info_text_btn.setObjectName("footerInfoText")
        self.watch_status_info_text_btn.setAccessibleName(tr("Droid Watch Info: open settings"))
        self.watch_status_info_text_btn.setToolTip(tr("Open Droid Watch settings"))
        self.watch_status_info_text_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.watch_status_info_text_btn.clicked.connect(lambda: self.droid_alert.configure())
        self.watch_status_info_btn = RoundInfoButton()
        self.watch_status_info_btn.setObjectName("watchStatusInfo")
        self.watch_status_info_btn.setAccessibleName(tr("Droid Watch status information"))
        self.watch_status_info_btn.setToolTip(tr("Open the complete Droid Watch status guide"))
        self.watch_status_info_btn.clicked.connect(self.show_watch_status_info)
        watch_actions = QHBoxLayout()
        watch_actions.setContentsMargins(0, 0, 0, 0)
        watch_actions.setSpacing(5)
        watch_caption = QVBoxLayout()
        watch_caption.setContentsMargins(0, 2, 0, 0)
        watch_caption.addWidget(self.watch_status_info_text_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        watch_actions.addLayout(watch_caption)
        watch_actions.addWidget(self.watch_status_info_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        footer.addLayout(watch_actions)
        info_actions = QHBoxLayout()
        info_actions.setContentsMargins(0, 2, 0, 0)
        footer.addLayout(info_actions)
        self.timer_status = QPushButton(tr("TIMERS OFF"))
        self.timer_status.setObjectName("footerAction")
        self.timer_status.setFixedHeight(23)
        self.timer_status.setAttribute(Qt.WidgetAttribute.WA_LayoutUsesWidgetRect)
        self.timer_status.setMinimumWidth(190)
        self.timer_status.setCursor(Qt.CursorShape.PointingHandCursor)
        info_actions.addWidget(self.timer_status, 0, Qt.AlignmentFlag.AlignVCenter)
        self._watch_footer_state = "OFF"
        footer.addStretch()
        # Retain the original one-shot controller test without making it the
        # primary Watch Droid action; this is used by the controller routines.
        self.input_test_btn = QPushButton(tr("TEST INPUT"))
        self.input_test_btn.setToolTip(
            tr("Send one test controller pulse and a short anti-idle nudge")
        )
        self.input_test_btn.setObjectName("footerAction")
        self.input_test_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.input_test_btn.clicked.connect(self.test_pulse)
        right_actions = QHBoxLayout()
        right_actions.setContentsMargins(0, 2, 0, 0)
        self.overlay_btn = QPushButton(tr("OVERLAYS"))
        self.overlay_btn.setObjectName("footerAction")
        self.overlay_btn.setToolTip(tr("Size, position and lock the Fortnite button overlays"))
        self.overlay_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        right_actions.addWidget(self.overlay_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        right_actions.addWidget(self.input_test_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        footer.addLayout(right_actions)
        self.alert_history_btn = QPushButton(tr("HISTORY  0"))
        self.alert_history_btn.setToolTip(tr("View time-stamped droid alarms in this session only"))
        self.alert_history_btn.setObjectName("footerAction")
        self.alert_history_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.alert_history_btn.clicked.connect(self.droid_alert.show_history)
        self.droid_alert.history_changed.connect(
            lambda count: self.alert_history_btn.setText(tr(f"HISTORY  {count}"))
        )
        right_actions.addWidget(self.alert_history_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        for button in (
            self.watch_status_info_text_btn,
            self.overlay_btn,
            self.input_test_btn,
            self.alert_history_btn,
        ):
            button.setFixedHeight(23)
            button.setAttribute(Qt.WidgetAttribute.WA_LayoutUsesWidgetRect)
        outer.addWidget(footerBar)
        self.update_visual()
        self.droid_alert.state_changed.connect(self.update_alarm_button)
        self.update_alarm_button(self.droid_alert.state)
        self.apply_reference_layout()

    def _install_frame_watchdog(self):
        """Log real GUI-thread stalls without inserting extra paints or blocking IO."""
        import logging
        from logging.handlers import RotatingFileHandler
        import tempfile

        self._gui_lag_log = logging.getLogger("droid_ui_stalls")
        if not self._gui_lag_log.handlers:
            self._gui_lag_log.setLevel(logging.INFO)
            self._gui_lag_log.propagate = False
            try:
                folder = (
                    Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir()))
                    / "DroidTycoonAutoClicker"
                )
                folder.mkdir(parents=True, exist_ok=True)
                handler = RotatingFileHandler(
                    folder / "ui-stalls.log", maxBytes=256 * 1024, backupCount=1, encoding="utf-8"
                )
                handler.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
                self._gui_lag_log.addHandler(handler)
            except OSError:
                self._gui_lag_log.addHandler(logging.NullHandler())
        self._gui_watch_interval = 100
        self._gui_last_tick = time.monotonic()
        self._gui_last_report = 0.0
        self._gui_lag_timer = QTimer(self)
        self._gui_lag_timer.setTimerType(Qt.TimerType.CoarseTimer)
        self._gui_lag_timer.timeout.connect(self._check_frame_stalls)
        self._gui_lag_timer.start(self._gui_watch_interval)

    def _check_frame_stalls(self):
        now = time.monotonic()
        elapsed_ms = (now - self._gui_last_tick) * 1000
        self._gui_last_tick = now
        if elapsed_ms > 220 and not self.isMinimized() and now - self._gui_last_report >= 1.0:
            self._gui_last_report = now
            self._gui_lag_log.info(
                "GUI callback gap=%.0fms watcher_active=%s clicker_running=%s",
                elapsed_ms,
                self.droid_alert.active,
                self.running,
            )

    def apply_reference_layout(self):
        """Keep the supplied native dashboard layout at its reference size."""
        s = max(1.0, min(self.width() / 1200, self.height() / 780, 1.38))
        if getattr(self, "_layout_scale", None) == round(s, 2):
            return
        self._layout_scale = round(s, 2)
        n = lambda value: round(value * s)
        t = s - 1
        self.outer_layout.setContentsMargins(
            round(9 + 11.5 * t), round(9 + 11.5 * t), 9, round(8 + 6 * t)
        )
        self.outer_layout.setSpacing(round(8 + 14 * t))
        self.header.setFixedHeight(round(91 + 141 * t))
        self.header_layout.setContentsMargins(
            round(25 + 46 * t), round(11 + 29 * t), round(28 + 78 * t), round(11 + 29 * t)
        )
        self.body_layout.setSpacing(round(11 + 6 * t))
        self.identity_panel.setFixedWidth(round(375 + 548 * t))
        # The droid panel fills the full body row, matching the bottom of
        # Live Telemetry. A stretch above its bottom caption absorbs height.
        self.identity_layout.setContentsMargins(
            round(24 + 34 * t), round(24 + 65 * t), round(24 + 20 * t), round(22 + 52 * t)
        )
        self.identity_layout.setSpacing(round(6 + 17 * t))
        # The header and artwork column share the outer left edge.
        art_margins = self.identity_layout.contentsMargins()
        brand_width = (
            self.identity_panel.width()
            + art_margins.left()
            - art_margins.right()
            - 2 * self.header_layout.contentsMargins().left()
        )
        self.brand_line.setFixedWidth(brand_width)
        self.product_title.setFixedWidth(brand_width)
        # Maintain the centred pint/arrows pair under the gamer tag.
        self.pint_support.fit(round(100 * s))
        self.creator_arrows.setFixedSize(n(105), n(34))
        self.creator_support_layout.setSpacing(n(10))
        self.art.setFixedHeight(420)
        self.status_panel.setFixedHeight(round(103 + 143 * t))
        self.status_layout.setContentsMargins(
            round(23 + 43 * t), round(35 + 34 * t), round(22 + 35 * t), round(21 + 14 * t)
        )
        self.after_status.changeSize(0, round(9 + 20 * t))
        self.config_panel.setFixedHeight(round(245 + 359 * t))
        self.config_layout.setContentsMargins(
            round(22 + 46 * t), round(33 + 66 * t), round(22 + 31 * t), round(23 + 32 * t)
        )
        for label_widget, height in (
            (self.config_title, 20),
            (self.config_manual, 20),
            (self.input_label, 18),
            (self.interval_label, 18),
            (self.pulse_label, 18),
            (self.hint_label, 20),
        ):
            label_widget.setFixedHeight(round(height if s > 1.1 else max(16, height - 2)))
        for spacer, small, large in (
            (self.config_gap_1, 8, 22),
            (self.config_gap_2, 6, 17),
            (self.config_gap_3, 6, 10),
            (self.config_gap_4, 6, 16),
        ):
            spacer.changeSize(0, round(small + (large - small) * min(1, t / 0.348)))
        self.timing_left.setSpacing(round(5 + 12 * t))
        self.timing_right.setSpacing(round(5 + 12 * t))
        self.timing_layout.setSpacing(round(14 + 17 * t))
        self.config_layout.invalidate()
        self.after_config.changeSize(0, round(9 - 9 * t))
        self.monitor_layout.setContentsMargins(
            round(22 + 44 * t), round(26 + 40 * t), round(22 + 23 * t), round(17 + 10 * t)
        )
        self.dial.setFixedSize(n(108), n(108))
        self.visual.setFixedHeight(round(94 + 40 * t))
        self.credit_readout.setFixedHeight(61)
        self.credit_readout.setMaximumWidth(round(230 + 100 * t))
        self.count.setMinimumWidth(round(74 + 67 * t))
        self.mono.setFixedSize(round(100 + 100 * t), round(125 + 85 * t))
        self.right_layout.invalidate()
        self.actions_layout.setSpacing(round(9 + 12 * t))
        self.footer_bar.setFixedHeight(round(39 + 43 * t))
        for button in (
            self.srb_btn,
            self.start_btn,
            self.credit_btn,
            self.drop_btn,
            self.cb23_btn,
            self.stop_btn,
        ):
            button.setFixedHeight(round(40 + 63 * t))
        self.connect_btn.setFixedSize(round(126 + 172 * t), round(43 + 40 * t))
        self.control.setFixedHeight(round(43 + 63 * t))
        self.interval.setFixedHeight(round(43 + 63 * t))
        self.pulse.setFixedHeight(round(43 + 63 * t))
        control_min = round(25 + 60 * t)
        self.control.setStyleSheet(
            f"QComboBox {{ min-height: {control_min}px; }} "
            f'QComboBox::down-arrow {{ image: url("{resource("chevron.png").as_posix()}"); width: 16px; height: 16px; }}'
        )
        for spin in (self.interval, self.pulse):
            spin.setStyleSheet(f"QSpinBox {{ min-height: {control_min}px; }}")
        button_min = round(25 + 55 * t)
        for button in (
            self.srb_btn,
            self.start_btn,
            self.credit_btn,
            self.drop_btn,
            self.cb23_btn,
            self.stop_btn,
            self.connect_btn,
        ):
            button.setStyleSheet(f"QPushButton {{ min-height: {button_min}px; }}")
        self.header.window_controls.setFixedSize(round(140 + 201 * t), round(34 + 57 * t))
        self.header.window_controls.layout().setContentsMargins(
            round(4 + 1 * t), round(2 + 5 * t), round(4 + 1 * t), round(2 + 5 * t)
        )
        for button in self.header.window_controls.findChildren(FrameControlButton):
            button.setFixedSize(round(44 + 69 * t), round(30 + 40 * t))
        # Keep typography aligned with the fixed panel and control geometry.
        ratio = min(1.0, t / 0.348)
        target_sizes = {
            "headerTitle": (29, 39),
            "brandLine": (20, 27),
            "moduleTitle": (19, 24),
            "statusTitle": (27, 35),
            "count": (42, 56),
            "micro": (11, 15),
            "code": (11, 14),
            "fieldLabel": (11, 14),
            "hint": (12, 16),
            "detail": (12, 16),
            "footer": (10, 13),
            "creatorCredit": (25, 25),
            "artCaption": (10, 13),
            "badge": (11, 14),
            "monitorValue": (12, 15),
        }
        for field in self.findChildren(DepthLabel):
            sizes = target_sizes.get(field.objectName())
            if sizes:
                family = (
                    f'font-family: "{field.font_family}";'
                    if isinstance(field, CreatorCredit)
                    else ""
                )
                font_size = round(sizes[0] + (sizes[1] - sizes[0]) * ratio)
                field.setStyleSheet(f"{family} font-size: {font_size}px;")
                field.setProperty(
                    "reference_condensed",
                    field.objectName()
                    in ("headerTitle", "brandLine", "moduleTitle", "statusTitle"),
                )
                field.update()
        value_font = round(15 + 5 * ratio)
        self.control.setStyleSheet(
            f"QComboBox {{ min-height: {control_min}px; font-size: {value_font}px; }} "
            f'QComboBox::down-arrow {{ image: url("{resource("chevron.png").as_posix()}"); width: 16px; height: 16px; }}'
        )
        for spin in (self.interval, self.pulse):
            spin.setStyleSheet(
                f"QSpinBox {{ min-height: {control_min}px; font-size: {value_font}px; }}"
            )

    def dashboard_available_geometry(self):
        screen = self.screen() or QApplication.primaryScreen()
        return screen.availableGeometry() if screen is not None else QRect(0, 0, 1920, 1080)

    def _bind_dashboard_screen(self, screen):
        if self._dashboard_screen is screen:
            return
        if self._dashboard_screen is not None:
            try:
                self._dashboard_screen.availableGeometryChanged.disconnect(
                    self._schedule_dashboard_fit
                )
                self._dashboard_screen.logicalDotsPerInchChanged.disconnect(
                    self._schedule_dashboard_fit
                )
            except (RuntimeError, TypeError):
                pass
        self._dashboard_screen = screen
        if screen is not None:
            screen.availableGeometryChanged.connect(self._schedule_dashboard_fit)
            screen.logicalDotsPerInchChanged.connect(self._schedule_dashboard_fit)
        self._schedule_dashboard_fit()

    def _schedule_dashboard_fit(self, *_):
        QTimer.singleShot(0, self._fit_dashboard_to_screen)

    def showEvent(self, event):
        super().showEvent(event)
        if not hasattr(self, "dashboard_root"):
            return
        handle = self.windowHandle()
        if handle is not None and not getattr(self, "_dashboard_screen_bound", False):
            self._dashboard_screen_bound = True
            handle.screenChanged.connect(self._bind_dashboard_screen)
            self._bind_dashboard_screen(handle.screen())
        self._fit_dashboard_to_screen()

    def _fit_dashboard_to_screen(self):
        if not hasattr(self, "dashboard_root") or self._manual_drag is not None:
            return
        area = self.dashboard_available_geometry()
        self.fit_dashboard_to_rect(area)

    def fit_dashboard_to_rect(self, area, dpr=None):
        """Keep the normal dashboard intact; scale only on a smaller workspace.

        The compact view renders the real Qt widgets rather than a screenshot.
        Native controls, signal connections, and the independent dialogs remain
        unchanged. On extremely small logical desktops, the canvas can scroll
        rather than making the controls too small to read.
        """
        if area.width() <= 0 or area.height() <= 0:
            return
        base_w, base_h = 1080, 780
        dpr = max(1.0, float(dpr if dpr is not None else self.devicePixelRatioF()))
        if area.width() >= base_w and area.height() >= base_h:
            scale, width, height = 1.0, base_w, base_h
        else:
            aw, ah = max(1, area.width() - 12), max(1, area.height() - 12)
            scale = max(0.72 / dpr, math.floor(min(1.0, aw / base_w, ah / base_h) * 100) / 100)
            width = min(aw, round(base_w * scale) + 2)
            height = min(ah, round(base_h * scale) + 2)
        key = (scale, width, height, area.x(), area.y(), area.width(), area.height())
        if key == self._dashboard_fit_key:
            return
        self._dashboard_fit_key = key
        root = self.dashboard_root
        if scale >= 1.0:
            if self._dashboard_view is not None:
                view = self.takeCentralWidget()
                # Unembed before disposing the scene so it cannot destroy the
                # application's original controls or their live state.
                self._dashboard_proxy.setWidget(None)
                self._dashboard_scene.removeItem(self._dashboard_proxy)
                self._dashboard_proxy = None
                self._dashboard_scene = None
                self._dashboard_view = None
                root.setMinimumSize(0, 0)
                root.setMaximumSize(16777215, 16777215)
                self.setCentralWidget(root)
                view.deleteLater()
                root.show()
        else:
            if self._dashboard_view is None:
                previous = self.takeCentralWidget()
                if previous is not root:
                    if previous is not None:
                        self.setCentralWidget(previous)
                    self._dashboard_fit_key = None
                    return
                root.setParent(None)
                root.setFixedSize(base_w, base_h)
                view = QGraphicsView(self)
                view.setObjectName("compactDashboardView")
                view.setFrameShape(QFrame.Shape.NoFrame)
                view.setStyleSheet(
                    "QGraphicsView { background: #171217; border: 0; }"
                    "QScrollBar:vertical, QScrollBar:horizontal { background: #171217; border: 0; }"
                    "QScrollBar::handle { background: #783649; border: 1px solid #aa5367; border-radius: 3px; }"
                    "QScrollBar::add-line, QScrollBar::sub-line { width: 0px; height: 0px; }"
                )
                view.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
                view.setRenderHints(
                    QPainter.RenderHint.Antialiasing
                    | QPainter.RenderHint.SmoothPixmapTransform
                    | QPainter.RenderHint.TextAntialiasing
                )
                scene = QGraphicsScene(view)
                scene.setSceneRect(0, 0, base_w, base_h)
                proxy = scene.addWidget(root)
                proxy.setPos(0, 0)
                view.setScene(scene)
                self._dashboard_view, self._dashboard_scene, self._dashboard_proxy = (
                    view,
                    scene,
                    proxy,
                )
                self.setCentralWidget(view)
                root.show()
            view = self._dashboard_view
            view.resetTransform()
            view.scale(scale, scale)
            view.setSceneRect(0, 0, base_w, base_h)
        self.setFixedSize(width, height)
        position = self.pos()
        x = max(area.left(), min(position.x(), area.right() - width + 1))
        y = max(area.top(), min(position.y(), area.bottom() - height + 1))
        if x != position.x() or y != position.y():
            self.move(x, y)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "outer_layout") and hasattr(self, "footer_bar"):
            self.apply_reference_layout()

    def toggle_maximize(self):
        # Retain the title-bar symbol without allowing a larger window.
        if self.isMaximized():
            self.showNormal()
        self.header.window_controls.update()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange and hasattr(self, "header"):
            for button in self.header.window_controls.findChildren(FrameControlButton):
                button.update()

    def _resize_edges(self, pos):
        return Qt.Edge(0)  # The compact window cannot be resized.

    def eventFilter(self, obj, event):
        root = getattr(self, "dashboard_root", None)
        if not isinstance(obj, QWidget) or not (
            obj is self
            or self.isAncestorOf(obj)
            or (root is not None and (obj is root or root.isAncestorOf(obj)))
        ):
            return super().eventFilter(obj, event)
        kind = event.type()
        mouse = (
            QEvent.Type.MouseMove,
            QEvent.Type.MouseButtonPress,
            QEvent.Type.MouseButtonRelease,
            QEvent.Type.MouseButtonDblClick,
        )
        if kind not in mouse:
            return super().eventFilter(obj, event)
        global_pos = event.globalPosition().toPoint()
        if kind == QEvent.Type.MouseMove:
            if self._manual_drag and event.buttons() & Qt.MouseButton.LeftButton:
                self.move(global_pos - self._manual_drag)
                return True
            self.unsetCursor()
        elif kind == QEvent.Type.MouseButtonRelease:
            self._manual_drag = None
            self._manual_resize = None
            self._schedule_dashboard_fit()
        elif event.button() == Qt.MouseButton.LeftButton:
            in_header = hasattr(self, "header") and (
                obj is self.header or self.header.isAncestorOf(obj)
            )
            if in_header and not isinstance(obj, (FrameControlButton, PintSupportButton)):
                if kind == QEvent.Type.MouseButtonDblClick:
                    return True  # Double-click does not maximise the fixed window.
                if kind == QEvent.Type.MouseButtonPress:
                    if self.isMaximized():
                        fraction = max(
                            0.1,
                            min(
                                0.9, self.header.mapFromGlobal(global_pos).x() / self.header.width()
                            ),
                        )
                        self.showNormal()
                        self.move(
                            global_pos.x() - int(self.width() * fraction), global_pos.y() - 20
                        )
                    if not (self.windowHandle() and self.windowHandle().startSystemMove()):
                        self._manual_drag = global_pos - self.pos()
                    return True
        return super().eventFilter(obj, event)

    def update_visual(self):
        self.visual.set_values(self.interval.value(), self.pulse.value())
        self.dial.set_values(self.interval.value(), self.pulse.value())
        self.control_readout.setText(tr(self.control.currentText()))
        self.settings.setValue("timing/interval_ms", self.interval.value())
        self.settings.setValue("timing/pulse_ms", self.pulse.value())

    def show_error(self, title, details):
        QMessageBox.critical(self, tr(title), tr(details))

    def connect_pad(self):
        if self.pad is not None:
            return True
        try:
            with self.pad_lock:
                # Credit Target reads the HUD without needing a controller driver.
                import vgamepad as vg

                self.button_map = controller_buttons(vg)
                pad = vg.VX360Gamepad()
                pad.reset()
                pad.update()
                self.pad = pad
        except Exception as exc:
            self.status.setText(tr("Connection failed"))
            self.orb.set_mode("idle")
            self.badge.setText(tr("OFFLINE"))
            self.detail.setText(
                tr("Check that ViGEmBus is installed, then restart Windows if needed.")
            )
            self.show_error(
                "Controller connection failed",
                f"The virtual controller could not be created.\n\nInstall ViGEmBus 1.22.0 and retry.\n\nDetails: {exc}",
            )
            return False
        self.status.setText(tr("Controller connected"))
        self.orb.set_mode("ready")
        self.badge.setText(tr("CONNECTED"))
        self.detail.setText(tr("Virtual Xbox 360 device is ready to pulse."))
        self.connect_btn.setText(tr("CONNECTED"))
        self.connect_btn.setEnabled(False)
        # The connected halo remains visible without a separate FX mode.
        return True

    def get_timing(self):
        interval, pulse = self.interval.value(), self.pulse.value()
        if pulse >= interval:
            QMessageBox.warning(
                self, tr("Check pulse timing"), tr("The pulse must be shorter than the interval.")
            )
            return None
        return interval / 1000, pulse / 1000

    def press(self, control):
        if control == "Right Trigger":
            self.pad.right_trigger(value=255)
        elif control == "Left Trigger":
            self.pad.left_trigger(value=255)
        else:
            self.pad.press_button(button=self.button_map[control])
        self.pad.update()

    def release(self, control):
        if control == "Right Trigger":
            self.pad.right_trigger(value=0)
        elif control == "Left Trigger":
            self.pad.left_trigger(value=0)
        else:
            self.pad.release_button(button=self.button_map[control])
        self.pad.update()

    def move_stick(self, vertical):
        self.pad.left_joystick_float(x_value_float=0.0, y_value_float=vertical)
        self.pad.update()

    def nudge_cb23(self, return_hold):
        with self.pad_lock:
            if self.stop_event.is_set():
                return
            try:
                self.move_stick(NUDGE_STRENGTH)
                if not self.stop_event.wait(NUDGE_HOLD):
                    self.move_stick(-NUDGE_STRENGTH)
                    self.stop_event.wait(return_hold)
            finally:
                self.move_stick(0.0)

    def pulse_once(self, control, duration, *, nudge=False, pause=None):
        def blocked():
            return self.stop_event.is_set() or (pause is not None and pause.is_set())

        def wait_until(deadline):
            if pause is None:
                return self.stop_event.wait(max(0, deadline - time.perf_counter()))
            while not blocked():
                remaining = deadline - time.perf_counter()
                if remaining <= 0:
                    return False
                self.stop_event.wait(min(remaining, 0.02))
            return True

        with self.pad_lock:
            if blocked():
                return False

            pressed = control is not None
            moving = False
            try:
                changes = []
                if pressed:
                    self.press(control)
                    press_at = time.perf_counter()
                    changes.append((press_at + duration, None))
                    self.events.trace_edge.emit(True, press_at)
                if nudge and not blocked():
                    moving = True
                    self.move_stick(NUDGE_STRENGTH)
                    moved_at = time.perf_counter()
                    # Merge the stick and button deadlines so the hit keeps its own duration.
                    changes.extend(
                        [
                            (moved_at + NUDGE_HOLD, -NUDGE_STRENGTH),
                            (moved_at + 2 * NUDGE_HOLD, 0.0),
                        ]
                    )
                    changes.sort(key=lambda change: change[0])

                for deadline, vertical in changes:
                    if wait_until(deadline) or blocked():
                        break
                    if vertical is None:
                        self.release(control)
                        pressed = False
                        self.events.trace_edge.emit(False, time.perf_counter())
                    else:
                        self.move_stick(vertical)
                        moving = vertical != 0.0
            finally:
                try:
                    if moving:
                        self.move_stick(0.0)
                finally:
                    if pressed:
                        self.release(control)
                        self.events.trace_edge.emit(False, time.perf_counter())
            return not blocked()

    def test_pulse(self):
        if self.running or not self.connect_pad():
            return
        timing = self.get_timing()
        if timing is None:
            return
        control = self.control.currentData()
        duration = timing[1]
        self.input_test_btn.setEnabled(False)
        self.cb23_btn.setEnabled(False)
        self.stop_event.clear()

        def work():
            try:
                self.pulse_once(control, duration, nudge=True)
                self.events.tested.emit(control)
            except Exception as exc:
                self.events.error.emit(str(exc))

        threading.Thread(target=work, daemon=True).start()

    def on_tested(self, control):
        self.input_test_btn.setEnabled(True)
        self.cb23_btn.setEnabled(True)
        self.detail.setText(tr(f"One {control} pulse sent successfully."))

    def on_error(self, error):
        self.input_test_btn.setEnabled(not self.running)
        self.cb23_btn.setEnabled(not self.running)
        self.show_error("Controller input failed", error)

    def start(self):
        if self.running or not self.connect_pad():
            return
        timing = self.get_timing()
        if timing is None:
            return
        if not self.input_test_btn.isEnabled():
            return
        interval, duration = timing
        control = self.control.currentData()
        self.begin_session(
            "Auto Scrap active",
            f"Sending {control} every {self.interval.value()} ms.",
            "PULSES SENT",
        )
        self.visual.set_state(True)
        self.dial.set_state(True)
        self.mono.set_running(True)
        self.worker = threading.Thread(
            target=self.loop, args=(control, interval, duration), daemon=True
        )
        self.worker.start()

    def begin_session(self, status, detail, count_label):
        self.stop_event.clear()
        self.running = True
        self.count.setText(tr("0"))
        self.count_label.setText(tr(count_label))
        self.status.setText(tr(status))
        self.detail.setText(tr(detail))
        for control in (
            self.start_btn,
            self.input_test_btn,
            self.cb23_btn,
            self.control,
            self.interval,
            self.pulse,
        ):
            control.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self.orb.set_mode("active")
        self.badge.setText(tr("ACTIVE"))

    def configure_cb23(self, *, modeless=False, panel_parent=None):
        if self.running or not self.input_test_btn.isEnabled() or not self.connect_pad():
            return
        dialog = QDialog(panel_parent if panel_parent is not None else self)
        dialog.setWindowTitle(tr("CB-23 Mission Loop"))
        dialog.setObjectName("cb23Settings")
        dialog.setStyleSheet("QDialog#cb23Settings { background: #18151a; color: #f5f0f1; }")
        form = QFormLayout(dialog)
        instructions = QLabel(
            tr(
                "Stand facing the Astromech terminal with the claim point 90° to your left. "
                "Check the menu starts at the top, then use Test Left Turn to calibrate your camera. "
                "Right Stick uses Xbox inputs and can run in the background. Mouse needs Fortnite in focus. "
                "If buttons work but the camera does not, turn Fortnite's Lock Input Method as Mouse off. "
                "Press F9 to start with saved settings, or F10 from inside Fortnite "
                "to test your saved left turn while the game has focus. "
                "F8 stops the loop."
            )
        )
        instructions.setWordWrap(True)
        form.addRow(instructions)
        saved = self.saved_cb23_settings()
        fields = {}
        for key, title, minimum, maximum, suffix in (
            ("wait_seconds", "Mission wait", 5, 7200, " s"),
            ("turn_ms", "Right-stick turn duration", 50, 5000, " ms"),
            ("mouse_counts", "Mouse turn distance", 8, 12000, ""),
            ("down_steps", "D-Pad Down presses to CB-23", 0, 20, ""),
            ("hold_ms", "Interact / claim hold", 40, 2500, " ms"),
            ("nudge_return_ms", "Backward nudge duration", 20, 85, " ms"),
        ):
            spin = DepthSpinBox()
            spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
            spin.setKeyboardTracking(False)
            spin.setRange(minimum, maximum)
            spin.setSuffix(suffix)
            spin.setValue(getattr(saved, key))
            if key == "nudge_return_ms":
                spin.setSingleStep(5)
                spin.setToolTip(
                    tr("Increase slightly for forward drift, or decrease for backward drift.")
                )
            fields[key] = spin
            form.addRow(tr(title), spin)
        for key, title, buttons in (
            ("camera_input", "Camera input", ["Right Stick", "Mouse"]),
            ("interact", "Interact and claim button", CONTROLS),
            ("select", "Select CB-23 button", CONTROLS),
            ("confirm", "Extra launch / confirm button", ["None", *CONTROLS]),
        ):
            combo = QComboBox()
            for button in buttons:
                combo.addItem(tr(button), button)
            combo.setCurrentIndex(max(0, combo.findData(getattr(saved, key))))
            fields[key] = combo
            form.addRow(tr(title), combo)

        def save_settings():
            values = {
                key: widget.value() if isinstance(widget, QSpinBox) else widget.currentData()
                for key, widget in fields.items()
            }
            for key, value in values.items():
                self.settings.setValue(cb23_setting_key(key), value)
            dialog.accept()
            return CB23Settings(**values)

        def launch(test_turn):
            settings = save_settings()
            # Do not send the stick movement while the modal settings dialog is
            # still tearing down: launch after its event loop has unwound.
            QTimer.singleShot(180, lambda: self.launch_saved_cb23(settings, test_turn))

        actions = QHBoxLayout()
        for title, action in (
            ("F10  ·  Test Left Turn", lambda: launch(True)),
            ("Start Loop", lambda: launch(False)),
            ("Save Settings", save_settings),
            ("Cancel", dialog.reject),
        ):
            button = QPushButton(tr(title))
            button.clicked.connect(action)
            actions.addWidget(button)
        form.addRow(actions)
        dialog.setMinimumWidth(610)
        # At the chosen default width reserve the complete wrapped help text.
        text_width = 610 - form.contentsMargins().left() - form.contentsMargins().right()
        instructions.ensurePolished()
        instructions.setMinimumHeight(max(112, instructions.heightForWidth(text_width) + 8))
        dialog.adjustSize()
        if modeless:
            dialog.setWindowModality(Qt.WindowModality.NonModal)
            dialog.finished.connect(lambda *_: dialog.deleteLater())
            dialog.show()
            return dialog
        dialog.exec()

    def launch_saved_cb23(self, settings, test_turn):
        """Start a dialog-requested CB-23 run only after the dialog has closed."""
        if self.running or not self.input_test_btn.isEnabled():
            return
        self.start_cb23(settings, test_turn)

    def saved_cb23_settings(self):
        return CB23Settings(
            **{
                key: self.settings.value(cb23_setting_key(key), default, type=type(default))
                for key, default in vars(CB23Settings()).items()
            }
        )

    def start_cb23(self, settings, test_turn, game_window=None):
        status = "Turn test" if test_turn else "CB-23 loop active"
        detail = (
            "Switch to Fortnite to begin."
            if test_turn or (settings.camera_input == "Mouse" and not game_window)
            else "Starting…"
        )
        self.begin_session(status, detail, "CLAIM ATTEMPTS")
        self.worker = threading.Thread(
            target=self.cb23_loop,
            args=(settings, test_turn, game_window),
            daemon=True,
        )
        self.worker.start()

    def cb23_loop(self, settings, test_turn, game_window):
        reason = "Stopped"
        mouse_camera = settings.camera_input == "Mouse"
        turn_observation = None
        try:

            def can_send_input():
                return not mouse_camera or (
                    game_window is not None and user32.GetForegroundWindow() == game_window
                )

            def wait_for_fortnite():
                nonlocal game_window
                if can_send_input():
                    return not self.stop_event.is_set()
                deadline = time.monotonic() + CB23_FOCUS_TIMEOUT
                self.events.mission_status.emit(
                    "Waiting for Fortnite. Switch back to the game to continue."
                )
                while not self.stop_event.is_set():
                    game_window = foreground_fortnite()
                    if game_window:
                        return True
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise MissionFocusLost(
                            "Fortnite was not in focus for 30 seconds. Return to the terminal and press F9."
                        )
                    self.stop_event.wait(min(0.05, remaining))
                return False

            def check_focus():
                if not can_send_input():
                    raise MissionFocusLost(
                        "Fortnite lost focus during an input sequence. Face the terminal and press F9."
                    )

            def send(control, *, hold=0.08, settle=0.2):
                if self.stop_event.is_set():
                    return False
                check_focus()
                self.pulse_once(control, hold)
                return not self.stop_event.wait(settle)

            def turn(direction, settle):
                if self.stop_event.is_set():
                    return False
                check_focus()
                if mouse_camera:
                    # Mouse mode is intentionally foreground-only.
                    step, extra = divmod(settings.mouse_counts, 8)
                    for index in range(8):
                        check_focus()
                        distance = direction * (step + int(index < extra))
                        user32.mouse_event(
                            0x2001, distance, 0, 0, 0
                        )  # Relative move, no coalescing.
                        if self.stop_event.wait(0.02):
                            return False
                elif not run_right_stick_turn(
                    self.pad,
                    self.pad_lock,
                    self.stop_event,
                    direction,
                    settings.turn_ms,
                    observer=turn_observation.sample if turn_observation else None,
                ):
                    return False
                return not self.stop_event.wait(settle)

            interact_hold = settings.hold_ms / 1000
            return_hold = settings.nudge_return_ms / 1000
            if test_turn:
                units = (
                    f"{settings.turn_ms} ms on Xbox right stick"
                    if not mouse_camera
                    else f"{settings.mouse_counts} mouse counts"
                )
                self.events.mission_status.emit(
                    "Switch to Fortnite within 30 seconds to test the left turn. F8 cancels."
                )
                deadline = time.monotonic() + CB23_FOCUS_TIMEOUT
                ready_at = None
                while not self.stop_event.is_set():
                    active = foreground_fortnite()
                    now = time.monotonic()
                    if active:
                        game_window = active
                        if ready_at is None:
                            # Let Windows enumerate a newly connected pad and let
                            # the game switch away from the mouse used for the dialog.
                            ready_at = now + 1.0
                        if now >= ready_at:
                            if not mouse_camera:
                                turn_observation = TurnObservation(-1)
                            self.events.mission_status.emit(f"Testing left turn — {units}.")
                            if turn(-1, settle=0.2):
                                self.turn_test_report = (
                                    turn_observation.description()
                                    if turn_observation
                                    else "Mouse left-turn input sent. Check the camera in Fortnite."
                                )
                                reason = "Turn sent"
                            break
                    else:
                        ready_at = None
                    if now >= deadline:
                        raise MissionFocusLost(
                            "Turn test timed out. Open Fortnite, close its menus, then press F10."
                        )
                    self.stop_event.wait(0.05)
                return

            count = 0
            while not self.stop_event.is_set():
                if not wait_for_fortnite():
                    return
                self.events.mission_status.emit("Opening Astromech terminal and selecting CB-23…")
                if not send(settings.interact, hold=interact_hold, settle=0.9):
                    return
                for _ in range(settings.down_steps):
                    if not send("D-Pad Down"):
                        return
                if not send(settings.select, settle=0.9):
                    return
                if settings.confirm != "None" and not send(settings.confirm):
                    return

                minutes, seconds = divmod(settings.wait_seconds, 60)
                self.events.mission_status.emit(f"Waiting {minutes}:{seconds:02d} before claiming.")
                claim_at = time.monotonic() + settings.wait_seconds
                nudge_settled_at = 0.0
                while (remaining := claim_at - time.monotonic()) > 0:
                    if self.stop_event.wait(min(remaining, NUDGE_INTERVAL)):
                        return
                    time_needed = NUDGE_HOLD + return_hold + CB23_TURN_QUIET_TIME
                    if claim_at - time.monotonic() >= time_needed and can_send_input():
                        self.nudge_cb23(return_hold)
                        nudge_settled_at = time.monotonic() + CB23_TURN_QUIET_TIME
                settle_remaining = nudge_settled_at - time.monotonic()
                if settle_remaining > 0 and self.stop_event.wait(settle_remaining):
                    return
                if not wait_for_fortnite():
                    return
                self.events.mission_status.emit("Turning left to claim the reward…")
                if not turn(-1, settle=0.45):
                    return
                self.events.mission_status.emit(f"Pressing {settings.interact} to open the crate…")
                if not send(settings.interact, hold=interact_hold, settle=1.25):
                    return
                count += 1
                self.events.count.emit(count)
                self.events.mission_status.emit("Turning right to face the terminal…")
                if not turn(1, settle=0):
                    return
                self.events.mission_status.emit("Waiting 10 seconds before restarting the mission.")
                if self.stop_event.wait(CB23_RESTART_DELAY):
                    return
        except MissionFocusLost as exc:
            reason = "CB-23 loop stopped"
            self.events.mission_status.emit(str(exc))
        except Exception as exc:
            reason = "CB-23 loop failed"
            self.events.mission_status.emit(f"Controller input failed: {exc}")
        finally:
            try:
                with self.pad_lock:
                    self.pad.reset()
                    self.pad.update()
            except Exception as exc:
                reason = "Controller reset failed"
                self.events.mission_status.emit(f"Controller reset failed: {exc}")
            self.events.finished.emit(reason)

    def loop(self, control, interval, duration):
        count = 0
        next_tick = time.perf_counter()
        reason = "Stopped"
        reward = RewardNudge(is_fortnite_window)
        # The default harvesting input is Right Trigger. Do not modify other
        # user-selected input loops or CB-23/Test Input.
        guard = PickaxeGuard(is_fortnite_window) if control == "Right Trigger" else None
        pause = getattr(getattr(self, "credit_dialog", None), "lobby_input_pause", None)
        timer_pause = getattr(
            getattr(getattr(self, "timer_menu", None), "timed_shutdown", None),
            "lobby_input_pause",
            None,
        )

        def paused():
            return (pause is not None and pause.is_set()) or (
                timer_pause is not None and timer_pause.is_set()
            )

        combined_pause = (
            SimpleNamespace(is_set=paused) if pause is not None or timer_pause is not None else None
        )

        def wait_for_input(seconds):
            if combined_pause is None:
                return self.stop_event.wait(seconds)
            deadline = time.perf_counter() + seconds
            while not self.stop_event.is_set() and not paused():
                remaining = deadline - time.perf_counter()
                if remaining <= 0:
                    return False
                self.stop_event.wait(min(remaining, 0.02))
            return True

        def wait_for_gameplay():
            if not paused():
                return not self.stop_event.is_set()
            # No Y, trigger, or stick input while the credit guard is checking.
            while paused() and not self.stop_event.is_set():
                self.stop_event.wait(0.05)
            if guard is not None:
                guard.latch.reset()  # discard pre-lobby hotbar evidence
            return not self.stop_event.is_set()

        def tap_pickaxe():
            # Release Y even if F8 is pressed during the correction.
            with self.pad_lock:
                if self.stop_event.is_set():
                    return False
                if paused():
                    return True
                try:
                    self.press("Y")
                    wait_for_input(0.075)
                finally:
                    self.release("Y")
            wait_for_input(0.20)
            return not self.stop_event.is_set()

        try:
            reward.start()
            startup_pending = guard is not None
            if guard is not None:
                guard.start()
                deadline = time.monotonic() + PICKAXE_STARTUP_GRACE
                while not self.stop_event.is_set():
                    if not wait_for_gameplay():
                        return
                    action = guard.startup_action(time.monotonic())
                    if action == "ready":
                        startup_pending = False
                        break
                    if action == "recover":
                        startup_pending = False
                        if not tap_pickaxe():
                            return
                        # A positively observed wrong slot warrants at most one
                        # correction. Seek confirmation for the remaining short
                        # grace period, but an uncertain follow-up cannot block startup.
                    if time.monotonic() >= deadline:
                        self.events.mission_status.emit(
                            "Auto Scrap started — pickaxe not yet verified. "
                            "Select the pickaxe manually if needed."
                        )
                        break
                    if self.stop_event.wait(0.05):
                        return
                next_tick = time.perf_counter()
            while not self.stop_event.is_set():
                if not wait_for_gameplay():
                    break
                if guard is not None and startup_pending:
                    # The user requested that Auto Scrap start even if the HUD
                    # is uncertain. Keep the initial recognition opportunistic,
                    # but never toggle Y on unknown, stale or ambiguous frames.
                    action = guard.startup_action(time.monotonic())
                    if action == "ready":
                        startup_pending = False
                    elif action == "recover":
                        startup_pending = False
                        if not tap_pickaxe():
                            break
                        next_tick = time.perf_counter()
                if guard is not None and guard.consume(time.monotonic()):
                    # Keep the existing one-shot recovery for later slot changes.
                    if not tap_pickaxe():
                        break
                    next_tick = time.perf_counter()
                if paused():
                    next_tick = time.perf_counter()
                    continue
                nudge = reward.due(time.monotonic(), NUDGE_INTERVAL)
                options = {"nudge": nudge}
                if combined_pause is not None:
                    options["pause"] = combined_pause
                completed = self.pulse_once(control, duration, **options)
                if self.stop_event.is_set():
                    break
                if completed is False or paused():
                    next_tick = time.perf_counter()
                    continue
                count += 1
                if count == 1 or count % 5 == 0:
                    self.events.count.emit(count)
                next_tick += interval
                delay = next_tick - time.perf_counter()
                if delay > 0:
                    was_interrupted = wait_for_input(delay)
                    if was_interrupted:
                        next_tick = time.perf_counter()
                else:
                    next_tick = time.perf_counter()
        except Exception as exc:
            reason = "Pulse failed"
            self.events.error.emit(str(exc))
        finally:
            reward.close()
            if guard is not None:
                guard.close()
            try:
                with self.pad_lock:
                    self.pad.reset()
                    self.pad.update()
            except Exception:
                pass
            self.events.count.emit(count)
            self.events.finished.emit(reason)

    def update_alarm_button(self, status):
        # Do not conceal scanner failures or paused monitoring behind an
        # apparently healthy "ALARM ON" button.
        if status.startswith("ALARM ERROR") or status.startswith("Alarm could not play"):
            text = "DROID WATCH / ERROR"
            footer_state = "ERROR"
        elif self.droid_alert.active and self.droid_alert.state.startswith("WATCH ON / STALLED"):
            text = "DROID WATCH / ON (STALLED)"
            footer_state = "ON (STALLED)"
        elif self.droid_alert.active and self.droid_alert.health_degraded:
            # DELAYED means the scanner is still enabled, not switched off.
            # Keep this visible even if a rare-droid alert was just received.
            text = "DROID WATCH / ON (DELAYED)"
            footer_state = "ON (DELAYED)"
        elif self.droid_alert.active and not self.droid_alert.watch_visible:
            text = "DROID WATCH / ON (NOT VISIBLE)"
            footer_state = "ON (NOT VISIBLE)"
        elif (
            self.droid_alert.active
            and self.droid_alert.last_alert_pair
            and (time.monotonic() - self.droid_alert.last_alert_time < 8.0)
        ):
            text = f"DROID WATCH / {self.droid_alert.last_alert_pair.upper()}"
            footer_state = "ON"
            QTimer.singleShot(8100, self, lambda: self.update_alarm_button(self.droid_alert.state))
        elif self.droid_alert.active:
            text = "DROID WATCH / ON"
            footer_state = "ON"
        else:
            text = "DROID WATCH"
            footer_state = "OFF"
        current = text.removeprefix("DROID WATCH / ") if text != "DROID WATCH" else "OFF"
        self._watch_footer_state = footer_state
        button = self.watch_status_info_text_btn
        caption = tr(f"DROID WATCH INFO / {current}")
        button.setText(button.fontMetrics().elidedText(caption, Qt.TextElideMode.ElideRight, 340))
        button.setAccessibleName(tr(f"Droid Watch Info: {current}. Open settings"))
        button.setToolTip(tr(f"Open Droid Watch settings\n{current}\n{status}".rstrip()))
        self.watch_status_info_btn.setToolTip(
            tr(f"Open Droid Watch status guide (current: {footer_state})")
        )
        if hasattr(self, "timer_menu"):
            self.timer_menu.update_watch_status()

    def show_watch_status_info(self):
        """Display every scanner status without changing monitoring or focus."""
        guide = QDialog(self)
        guide.setObjectName("droidWatchStatusGuide")
        guide.setWindowTitle(tr("Droid Watch — Status Information"))
        guide.setModal(True)
        guide.setMinimumWidth(660)
        guide.setStyleSheet("""
            QDialog#droidWatchStatusGuide {
                background-color: #101218;
                border: 1px solid #90394d;
                color: #f5f0f1;
            }
            QLabel#watchGuideTitle {
                color: #ff7990; font-size: 19px; font-weight: 800;
                font-family: 'Bahnschrift', 'Segoe UI';
            }
            QLabel#watchGuideSubtitle, QLabel#watchGuideDetail {
                color: #bfb1bb; font-size: 11px;
            }
            QLabel#watchGuideCurrent {
                color: #f4dde3; font-size: 12px; font-weight: 700;
            }
            QLabel#watchGuideColumn {
                color: #e98da0; font-size: 10px; font-weight: 800;
            }
            QFrame#watchGuideRow {
                background-color: #1b1c25;
                border: 1px solid #44313b;
                border-left: 3px solid #ae4258;
                border-radius: 4px;
            }
            QLabel#watchGuideStatus {
                color: #f3a2b2; font: bold 11px 'Consolas';
            }
            QLabel#watchGuideMeaning {
                color: #f2e9ec; font-size: 12px;
            }
            QPushButton#watchGuideClose {
                color: #fff7f8; background-color: #74263c;
                border: 1px solid #dc4762; border-radius: 5px;
                padding: 8px 22px; font-weight: 700;
            }
            QPushButton#watchGuideClose:hover { background-color: #a53550; }
        """)
        root = QVBoxLayout(guide)
        root.setContentsMargins(22, 20, 22, 18)
        root.setSpacing(9)

        heading = QLabel(tr("DROID WATCH / STATUS GUIDE"), guide)
        heading.setObjectName("watchGuideTitle")
        root.addWidget(heading)
        subtitle = QLabel(tr("What the live scanner indicator means"), guide)
        subtitle.setObjectName("watchGuideSubtitle")
        root.addWidget(subtitle)

        current = QLabel(
            tr(f"CURRENT STATUS: DROID WATCH / {getattr(self, '_watch_footer_state', 'OFF')}"),
            guide,
        )
        current.setObjectName("watchGuideCurrent")
        root.addWidget(current)

        columns = QHBoxLayout()
        first = QLabel(tr("STATUS DISPLAYED"), guide)
        first.setObjectName("watchGuideColumn")
        first.setMinimumWidth(230)
        second = QLabel(tr("MEANING"), guide)
        second.setObjectName("watchGuideColumn")
        columns.addWidget(first)
        columns.addWidget(second, 1)
        root.addLayout(columns)

        statuses = (
            ("DROID WATCH / ON", "Monitoring normally"),
            ("DROID WATCH / ON (DELAYED)", "Still enabled, but recognition is running behind"),
            ("DROID WATCH / ON (STALLED)", "Enabled, but the scanner has stopped responding"),
            ("DROID WATCH / ON (NOT VISIBLE)", "Enabled, but the notification area is not visible"),
            ("DROID WATCH / ERROR", "Scanner or alarm failure"),
            ("DROID WATCH / OFF", "Monitoring is switched off"),
        )
        for status_name, meaning in statuses:
            item = QFrame(guide)
            item.setObjectName("watchGuideRow")
            content = QHBoxLayout(item)
            content.setContentsMargins(12, 9, 12, 9)
            content.setSpacing(10)
            name = QLabel(tr(status_name), item)
            name.setObjectName("watchGuideStatus")
            name.setMinimumWidth(230)
            explanation = QLabel(tr(meaning), item)
            explanation.setObjectName("watchGuideMeaning")
            explanation.setWordWrap(True)
            content.addWidget(name)
            content.addWidget(explanation, 1)
            root.addWidget(item)

        diagnostic = QLabel(
            tr(f"LATEST SCANNER MESSAGE: {self.droid_alert.state or 'No scanner message'}"), guide
        )
        diagnostic.setObjectName("watchGuideDetail")
        diagnostic.setWordWrap(True)
        root.addWidget(diagnostic)
        close_row = QHBoxLayout()
        close_row.addStretch()
        close = QPushButton(tr("CLOSE"), guide)
        close.setObjectName("watchGuideClose")
        close.clicked.connect(guide.accept)
        close_row.addWidget(close)
        root.addLayout(close_row)
        guide.exec()

    def credit_state(self, armed, caption):
        self.credit_btn.setText(tr("CREDIT TARGET"))
        self.credit_btn.setToolTip(
            tr(caption if armed else "Preview your balance or arm PC shutdown at a credit target")
        )
        self.credit_btn.role = "danger" if armed else "secondary"
        self.credit_btn.update()
        self.stop_btn.setEnabled(
            self.running
            or armed
            or bool(
                getattr(
                    getattr(getattr(self, "timer_menu", None), "timed_shutdown", None),
                    "active",
                    False,
                )
            )
        )

    def stop(self):
        if getattr(getattr(self, "timer_menu", None), "timed_shutdown", None) is not None:
            self.timer_menu.timed_shutdown.cancel()
        if self.credit_dialog.target:
            self.credit_dialog.cancel()
        self._stop_running_action()

    def stop_auto_scrap(self):
        # The Auto Scrap toggle only stops that session, never the separately
        # armed shutdown or another action. F8 retains its existing emergency stop.
        if self.running and self.count_label.text() == tr("PULSES SENT"):
            self._stop_running_action()

    def _stop_running_action(self):
        self.stop_event.set()
        self.mono.set_running(False)
        if self.running:
            self.status.setText(tr("Stopping…"))
            self.stop_btn.setEnabled(False)

    def on_count(self, number):
        self.count.setText(tr(f"{number:,}"))

    def on_mission_status(self, status):
        self.detail.setText(tr(status))

    def on_finished(self, reason):
        self.running = False
        self.visual.set_state(False)
        self.dial.set_state(False)
        self.mono.set_running(False)
        self.orb.set_mode("stopped")
        self.badge.setText(tr("READY"))
        self.status.setText(tr(reason))
        if reason == "Turn sent":
            report = getattr(
                self, "turn_test_report", "Left-turn input sent. Check the camera in Fortnite."
            )
            self.detail.setText(tr(report))
            self.detail.setToolTip(tr(report))
        elif reason not in ("CB-23 loop stopped", "CB-23 loop failed", "Controller reset failed"):
            self.detail.setText(tr("Controller connected and ready for another session."))
        self.start_btn.setEnabled(True)
        self.input_test_btn.setEnabled(True)
        self.stop_btn.setEnabled(
            self.credit_dialog.target is not None or self.timer_menu.timed_shutdown.active
        )
        self.cb23_btn.setEnabled(True)
        self.control.setEnabled(True)
        self.interval.setEnabled(True)
        self.pulse.setEnabled(True)

    def poll_hotkey(self):
        stop_pressed = bool(user32.GetAsyncKeyState(VK_F8) & 0x8000)
        start_pressed = bool(user32.GetAsyncKeyState(VK_F9) & 0x8000)
        test_pressed = bool(user32.GetAsyncKeyState(VK_F10) & 0x8000)
        start_requested = start_pressed and not self.f9_down
        test_requested = test_pressed and not self.f10_down
        if stop_pressed and not self.f8_down:
            self.stop()
        self.f8_down = stop_pressed
        self.f9_down = start_pressed
        self.f10_down = test_pressed
        if (
            not stop_pressed
            and not self.running
            and self.input_test_btn.isEnabled()
            and QApplication.activeModalWidget() is None
            and (start_requested or test_requested)
        ):
            if self.connect_pad():
                settings = self.saved_cb23_settings()
                game_window = foreground_fortnite() if settings.camera_input == "Mouse" else None
                self.start_cb23(settings, test_requested, game_window)

    def closeEvent(self, event):
        hwnd = getattr(self, "_taskbar_property_hwnd", None)
        if hwnd is not None:
            try:
                window_taskbar_properties(hwnd, [(5, None), (4, None), (3, None), (2, None)])
            except Exception as exc:
                self._gui_lag_log.warning("Taskbar identity cleanup failed: %s", exc)
        self.game_buttons.close()
        close_references(self)
        self.timer_menu.close()
        self.drop_timers.close()
        self.hotkey_timer.stop()
        self.credit_dialog.reject()
        self.stop_event.set()
        self.droid_alert.shutdown()
        self._gui_lag_timer.stop()
        QApplication.instance().removeEventFilter(self)
        # The in-app history is session-only; never write it to settings or disk.
        self.droid_alert.clear_history()
        if self.worker and self.worker.is_alive():
            self.worker.join(timeout=1.0)
        try:
            with self.pad_lock:
                if self.pad:
                    self.pad.reset()
                    self.pad.update()
        except Exception:
            pass
        event.accept()


def window_taskbar_properties(hwnd, values):
    """Associate the main HWND with the installed launcher, not runtime/pythonw."""
    from ctypes import wintypes
    from uuid import UUID

    class Guid(ctypes.Structure):
        _fields_ = [("raw", ctypes.c_ubyte * 16)]

    class PropertyKey(ctypes.Structure):
        _fields_ = [("fmtid", Guid), ("pid", wintypes.DWORD)]

    class Value(ctypes.Union):
        _fields_ = [
            ("pwszVal", ctypes.c_wchar_p),
            ("space", ctypes.c_ubyte * 16),
            ("align", ctypes.c_uint64),
        ]

    class PropVariant(ctypes.Structure):
        _fields_ = [
            ("vt", ctypes.c_ushort),
            ("reserved1", ctypes.c_ushort),
            ("reserved2", ctypes.c_ushort),
            ("reserved3", ctypes.c_ushort),
            ("value", Value),
        ]

    assert ctypes.sizeof(PropVariant) == 24 and PropVariant.value.offset == 8
    assert ctypes.sizeof(PropertyKey) == 20
    iid = Guid.from_buffer_copy(UUID("886d8eeb-8cf2-4446-8d02-cdba1dbdcf99").bytes_le)
    fmtid = Guid.from_buffer_copy(UUID("9f4c2855-9f79-4b39-a8d0-e1d42de1d5f3").bytes_le)
    get = ctypes.windll.shell32.SHGetPropertyStoreForWindow
    get.argtypes = (wintypes.HWND, ctypes.POINTER(Guid), ctypes.POINTER(ctypes.c_void_p))
    get.restype = ctypes.c_long
    ptr = ctypes.c_void_p()
    hr = get(hwnd, ctypes.byref(iid), ctypes.byref(ptr))
    if hr < 0 or not ptr:
        raise OSError(f"SHGetPropertyStoreForWindow: {hr:#x}")
    vtable = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    release = ctypes.WINFUNCTYPE(wintypes.ULONG, ctypes.c_void_p)(vtable[2])
    set_value = ctypes.WINFUNCTYPE(
        ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(PropertyKey), ctypes.POINTER(PropVariant)
    )(vtable[6])
    try:
        for pid, text in values:
            prop = PropVariant()
            if text is not None:
                prop.vt = 31  # VT_LPWSTR; the property store copies the value
                prop.value.pwszVal = text
            key = PropertyKey(fmtid, pid)
            hr = set_value(ptr, ctypes.byref(key), ctypes.byref(prop))
            if hr < 0:
                raise OSError(f"IPropertyStore.SetValue({pid}): {hr:#x}")
    finally:
        release(ptr)


def taskbar_window_style(style):
    # Main window must appear on the taskbar; the separate timer overlay stays a tool window.
    return (style | 0x40000) & ~0x80


def configure_main_taskbar(window):
    """Set native properties before showing the top-level main window."""
    from ctypes import wintypes

    hwnd = int(window.winId())
    get_style = user32.GetWindowLongPtrW
    get_style.argtypes = (wintypes.HWND, ctypes.c_int)
    get_style.restype = ctypes.c_ssize_t
    set_style = user32.SetWindowLongPtrW
    set_style.argtypes = (wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t)
    set_style.restype = ctypes.c_ssize_t
    old = get_style(hwnd, -20)
    new = taskbar_window_style(old)
    if old != new:
        set_style(hwnd, -20, new)
        if get_style(hwnd, -20) != new:
            raise OSError("Could not retain main taskbar window style")
    # Offline installer hosts the GUI in pythonw.exe; use the actual launcher
    # for name, icon, pinning and relaunch rather than Python's executable metadata.
    root = Path(__file__).resolve().parents[1]
    launcher = root / "DroidOps.exe"
    if not launcher.is_file():
        candidate = Path(sys.executable).resolve()
        if candidate.name.lower() == "droidops.exe":
            launcher = candidate
    icon = launcher.parent / "app.ico"
    if launcher.is_file() and icon.is_file():
        window_taskbar_properties(
            hwnd,
            [
                (2, f'"{launcher}"'),
                (3, f"{icon},0"),
                (4, "Danksy DroidOps"),
                (5, APP_USER_MODEL_ID),
            ],
        )
        window._taskbar_property_hwnd = hwnd


def main():
    load_installed_language()
    # Match the installer shortcuts so Windows associates the running window
    # with this app's icon instead of a previously pinned executable.
    shell32 = ctypes.windll.shell32
    shell32.SetCurrentProcessExplicitAppUserModelID.argtypes = [ctypes.c_wchar_p]
    shell32.SetCurrentProcessExplicitAppUserModelID.restype = ctypes.c_long
    shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
    app = QApplication(sys.argv)
    app.setApplicationName("Droid Tycoon DroidOps")
    app.setOrganizationName("Dane Vanzino")
    from .single_instance import acquire_gui_lock

    try:
        lock = acquire_gui_lock()
    except OSError as exc:
        QMessageBox.warning(
            None, tr("DroidOps"), tr(f"Cannot initialise the single-instance check: {exc}")
        )
        sys.exit(1)
    if lock is None:
        QMessageBox.information(
            None,
            tr("DroidOps"),
            tr("DroidOps is already running, or the instance lock is unavailable."),
        )
        sys.exit(0)
    app.setStyleSheet(STYLE)
    app.setWindowIcon(QIcon(str(resource("app.ico"))))
    try:
        window = Clicker()
        try:
            configure_main_taskbar(window)
        except Exception as exc:
            # Taskbar metadata must never stop the application starting.
            window._gui_lag_log.warning("Taskbar identity setup failed: %s", exc)
        window.show()
        result = app.exec()
    finally:
        lock.unlock()
    sys.exit(result)
