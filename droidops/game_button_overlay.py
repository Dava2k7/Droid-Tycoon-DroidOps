"""Small, interactive shortcuts over the visible Fortnite client.

The original dashboard owns every action; this is only an alternate user-click
surface. No game inputs, shortcuts or automation are initiated by visibility.
"""

from .ui_text import tr
from .locale import current_language

import ctypes
from ctypes import wintypes
import os
import math
import json
import time
import weakref

from PySide6.QtCore import (
    QObject,
    QEvent,
    QTimer,
    Qt,
    QSignalBlocker,
    Signal,
    QRectF,
    QPointF,
    QAbstractNativeEventFilter,
)
from .checkbox_style import alert_checkbox_style
from PySide6.QtGui import (
    QFont,
    QFontMetricsF,
    QPainter,
    QColor,
    QPixmap,
    QPainterPath,
    QPen,
    QLinearGradient,
)
from .resources import asset_path

from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QPushButton,
    QVBoxLayout,
    QWidget,
    QCheckBox,
    QLabel,
    QSlider,
    QHBoxLayout,
    QFormLayout,
    QFrame,
    QLayout,
    QSizePolicy,
)

BUTTONS = (
    ("srb_btn", "SRB PATH/FUSION"),
    ("start_btn", "AUTO SCRAP"),
    ("credit_btn", "CREDIT TARGET"),
    ("drop_btn", "TIMERS/ALERTS"),
    ("cb23_btn", "CB-23 LOOP"),
    ("watch_status_info_text_btn", "DROID WATCH"),
    ("alert_history_btn", "ALERT HISTORY"),
    ("stop_btn", "F8 · STOP"),
)

STYLE = """
QPushButton {
    background: rgba(24, 20, 29, 220);
    border: 1px solid rgba(193, 121, 151, 170);
    border-radius: 6px;
    font: bold 12px 'Segoe UI';
    min-width: 0px;
    min-height: 0px;
    color: #fff5f9;
    padding: 5px 9px;
}
QPushButton:hover {
    background: rgba(57, 30, 45, 242);
    border-color: #fa91b6;
}
QPushButton:pressed { background: rgba(100, 38, 62, 246); }
QPushButton:disabled {
    background: rgba(22, 20, 26, 175);
    color: #8e8991;
    border-color: rgba(115, 104, 119, 125);
}
QPushButton#overlayStop { background: rgba(112, 27, 48, 220); }
QPushButton#overlayStop:disabled { background: rgba(22, 20, 26, 175); }
QPushButton[overlayActive="true"], QPushButton[overlayActive="true"]:disabled {
    background: rgba(177, 24, 44, 235);
    color: #ffffff;
    border: 1px solid #ff6173;
}
QPushButton[overlayActive="true"]:hover { background: rgba(200, 28, 53, 244); }
QPushButton[overlayActive="true"]:pressed { background: rgba(139, 18, 34, 246); }
"""


def physical_size(widget):
    if os.name == "nt":
        user32 = ctypes.windll.user32
        user32.GetWindowRect.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.RECT))
        user32.GetWindowRect.restype = wintypes.BOOL
        rect = wintypes.RECT()
        if user32.GetWindowRect(int(widget.winId()), ctypes.byref(rect)):
            return rect.right - rect.left, rect.bottom - rect.top
    return widget.width(), widget.height()


def physical_position(widget):
    """Actual on-screen origin, not the last requested Qt position."""
    if os.name == "nt":
        user32 = ctypes.windll.user32
        user32.GetWindowRect.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.RECT))
        user32.GetWindowRect.restype = wintypes.BOOL
        rect = wintypes.RECT()
        if user32.GetWindowRect(int(widget.winId()), ctypes.byref(rect)):
            return rect.left, rect.top
        return None
    point = widget.pos()
    return point.x(), point.y()


def place_native(widget, position=None, topmost=True):
    if os.name == "nt":
        set_pos = ctypes.windll.user32.SetWindowPos
        set_pos.argtypes = (
            wintypes.HWND,
            wintypes.HWND,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            wintypes.UINT,
        )
        set_pos.restype = wintypes.BOOL
        # HWND_TOPMOST/NOTOPMOST; no size or activation changes.
        flags = 0x0001 | 0x0010 | 0x0200
        if position is None:
            flags |= 0x0002
        return bool(
            set_pos(int(widget.winId()), -1 if topmost else -2, *(position or (0, 0)), 0, 0, flags)
        )
    if position is not None:
        widget.move(*position)
    return True


def alt_tab_style(style):
    """An independent task-switch window, not a hidden tool or no-activate window."""
    return (style | 0x00040000) & ~(0x00000080 | 0x08000000)


def passthrough_style(style, enabled):
    """Layered HWND passes native pointer hit tests without leaving Alt-Tab."""
    return (style | 0x00000020) if enabled else (style & ~0x00000020)


def set_native_passthrough(widget, enabled):
    if os.name != "nt":
        return True
    try:
        user32 = ctypes.windll.user32
        hwnd = int(widget.winId())
        get_style = user32.GetWindowLongPtrW
        get_style.argtypes = (wintypes.HWND, ctypes.c_int)
        get_style.restype = ctypes.c_ssize_t
        set_style = user32.SetWindowLongPtrW
        set_style.argtypes = (wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t)
        set_style.restype = ctypes.c_ssize_t
        current = get_style(hwnd, -20)
        desired = passthrough_style(current, enabled)
        if current != desired:
            set_style(hwnd, -20, desired)
            set_pos = user32.SetWindowPos
            set_pos.argtypes = (
                wintypes.HWND,
                wintypes.HWND,
                ctypes.c_int,
                ctypes.c_int,
                ctypes.c_int,
                ctypes.c_int,
                wintypes.UINT,
            )
            set_pos.restype = wintypes.BOOL
            # No movement, sizing, activation or Z-order changes.
            set_pos(hwnd, 0, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0020)
        return bool(get_style(hwnd, -20) & 0x00000020) == bool(enabled)
    except (AttributeError, OSError):
        return False


FOCUS_HOTKEY_ID = 0x4707
VK_F7 = 0x76
WM_HOTKEY = 0x0312


def register_focus_hotkey():
    """Reserve F7 only while Fortnite or its overlay has focus."""
    if os.name != "nt":
        return False
    try:
        register = ctypes.windll.user32.RegisterHotKey
        register.argtypes = (wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT)
        register.restype = wintypes.BOOL
        # Thread message, no repeat while held.
        return bool(register(None, FOCUS_HOTKEY_ID, 0x4000, VK_F7))
    except (AttributeError, OSError):
        return False


def unregister_focus_hotkey():
    if os.name == "nt":
        try:
            unregister = ctypes.windll.user32.UnregisterHotKey
            unregister.argtypes = (wintypes.HWND, ctypes.c_int)
            unregister.restype = wintypes.BOOL
            unregister(None, FOCUS_HOTKEY_ID)
        except (AttributeError, OSError):
            pass


def request_window_focus(hwnd):
    """Request native focus only in response to the user's F7 hotkey."""
    if not hwnd or os.name != "nt":
        return False
    try:
        user32 = ctypes.windll.user32
        request = user32.SetForegroundWindow
        request.argtypes = (wintypes.HWND,)
        request.restype = wintypes.BOOL
        get = user32.GetForegroundWindow
        get.restype = wintypes.HWND
        request(int(hwnd))
        return get() == int(hwnd)
    except (AttributeError, OSError):
        return False


class OverlayHotkeyFilter(QAbstractNativeEventFilter):
    def __init__(self, controller):
        super().__init__()
        self.controller = weakref.ref(controller)

    def nativeEventFilter(self, event_type, message):
        if os.name != "nt" or bytes(event_type) not in (
            b"windows_generic_MSG",
            b"windows_dispatcher_MSG",
        ):
            return False, 0
        try:
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == WM_HOTKEY and msg.wParam == FOCUS_HOTKEY_ID:
                controller = self.controller()
                if controller is not None and controller.hotkey_registered:
                    controller.toggle_focus_shortcut()
                    return True, 0
        except (AttributeError, TypeError, ValueError, OSError):
            pass
        return False, 0


def ensure_alt_tab_window(widget):
    if os.name != "nt":
        return
    try:
        user32 = ctypes.windll.user32
        hwnd = int(widget.winId())
        get_style = user32.GetWindowLongPtrW
        get_style.argtypes = (wintypes.HWND, ctypes.c_int)
        get_style.restype = ctypes.c_ssize_t
        set_style = user32.SetWindowLongPtrW
        set_style.argtypes = (wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t)
        set_style.restype = ctypes.c_ssize_t
        current = get_style(hwnd, -20)
        desired = alt_tab_style(current)
        if current != desired:
            set_style(hwnd, -20, desired)
            set_pos = user32.SetWindowPos
            set_pos.argtypes = (
                wintypes.HWND,
                wintypes.HWND,
                ctypes.c_int,
                ctypes.c_int,
                ctypes.c_int,
                ctypes.c_int,
                wintypes.UINT,
            )
            set_pos.restype = wintypes.BOOL
            # Apply changed styles without activating or changing coordinates.
            set_pos(hwnd, -1, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010 | 0x0020 | 0x0200)
    except (AttributeError, OSError):
        pass


def screen_for_game(hwnd):
    """Match the actual native monitor to Qt's QScreen (mixed DPI safe)."""
    if not hwnd or os.name != "nt":
        return None
    try:

        class MonitorInfoEx(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.DWORD),
                ("rcMonitor", wintypes.RECT),
                ("rcWork", wintypes.RECT),
                ("dwFlags", wintypes.DWORD),
                ("szDevice", wintypes.WCHAR * 32),
            ]

        user32 = ctypes.windll.user32
        user32.MonitorFromWindow.argtypes = (wintypes.HWND, wintypes.DWORD)
        user32.MonitorFromWindow.restype = wintypes.HMONITOR
        user32.GetMonitorInfoW.argtypes = (wintypes.HMONITOR, ctypes.POINTER(MonitorInfoEx))
        user32.GetMonitorInfoW.restype = wintypes.BOOL
        info = MonitorInfoEx()
        info.cbSize = ctypes.sizeof(info)
        monitor = user32.MonitorFromWindow(hwnd, 2)
        if monitor and user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
            return next(
                (
                    screen
                    for screen in QApplication.screens()
                    if screen.name().casefold() == info.szDevice.casefold()
                ),
                None,
            )
    except (AttributeError, OSError):
        pass
    return None


def proportional_dock_scale(bounds, requested_scale, dpr, base_height):
    """Physical game viewport size, independent of Windows display scaling.

    100% reproduces the approved 3840x2160 / 150% DPI layout. The uniform
    reference is 2560x1440 logical pixels; fit both axes to preserve artwork
    aspect on 16:10, ultrawide, portrait and windowed displays.
    """
    width = max(1, bounds[2] - bounds[0])
    height = max(1, bounds[3] - bounds[1])
    dpr = max(1.0, float(dpr))
    factor = min(width / 2560.0, height / 1440.0)
    desired = requested_scale * factor / dpr
    # Keep extreme manual scales inside the actual viewport.
    fit = min(
        100 * max(1, width - 18) / (142 * dpr),
        100 * max(1, height - 18) / (max(1, base_height) * dpr),
    )
    return max(1.0, round(min(desired, fit), 3))


def _position_span(bounds, size):
    left, top, right, bottom = bounds
    width, height = size
    margin_x = min(9, max(0, (right - left - width) // 2))
    margin_y = min(9, max(0, (bottom - top - height) // 2))
    return (
        left + margin_x,
        top + margin_y,
        max(0, right - left - width - 2 * margin_x),
        max(0, bottom - top - height - 2 * margin_y),
    )


def dock_position(bounds, size, horizontal=1000, vertical=500):
    x, y, w, h = _position_span(bounds, size)
    return x + round(w * max(0, min(1000, horizontal)) / 1000), y + round(
        h * max(0, min(1000, vertical)) / 1000
    )


def dock_fraction(bounds, size, position):
    x, y, w, h = _position_span(bounds, size)
    return (
        max(0, min(1000, round(1000 * (position[0] - x) / w))) if w else 500,
        max(0, min(1000, round(1000 * (position[1] - y) / h))) if h else 500,
    )


def cursor_position(event):
    if os.name == "nt":
        point = wintypes.POINT()
        if ctypes.windll.user32.GetCursorPos(ctypes.byref(point)):
            return point.x, point.y
    p = event.globalPosition().toPoint()
    return p.x(), p.y()


def setting_int(settings, name, default, minimum, maximum):
    if settings is None:
        return default
    try:
        return max(minimum, min(maximum, int(settings.value("gameButtons/" + name, default))))
    except (TypeError, ValueError):
        return default


def setting_bool(settings, name, default):
    if settings is None:
        return default
    return settings.value("gameButtons/" + name, default, type=bool)


def panel_position(bounds, size, dock_origin, dock_size, gap=12):
    """Open alongside the dock, swapping sides to stay on the game display."""
    left, top, right, bottom = bounds
    width, height = size
    dx, dy = dock_origin
    dw, dh = dock_size
    left_room = dx - left - gap
    right_room = right - (dx + dw) - gap
    # Prefer the inward-facing side, falling back to the other when it fits.
    if left_room >= right_room:
        x = dx - gap - width
    else:
        x = dx + dw + gap
    # Oversized panels still stay inside the game as far as their size permits;
    # the dock is raised above them so its buttons remain accessible.
    x = max(left, min(x, right - width))
    y = max(top, min(dy + (dh - height) // 2, bottom - height))
    return x, y


STATUS_BOXES = (
    ("watch", "DROID WATCH"),
    ("mission", "WORLD MISSION TIMER"),
    ("drop", "DROID DROP TIMER"),
    ("rebirth", "REBIRTH ALERT"),
)


def credit_countdown_status(dialog, now=None):
    """Read-only status; never starts, stops or approves a target."""
    now = time.monotonic() if now is None else now
    target = getattr(dialog, "target", None) or getattr(dialog, "alert_goal", None)
    if target is None:
        return "OFF"
    forecast = getattr(dialog, "forecast", None)
    if forecast is None:
        return "ON"
    state, _, balance, rate = forecast.estimate(now)
    if balance is not None and balance >= target.goal:
        return "DONE"
    if state != "ready" or not rate or not forecast.samples:
        return "..."
    seconds = math.ceil((target.goal - balance) / rate - max(0, now - forecast.samples[-1][0]))
    if seconds <= 0:
        return "..."
    if seconds <= 60:
        return f"{seconds}s"
    minutes = math.ceil(seconds / 60)
    hours, mins = divmod(minutes, 60)
    if not hours:
        return f"{minutes}m"
    if hours >= 24:
        days, hours = divmod(hours, 24)
        return f"{days}d {hours}hr" if hours else f"{days}d"
    return f"{hours}hr {mins}m" if mins else f"{hours}hr"


class FittedStatusLabel(QLabel):
    """Draw the font at its requested visual size even on Windows font fallbacks.

    Qt on some Windows systems substitutes a larger minimum glyph size for tiny
    fonts. Measuring the actual render font on the widget and fitting it with
    the painter transform prevents clipping while preserving native antialiasing.
    The longest reference label keeps every timer title at the same size.
    """

    def __init__(self, text, reference=None):
        super().__init__(text)
        self.reference = reference
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)

    def _fitted_text(self):
        # Use a vector font large enough to avoid native small-size substitution.
        requested = max(1, self.font().pixelSize())
        font = QFont("Segoe UI")
        font.setBold(True)
        font.setPixelSize(max(18, requested * 3))
        metrics = QFontMetricsF(font, self)
        width = max(
            1.0,
            metrics.horizontalAdvance(self.text()),
            metrics.horizontalAdvance(self.reference or self.text()),
        )
        height = max(1.0, metrics.height())
        rect = QRectF(self.contentsRect())
        scale = min(
            requested / font.pixelSize(),
            max(0.0, rect.width() - 1) / width,
            max(0.0, rect.height() - 0.01) / height,
        )
        return font, metrics, rect, scale

    def rendered_text_size(self):
        _, metrics, _, scale = self._fitted_text()
        return metrics.horizontalAdvance(self.text()) * scale, metrics.height() * scale

    def paintEvent(self, event):
        font, metrics, rect, scale = self._fitted_text()
        if scale <= 0:
            return
        width = metrics.horizontalAdvance(self.text()) * scale
        height = metrics.height() * scale
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        painter.setPen(QColor("#fff3f5"))
        painter.setFont(font)
        x = rect.x()
        if self.alignment() & Qt.AlignmentFlag.AlignHCenter:
            x += (rect.width() - width) / 2
        y = rect.y() + (rect.height() - height) / 2
        painter.translate(x, y)
        painter.scale(scale, scale)
        painter.drawText(QPointF(0, metrics.ascent()), self.text())
        painter.end()


def load_overlay_brand():
    """Read vector glyph outlines so the exact Epic tag works on every Windows language."""
    raw = json.loads(asset_path("overlay_brand_paths.json").read_text(encoding="utf-8"))
    result = {}
    for name, entry in raw.items():
        path = QPainterPath()
        for command, *args in entry["commands"]:
            if command == "M":
                path.moveTo(*args)
            elif command == "L":
                path.lineTo(*args)
            elif command == "C":
                path.cubicTo(*args)
        path.setFillRule(Qt.FillRule(entry["fillRule"]))
        result[name] = (path, entry["baseline"], entry["size"])
    return result


def timed_shutdown_readout(controller, now=None):
    """Read-only presentation of the existing explicitly armed shutdown timer."""
    if controller is None or not getattr(controller, "active", False):
        return "", ""
    deadline = getattr(controller, "warning_end", None)
    if deadline is None:
        deadline = getattr(controller, "end", None)
    if deadline is None:
        return "", ""
    remaining = max(0, math.ceil(deadline - (time.monotonic() if now is None else now)))
    days, remaining = divmod(remaining, 86400)
    hours, remaining = divmod(remaining, 3600)
    minutes, seconds = divmod(remaining, 60)
    title = {
        "en": "SHUTDOWN IN",
        "es": "APAGADO EN",
        "fr": "ARRÊT DANS",
        "de": "HERUNTERFAHREN IN",
        "pt-BR": "DESLIGAR EM",
        "it": "SPEGNI TRA",
    }
    day = {"en": "d", "es": "d", "fr": "j", "de": "T", "pt-BR": "d", "it": "g"}
    lang = current_language()
    prefix = f"{days}{day.get(lang, 'd')} " if days else ""
    return title.get(lang, title["en"]), f"{prefix}{hours:02d}:{minutes:02d}:{seconds:02d}"


class OverlayMascot(QWidget):
    """Animated mascot; title only receives clicks when the overlay is interactive."""

    revealed = Signal()
    base_height = 134
    opacity = 0.88
    interval_ms = 67
    cycle_seconds = 6.0
    reveal_seconds = 4.6
    transition_seconds = 0.4

    def __init__(self):
        super().__init__()
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAccessibleName("DroidOps")
        self.artwork = QPixmap(str(asset_path("overlay_mascot.png")))
        try:
            self.brand = load_overlay_brand()
        except (OSError, ValueError, KeyError, TypeError):
            self.brand = {}
        self._scaled = QPixmap()
        self._cache_key = None
        self._start = time.monotonic()
        self._reveal_start = None
        self.shutdown_readout = ("", "")
        self._timer = QTimer(self)
        self._timer.setInterval(self.interval_ms)
        self._timer.timeout.connect(self.update)
        self.logo_button = QPushButton("", self)
        self.logo_button.setObjectName("creatorRevealButton")
        self.logo_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.logo_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.logo_button.setStyleSheet(
            "QPushButton {background:transparent;border:none;padding:0;min-width:0;min-height:0;} QPushButton:disabled {background:transparent;border:none;}"
        )
        self.logo_button.setAccessibleName(tr("Reveal creator gamer tag"))
        self.logo_button.setToolTip(tr("Reveal creator gamer tag"))
        self.logo_button.clicked.connect(self.revealed.emit)
        self.set_interactive(False)
        self.fit(100)

    def fit(self, scale):
        f = scale / 100
        self.setFixedSize(max(1, round(142 * f)), max(1, round(self.base_height * f)))
        # Only the title area is a click target, not the face or F7 reminder.
        self.logo_button.setFixedSize(
            round(self.width() * 0.88), max(9, round(self.height() * 0.17))
        )
        self.logo_button.move(
            (self.width() - self.logo_button.width()) // 2, round(self.height() * 0.80)
        )
        self._cache_key = None
        self.update()

    def set_shutdown_readout(self, readout):
        if readout != self.shutdown_readout:
            self.shutdown_readout = readout
            self.update()

    def _paint_shutdown_readout(self, painter):
        caption, value = self.shutdown_readout
        if not value:
            return
        for text, y, size, color in (
            (caption, 125.4, 11, "#fff4e9"),
            (value, 145.3, 18, "#ffcf87"),
        ):
            font = QFont("Bahnschrift")
            font.setBold(True)
            font.setPixelSize(size)
            path = QPainterPath()
            path.addText(0, 0, font, text)
            bounds = path.boundingRect()
            # Scale long translated labels and multi-day values without changing the centre.
            if bounds.width() > 113:
                from PySide6.QtGui import QTransform

                transform = QTransform()
                transform.scale(113 / bounds.width(), 113 / bounds.width())
                path = transform.map(path)
                bounds = path.boundingRect()
            path.translate(-bounds.center().x(), y - bounds.center().y())
            painter.setBrush(QColor(0, 0, 0, 220))
            painter.setPen(
                QPen(
                    QColor(9, 5, 8, 230),
                    4,
                    Qt.PenStyle.SolidLine,
                    Qt.PenCapStyle.RoundCap,
                    Qt.PenJoinStyle.RoundJoin,
                )
            )
            painter.drawPath(path)
            painter.setBrush(QColor(color))
            painter.setPen(QPen(QColor("#6f1824"), 0.6))
            painter.drawPath(path)

    def set_interactive(self, enabled):
        enabled = bool(enabled and self.brand)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, not enabled)
        self.logo_button.setEnabled(enabled)

    def reveal(self):
        if self.logo_button.isEnabled() and self.isVisible():
            self._reveal_start = time.monotonic()
            self.update()
            return True
        return False

    def reveal_fraction(self, now=None):
        if self._reveal_start is None:
            return 0.0
        elapsed = (time.monotonic() if now is None else now) - self._reveal_start
        if elapsed >= self.reveal_seconds:
            self._reveal_start = None
            return 0.0
        t = max(
            0.0,
            min(
                1.0,
                elapsed / self.transition_seconds,
                (self.reveal_seconds - elapsed) / self.transition_seconds,
            ),
        )
        return t * t * (3 - 2 * t)

    def showEvent(self, event):
        super().showEvent(event)
        self._start = time.monotonic()
        if not self.artwork.isNull():
            self._timer.start()

    def hideEvent(self, event):
        self._timer.stop()
        self._reveal_start = None
        super().hideEvent(event)

    def _prepare(self):
        dpr = max(1.0, self.devicePixelRatioF())
        key = (self.width(), self.height(), dpr)
        if key != self._cache_key:
            self._cache_key = key
            size = max(1, round(self.height() * dpr))
            self._scaled = self.artwork.scaled(
                size,
                size,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            self._scaled.setDevicePixelRatio(dpr)

    def _paint_brand(self, painter, name, t, opacity, *, gold=False, animated=True):
        if opacity <= 0 or name not in self.brand:
            return
        path, baseline, size = self.brand[name]
        rect = path.boundingRect()
        painter.save()
        painter.setOpacity(opacity)
        pulse = (1 + math.sin(2 * math.pi * t / 3)) / 2
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if animated:
            for stroke, alpha in (
                (18, 7),
                (15, 13),
                (12, 24),
                (10, 36),
                (8, 52),
                (6, 85),
                (4.8, 110),
            ):
                painter.setPen(
                    QPen(
                        QColor(
                            255,
                            180 if gold else 39,
                            45 if gold else 51,
                            int(alpha * (0.6 + 0.4 * pulse)),
                        ),
                        stroke,
                        Qt.PenStyle.SolidLine,
                        Qt.PenCapStyle.RoundCap,
                        Qt.PenJoinStyle.RoundJoin,
                    )
                )
                painter.drawPath(path)
        dark = QColor("#221004" if gold else "#470b17")
        painter.setPen(
            QPen(
                dark,
                2.6 if animated else 1.8,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
        )
        painter.setBrush(dark)
        painter.drawPath(path)
        gradient = QLinearGradient(0, baseline - size, 0, baseline + 1)
        colors = (
            ("#fffbe3", "#ffeebb", "#ffda6b", "#b97615", "#ffdc75", "#d59d32")
            if gold
            else ("#ffffff", "#d8dce2", "#f8f7fa", "#8b8b95", "#d4d6dd", "#fff0e9")
        )
        for stop, color in zip((0, 0.28, 0.48, 0.52, 0.82, 1), colors):
            gradient.setColorAt(stop, QColor(color))
        painter.setPen(QPen(QColor("#ffea95" if gold else "#ffb2a5"), 0.65))
        painter.setBrush(gradient)
        painter.drawPath(path)
        if animated and 1 <= t <= 3.3:
            center = rect.left() - 25 + (rect.width() + 50) * ((t - 1) / 2.3)
            shine = QLinearGradient(center - 15, baseline - size, center + 15, baseline + 3)
            for stop, color in (
                (0, QColor(255, 255, 255, 0)),
                (0.3, QColor(255, 245, 205, 0)),
                (0.5, QColor(255, 255, 255, 215)),
                (0.72, QColor(255, 245, 205, 50)),
                (1, QColor(255, 255, 255, 0)),
            ):
                shine.setColorAt(stop, color)
            painter.save()
            painter.setClipPath(path)
            painter.fillRect(rect.adjusted(-4, -4, 4, 4), shine)
            painter.restore()
        painter.restore()

    def paintEvent(self, event):
        if self.artwork.isNull():
            return
        self._prepare()
        painter = QPainter(self)
        painter.setRenderHints(
            QPainter.RenderHint.Antialiasing
            | QPainter.RenderHint.SmoothPixmapTransform
            | QPainter.RenderHint.TextAntialiasing
        )
        painter.save()
        painter.setOpacity(self.opacity)
        # Trim artwork below the symmetrical Companion App nameplate.
        painter.setClipRect(QRectF(0, 0, self.width(), self.height() * 183.5 / 200))
        painter.drawPixmap(QPointF((self.width() - self.height()) / 2, 0), self._scaled)
        painter.restore()
        # Fixed vector outlines maintain every gamer-tag glyph, even if the
        # player's Windows installation has no East Asian UI fonts.
        f = self.height() / 200.0
        painter.translate(self.width() / 2, 0)
        painter.scale(f, f)
        # Matching rounded, tapered ends; a flat bottom behind the gold subtitle.
        backing = QPainterPath()
        backing.moveTo(-55, 181)
        backing.lineTo(55, 181)
        backing.quadTo(58, 181, 58, 183)
        backing.lineTo(52, 192)
        backing.quadTo(51, 194, 48, 194)
        backing.lineTo(-48, 194)
        backing.quadTo(-51, 194, -52, 192)
        backing.lineTo(-58, 183)
        backing.quadTo(-58, 181, -55, 181)
        backing.closeSubpath()
        painter.save()
        painter.setOpacity(self.opacity)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#090909"))
        painter.drawPath(backing)
        painter.restore()
        t = (time.monotonic() - self._start) % self.cycle_seconds
        fraction = self.reveal_fraction()
        painter.save()
        painter.translate(0, -2)
        self._paint_brand(painter, "logo", t, 1 - fraction)
        self._paint_brand(painter, "creator", t, fraction, gold=True)
        painter.restore()
        painter.save()
        painter.translate(1.5, -4)
        painter.scale(0.95, 1)
        self._paint_brand(painter, "subtitle", t, 1, gold=True, animated=False)
        painter.restore()
        self._paint_shutdown_readout(painter)
        painter.end()


class OverlayFocusHint(QWidget):
    """Two-line, noninteractive reminder above the first overlay control."""

    base_height = 27

    def __init__(self):
        super().__init__()
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.press = FittedStatusLabel(tr("Press"))
        self.keys = FittedStatusLabel(tr("F7 or Alt-Tab in/out"))
        for label in (self.press, self.keys):
            label.setParent(self)
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setAccessibleName(tr("Press F7 or Alt-Tab to use DroidOps Overlays"))
        self.fit(100)

    def fit(self, scale):
        f = scale / 100
        width = max(1, round(142 * f))
        height = max(2, round(self.base_height * f))
        self.setFixedSize(width, height)
        split = max(1, round(height * 0.48))
        self.press.setGeometry(0, 0, width, split)
        self.keys.setGeometry(0, split, width, height - split)
        for label, size in ((self.press, 10), (self.keys, 10)):
            font = QFont("Segoe UI")
            font.setBold(True)
            font.setPixelSize(max(2, round(size * f)))
            label.setFont(font)
            label.setStyleSheet(
                f"font-family:'Segoe UI';font-size:{font.pixelSize()}px;font-weight:700;"
                "background:transparent;border:none;color:#fff3f5;"
            )
            label.ensurePolished()
            label.update()

    def set_shortcut_available(self, available):
        # The normal reminder stays exactly as requested. If F7 is reserved
        # by something else, show the working fallback instead of lying.
        text = tr("F7 or Alt-Tab in/out" if available else "Alt-Tab in/out")
        if self.keys.text() != text:
            self.keys.setText(tr(text))


class OverlayStatusBox(QFrame):
    """Read-only compact badge, matching the dashboard footer styling."""

    def __init__(self, title, stacked=False):
        super().__init__()
        self.setObjectName("overlayStatusBox")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.stacked = stacked
        self.base_height = 24 if stacked else 19
        self.state = None
        self.name = title
        self.title = FittedStatusLabel(tr(title), None if stacked else tr("WORLD MISSION TIMER"))
        self.value = FittedStatusLabel(tr("OFF"), tr("DELAYED" if stacked else "OFF"))
        self.title.setAlignment(
            Qt.AlignmentFlag.AlignCenter
            if stacked
            else Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
        self.value.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title.setParent(self)
        self.value.setParent(self)
        self.setStyleSheet(
            "QFrame#overlayStatusBox {background:rgba(80,35,49,190); border:1px solid rgba(239,97,123,205); border-radius:5px;}"
            "QLabel {background:transparent; border:none; color:#fff3f5;}"
        )
        self.fit(100)
        self.set_state("OFF")

    def fit(self, scale):
        f = scale / 100
        base_width = 110 if self.stacked else 124
        width = max(1, min(round(142 * f) - max(1, round(4 * f)), round(base_width * f)))
        height = max(5 if self.stacked else 3, round(self.base_height * f))
        self.setFixedSize(width, height)
        margin = max(1, round(4 * f))
        spacing = max(1, round(f))
        # Fixed child geometry prevents the global stylesheet and native font
        # size hints from pushing the status column outside its compact badge.
        inset = margin + max(1, round(f))
        inner_width = max(1, width - 2 * inset)
        vertical_inset = min(
            max(1, round(2 * f)), max(1, (height - (3 if self.stacked else 1)) // 2)
        )
        inner_height = max(1, height - 2 * vertical_inset)
        title_font = QFont("Segoe UI")
        title_font.setBold(True)
        title_font.setPixelSize(max(2, round((9 if self.stacked else 8.5) * f)))
        value_font = QFont("Segoe UI")
        value_font.setBold(True)
        value_font.setPixelSize(max(2, round((7 if self.stacked else 8.5) * f)))
        if not self.stacked:
            # Reserve an identical, centred ON/OFF column for every timer.
            status_width = max(2, round(22 * f))
            title_width = max(1, inner_width - status_width - spacing)
            value_x = inset + title_width + spacing
            if self.name == "CREDIT TARGET":
                extra = max(0, min(inset - 1, title_width - 1, round(8 * f)))
                self.title.setGeometry(inset, vertical_inset, title_width - extra, inner_height)
                self.value.setGeometry(
                    value_x - extra, vertical_inset, status_width + 2 * extra, inner_height
                )
            else:
                self.title.setGeometry(inset, vertical_inset, title_width, inner_height)
                self.value.setGeometry(value_x, vertical_inset, status_width, inner_height)
        else:
            spacing = min(spacing, max(1, inner_height - 2))
            status_height = min(max(1, round(9 * f)), max(1, inner_height - spacing - 1))
            title_height = max(1, inner_height - status_height - spacing)
            self.title.setGeometry(inset, vertical_inset, inner_width, title_height)
            self.value.setGeometry(
                inset, vertical_inset + title_height + spacing, inner_width, status_height
            )
        # Explicit local stylesheet sizes are needed because the full DroidOps
        # stylesheet globally sets QWidget fonts to 14px. setFont alone loses
        # to that stylesheet, so the status labels would be cut off in the app.
        for label, font in ((self.title, title_font), (self.value, value_font)):
            label.setFont(font)
            label.setStyleSheet(
                f"font-family:'Segoe UI'; font-size:{font.pixelSize()}px; font-weight:700;"
                "background:transparent; border:none; color:#fff3f5;"
            )
            label.ensurePolished()
        self.title.update()
        self.value.update()

    def set_state(self, state):
        if state == self.state:
            return
        self.state = state
        self.value.setText(tr(state))
        self.setAccessibleName(tr(f"{self.name}: {state}"))


class GameButtonDock(QWidget):
    moved = Signal(int, int)

    def __init__(self, sources, invoke):
        super().__init__(
            None,
            Qt.WindowType.Window
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint,
        )
        self.setWindowTitle(tr("DroidOps Overlays"))
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        # Alpha-zero gaps: no surrounding panel, only the individual buttons.
        layout = QVBoxLayout(self)
        # Prevent QWidget.adjustSize's minimum expanding-window width (200px)
        # from leaving a transparent gutter between the buttons and game edge.
        layout.setSizeConstraint(QLayout.SizeConstraint.SetFixedSize)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        self.buttons = {}
        self.active_buttons = set()
        self.auto_scrap_running = False
        self.auto_scrap_stopping = False
        self.mouse_passthrough = False
        self.sources = sources
        self.locked = True
        self.horizontal = 1000
        self.vertical = 500
        self.scale = 100
        self.effective_scale = None
        self.drag = None
        self.drag_button = None
        self.last_bounds = None
        self.mascot = OverlayMascot()
        layout.addWidget(self.mascot, 0, Qt.AlignmentFlag.AlignHCenter)
        self.focus_hint = OverlayFocusHint()
        layout.addWidget(self.focus_hint, 0, Qt.AlignmentFlag.AlignHCenter)
        for name, title in BUTTONS:
            if name not in sources:
                continue
            button = QPushButton(tr(title))
            button.setFixedSize(142, 35)
            button.setStyleSheet(STYLE)
            button.setProperty("overlayActive", False)
            button.setAccessibleName(tr(title))
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            if name == "stop_btn":
                button.setObjectName("overlayStop")
            button.clicked.connect(lambda checked=False, n=name: invoke(n) if self.locked else None)
            button.installEventFilter(self)
            self.buttons[name] = button
            layout.addWidget(button)
        # Separate controls from the read-only section without a background panel.
        layout.addSpacing(6)
        self.status_gap = layout.itemAt(layout.count() - 1).spacerItem()
        self.status_boxes = {}
        for key, title in STATUS_BOXES:
            status = OverlayStatusBox(title, stacked=key == "watch")
            self.status_boxes[key] = status
            layout.addWidget(status, 0, Qt.AlignmentFlag.AlignHCenter)
        self.adjustSize()

    def set_layout(self, scale, horizontal, vertical, locked):
        values = (scale, horizontal, vertical, locked)
        if values != (self.scale, self.horizontal, self.vertical, self.locked):
            self.scale, self.horizontal, self.vertical, self.locked = values
            self.mascot.set_interactive(not self.mouse_passthrough and self.locked)
            self.last_bounds = None
            if locked:
                self._end_drag()
            self.sync()

    def _fit(self, bounds):
        count = len(self.buttons) + len(self.status_boxes) + 2
        base_h = (
            self.mascot.base_height
            + self.focus_hint.base_height
            + len(self.buttons) * 35
            + sum(box.base_height for box in self.status_boxes.values())
            + max(0, count - 1) * 6
            + 6
        )
        dpr = max(1.0, self.devicePixelRatioF())
        scale = proportional_dock_scale(bounds, self.scale, dpr, base_h)
        if scale == self.effective_scale:
            return
        self.effective_scale = scale
        f = scale / 100
        style = STYLE.replace("12px 'Segoe UI'", f"{max(2, round(12 * f))}px 'Segoe UI'")
        style = style.replace("5px 9px", f"{round(5 * f)}px {round(9 * f)}px")
        style = style.replace("6px", f"{max(1, round(6 * f))}px")
        self.layout().setSpacing(max(1, round(6 * f)))
        self.status_gap.changeSize(
            0, max(1, round(6 * f)), QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed
        )
        self.layout().invalidate()
        for button in self.buttons.values():
            selected_style = style
            font = QFont("Segoe UI")
            font.setBold(True)
            initial_size = max(2, round(12 * f))
            size = initial_size
            max_width = max(1, round(142 * f) - 2 * round(9 * f) - max(2, round(6 * f)))
            font.setPixelSize(size)
            while QFontMetricsF(font, button).horizontalAdvance(
                button.text()
            ) > max_width and size > max(2, round(5 * f)):
                size -= 1
                font.setPixelSize(size)
            selected_style = style.replace(f"{initial_size}px 'Segoe UI'", f"{size}px 'Segoe UI'")
            button.setStyleSheet(selected_style)
            # Apply the local CSS before fixing dimensions; the main dashboard
            # has a global minimum height which otherwise wins at small scales.
            button.ensurePolished()
            button.setFixedSize(max(1, round(142 * f)), max(2, round(35 * f)))
        self.mascot.fit(scale)
        self.focus_hint.fit(scale)
        for box in self.status_boxes.values():
            box.fit(scale)
        self.layout().activate()
        self.adjustSize()
        self.last_bounds = None

    def _end_drag(self):
        if self.drag_button is not None and QWidget.mouseGrabber() is self.drag_button:
            self.drag_button.releaseMouse()
        self.drag_button = None
        self.drag = None

    def set_mouse_passthrough(self, enabled):
        enabled = bool(enabled)
        self.mascot.set_interactive(not enabled and self.locked)
        if enabled != self.mouse_passthrough:
            self.mouse_passthrough = enabled
            if enabled:
                self._end_drag()
            self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, enabled)
            if self.isVisible():
                set_native_passthrough(self, enabled)

    def showEvent(self, event):
        super().showEvent(event)
        ensure_alt_tab_window(self)
        set_native_passthrough(self, self.mouse_passthrough)

    def hideEvent(self, event):
        self._end_drag()
        super().hideEvent(event)

    def eventFilter(self, widget, event):
        if self.locked or widget not in self.buttons.values():
            return False
        kind = event.type()
        if kind == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            if self.last_bounds:
                self.drag = (
                    cursor_position(event),
                    dock_position(
                        self.last_bounds, physical_size(self), self.horizontal, self.vertical
                    ),
                )
                self.drag_button = widget
                if os.name == "nt":
                    widget.grabMouse()
            return True
        if kind == QEvent.Type.MouseMove and self.drag and self.last_bounds:
            start, origin = self.drag
            now = cursor_position(event)
            x, y = dock_fraction(
                self.last_bounds,
                physical_size(self),
                (origin[0] + now[0] - start[0], origin[1] + now[1] - start[1]),
            )
            self.horizontal, self.vertical = x, y
            place_native(self, dock_position(self.last_bounds, physical_size(self), x, y))
            self.moved.emit(x, y)
            return True
        if kind == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton:
            self._end_drag()
            return True
        return kind in (QEvent.Type.MouseButtonDblClick,)

    def set_active(self, names):
        names = set(names) & set(self.buttons)
        if names == self.active_buttons:
            return
        changed = names ^ self.active_buttons
        self.active_buttons = names
        for name in changed:
            button = self.buttons[name]
            button.setProperty("overlayActive", name in names)
            button.style().unpolish(button)
            button.style().polish(button)
            button.update()

    def set_statuses(self, statuses):
        for key, state in statuses.items():
            if key in self.status_boxes:
                self.status_boxes[key].set_state(state)

    def sync(self):
        for name, button in self.buttons.items():
            source = self.sources[name]
            enabled = source.isEnabled()
            tooltip = source.toolTip() or source.text()
            if name == "start_btn" and self.auto_scrap_running:
                enabled = not self.auto_scrap_stopping
                tooltip = (
                    "Stopping Auto Scrap…"
                    if self.auto_scrap_stopping
                    else "Click to stop Auto Scrap"
                )
            button.setEnabled(enabled if self.locked else True)
            button.setCursor(
                Qt.CursorShape.PointingHandCursor if self.locked else Qt.CursorShape.SizeAllCursor
            )
            button.setToolTip(
                tr(
                    tooltip
                    if self.locked
                    else "Drag to reposition. Lock in Overlays to use buttons."
                )
            )
            if name == "credit_btn":
                button.setText(tr("CREDIT TARGET"))

    def _restore_position(self, bounds):
        # Do not fight the user's drag. Once released, their saved fractions
        # become the new desired position.
        if self.drag is not None or not self.isVisible() or self.last_bounds != bounds:
            return
        self._fit(bounds)
        # _fit invalidates last_bounds when DPI changes; keep the current anchor.
        self.last_bounds = bounds
        expected = dock_position(bounds, physical_size(self), self.horizontal, self.vertical)
        actual = physical_position(self)
        if actual is None or abs(actual[0] - expected[0]) > 1 or abs(actual[1] - expected[1]) > 1:
            if not place_native(self, expected):
                self.hide()

    def present(self, bounds, game=None):
        if self.drag is not None and self.last_bounds == bounds:
            self.sync()
            return
        if self.drag is not None:
            self._end_drag()
        if not self.isVisible() or self.last_bounds != bounds:
            # A parentless Qt window can initially be created on the dashboard
            # monitor and then be repositioned by Windows when shown. Select the
            # Fortnite monitor before sizing, and verify its real position after.
            screen = screen_for_game(game)
            if screen is not None and self.screen() != screen:
                try:
                    self.setScreen(screen)
                except AttributeError:
                    self.winId()
                    self.windowHandle().setScreen(screen)
            self._fit(bounds)
            if not place_native(
                self, dock_position(bounds, physical_size(self), self.horizontal, self.vertical)
            ):
                self.hide()
                return
            self.last_bounds = bounds
            ensure_alt_tab_window(self)
            if not self.isVisible():
                self.show()
            # First frame sizing and DPI adjustment can occur during Show; apply
            # immediately and once after the window manager finishes positioning.
            self._restore_position(bounds)
            QTimer.singleShot(0, lambda: self._restore_position(bounds))
            QTimer.singleShot(120, lambda: self._restore_position(bounds))
        else:
            # Verify actual geometry every refresh even when the saved layout
            # is unchanged. No unlock/lock or resize is required to correct it.
            self._restore_position(bounds)
        self.sync()


class GameButtonOverlay(QObject):
    """Route dialog placement only for panels explicitly opened from the dock."""

    def __init__(
        self,
        main,
        foreground_game,
        client_area,
        foreground_handle,
        window_drawn,
        *,
        visible_probe=None,
        locate_game=None,
        panel_openers=None,
        start=True,
    ):
        super().__init__(main)
        self.main = main
        self.foreground_game = foreground_game
        self.client_area = client_area
        self.foreground_handle = foreground_handle
        self.window_drawn = window_drawn
        self.visible_probe = visible_probe
        self.locate_game = locate_game
        self.panel_openers = panel_openers or {}
        self.active_name = None
        self.game = None
        self.bounds = None
        self.settings = getattr(main, "settings", None)
        self.enabled = setting_bool(self.settings, "enabled", True)
        self.locked = setting_bool(self.settings, "locked", True)
        self.scale = setting_int(self.settings, "scale", 100, 70, 160)
        self.horizontal = setting_int(self.settings, "horizontal", 1000, 0, 1000)
        self.vertical = setting_int(self.settings, "vertical", 500, 0, 1000)
        self.settings_dialog = None
        self.opening = 0
        self.windows = weakref.WeakSet()
        self.on_top = weakref.WeakSet()
        self._placing = set()
        self.dock = GameButtonDock(
            {n: getattr(main, n) for n, _ in BUTTONS if hasattr(main, n)}, self.invoke
        )
        self.dock.mascot.revealed.connect(self.reveal_creator)
        self.dock.setWindowIcon(main.windowIcon())
        self.dock.set_layout(self.scale, self.horizontal, self.vertical, self.locked)
        self.dock.moved.connect(self._moved)
        # Dashboard clicks must never inherit a previously opened overlay route.
        # Overlay panel openers call the actual action directly, not these buttons.
        for name, source in self.dock.sources.items():
            if name not in ("start_btn", "stop_btn"):
                source.pressed.connect(self._dashboard_pressed)
        self.timer = QTimer(self)
        self.timer.setInterval(250)
        self.timer.timeout.connect(self.update)
        # Fast foreground-only check, separate from the slower capture and
        # geometry polling. Does not inject input or activate a window.
        self.focus_timer = QTimer(self)
        self.focus_timer.setInterval(40)
        self.focus_timer.timeout.connect(self._update_pointer_access)
        self.hotkey_registered = False
        self._hotkey_attempted = False
        self.hotkey_filter = OverlayHotkeyFilter(self) if start else None
        QApplication.instance().installEventFilter(self)
        if start:
            QApplication.instance().installNativeEventFilter(self.hotkey_filter)
            self.timer.start()
            self.focus_timer.start()

    def _save(self):
        if self.settings is not None:
            for name in ("enabled", "locked", "scale", "horizontal", "vertical"):
                self.settings.setValue("gameButtons/" + name, getattr(self, name))
            self.settings.sync()

    def _moved(self, x, y):
        if self.locked:
            return
        self.horizontal, self.vertical = x, y
        self._save()
        if self.settings_dialog:
            self.settings_dialog.refresh()

    def set_settings(self, **values):
        for name in ("enabled", "locked", "scale", "horizontal", "vertical"):
            if name in values:
                setattr(self, name, values[name])
        self.dock.set_layout(self.scale, self.horizontal, self.vertical, self.locked)
        self._save()
        self.update()
        if self.settings_dialog:
            self.settings_dialog.refresh()

    def open_settings(self):
        if self.settings_dialog is None:
            self.settings_dialog = OverlaySettings(self.main, self)
        self.settings_dialog.refresh()
        self.settings_dialog.show()
        self.settings_dialog.raise_()
        self.settings_dialog.activateWindow()
        self.update()

    def _valid_bounds(self, hwnd):
        if hwnd and self.window_drawn(hwnd):
            b = self.client_area(hwnd)
            if b and b[2] - b[0] >= 640 and b[3] - b[1] >= 360:
                return b
        return None

    def _visible_dock_area(self, bounds):
        """Probe the exposed game beside the dock; focus is not required."""
        if not bounds or self.visible_probe is None:
            return False
        left, top, right, bottom = bounds
        width, height = physical_size(self.dock)
        x, y = dock_position(bounds, (width, height), self.horizontal, self.vertical)
        # Points just outside the overlay cannot hit-test the overlay itself.
        # Require repeated agreement on at least one side; another app covering
        # the entire game must not inherit the game shortcuts.
        ys = [max(top, min(bottom - 1, round(y + height * f))) for f in (0.15, 0.5, 0.85)]
        for px in (x - 4, x + width + 4):
            if left <= px < right:
                hits = 0
                for py in ys:
                    try:
                        hits += bool(self.visible_probe(self.game, px, py))
                    except (AttributeError, OSError, RuntimeError):
                        return False
                if hits >= 2:
                    return True
        return False

    def _panel_foreground(self):
        hwnd = self.foreground_handle()
        for window in tuple(self.windows):
            try:
                if window.isVisible() and int(window.winId()) == hwnd:
                    return True
            except RuntimeError:
                pass
        return False

    def _main_dialog(self, widget):
        if not isinstance(widget, QDialog):
            return False
        return (
            self.main.isAncestorOf(widget)
            or self.dock.isAncestorOf(widget)
            or widget.objectName() == "srbReference"
        )

    def _dashboard_pressed(self):
        if not self.opening:
            self._close_panels()

    def _belongs_to_overlay(self, widget):
        parent = widget.parentWidget()
        while parent is not None:
            if parent is self.dock or parent in self.windows:
                return True
            parent = parent.parentWidget()
        # The SRB image viewers are independent windows. Only follow the
        # overlay when explicitly opened from its active reference menu.
        return (
            widget.parentWidget() is None
            and widget.objectName() == "srbReference"
            and self.active_name == "srb_btn"
            and self._panel_foreground()
        )

    def _place_panel(self, widget):
        marker = id(widget)
        if marker in self._placing:
            return
        self._placing.add(marker)
        try:
            if widget not in self.windows or not self.bounds or not widget.isVisible():
                return
            screen = screen_for_game(self.game)
            if screen is not None and widget.screen() != screen:
                try:
                    widget.setScreen(screen)
                except AttributeError:
                    widget.winId()
                    widget.windowHandle().setScreen(screen)
            dock_size = physical_size(self.dock)
            origin = dock_position(self.bounds, dock_size, self.horizontal, self.vertical)
            gap = max(12, round(12 * self.dock.devicePixelRatioF()))
            position = panel_position(self.bounds, physical_size(widget), origin, dock_size, gap)
            if place_native(widget, position):
                self.on_top.add(widget)
                if self.dock.isVisible():
                    place_native(self.dock, topmost=True)
        except RuntimeError:
            pass
        finally:
            self._placing.discard(marker)

    def _track(self, widget):
        self.windows.add(widget)
        # Explicit placement after Show and again once Qt completes its layout.
        # The membership check invalidates delayed callbacks after panel switches.
        self._place_panel(widget)
        QTimer.singleShot(0, lambda: self._place_panel(widget))
        QTimer.singleShot(80, lambda: self._place_panel(widget))

    def _close_panels(self):
        # Children first; the armed Credit Target must keep monitoring while hidden.
        def depth(widget):
            try:
                n = 0
                parent = widget.parentWidget()
                while parent is not None:
                    n += 1
                    parent = parent.parentWidget()
                return n
            except RuntimeError:
                return 0

        for widget in sorted(tuple(self.windows), key=depth, reverse=True):
            try:
                if widget in self.on_top:
                    place_native(widget, topmost=False)
                if widget.isVisible():
                    if widget is getattr(self.main, "credit_dialog", None):
                        getattr(widget, "_dismiss", widget.reject)()
                    else:
                        widget.reject()
            except RuntimeError:
                pass
        self.windows.clear()
        self.on_top.clear()
        self.active_name = None

    def eventFilter(self, widget, event):
        if self._main_dialog(widget):
            kind = event.type()
            if kind == QEvent.Type.Show:
                if self.opening or self._belongs_to_overlay(widget):
                    self._track(widget)
                elif widget in self.windows:
                    # A reusable panel (Credit Target or SRB menu) has returned
                    # to the dashboard; cancel any still-queued positioning.
                    self.windows.discard(widget)
                    if widget in self.on_top:
                        place_native(widget, topmost=False)
                        self.on_top.discard(widget)
            elif kind == QEvent.Type.Hide and widget in self.on_top:
                try:
                    place_native(widget, topmost=False)
                except RuntimeError:
                    pass
                self.on_top.discard(widget)
                QTimer.singleShot(0, self._update_active)
        return False

    def reveal_creator(self):
        """User click only; no game input, no change to running features."""
        if (
            self.foreground_game()
            or self.dock.mouse_passthrough
            or not self.locked
            or not self.enabled
            or not self.dock.isVisible()
            or QApplication.activeModalWidget() is not None
        ):
            return False
        return self.dock.mascot.reveal()

    def invoke(self, name):
        source = self.dock.sources.get(name)
        if (
            self.foreground_game()
            or self.dock.mouse_passthrough
            or not self.locked
            or not self.enabled
            or source is None
            or QApplication.activeModalWidget() is not None
        ):
            return
        # The original start control is disabled while running. This dedicated
        # UI toggle may stop the existing action without invoking F8 or
        # cancelling a separately armed Credit Target.
        if name == "start_btn" and self._auto_scrap_running():
            if not self._auto_scrap_stopping():
                self.main.stop_auto_scrap()
            self.update()
            return
        if not source.isEnabled():
            return
        game = self.foreground_game()
        if game:
            self.game = game
        bounds = self._valid_bounds(self.game)
        if bounds is None:
            return
        self.bounds = bounds
        self._close_panels()
        self.active_name = name
        self.opening += 1
        self._update_active()
        try:
            opener = self.panel_openers.get(name)
            if opener is not None:
                panel = opener()
            else:
                source.click()
                # Compatibility for callers that use a standard click surface.
                panel = (
                    getattr(self.main, "credit_dialog", None)
                    if name == "credit_btn"
                    else (
                        getattr(self.main, "_references", {}).get("menu")
                        if name == "srb_btn"
                        else None
                    )
                )
            if panel is not None and panel.isVisible():
                self._track(panel)
                panel.raise_()
                panel.activateWindow()
                if self.dock.isVisible():
                    place_native(self.dock, topmost=True)
        finally:
            self.opening -= 1
            self.update()

    def _auto_scrap_running(self):
        count_label = getattr(self.main, "count_label", None)
        return (
            callable(getattr(self.main, "stop_auto_scrap", None))
            and bool(getattr(self.main, "running", False))
            and count_label is not None
            and count_label.text() == tr("PULSES SENT")
        )

    def _auto_scrap_stopping(self):
        event = getattr(self.main, "stop_event", None)
        return event is not None and event.is_set()

    def _update_active(self):
        self.dock.auto_scrap_running = self._auto_scrap_running()
        self.dock.auto_scrap_stopping = self._auto_scrap_stopping()
        selected = set()
        visible_panel = False
        for window in tuple(self.windows):
            try:
                if window.isVisible():
                    visible_panel = True
                    break
            except RuntimeError:
                pass
        if self.active_name in self.panel_openers and (self.opening or visible_panel):
            selected.add(self.active_name)
        elif not self.opening and not visible_panel:
            self.active_name = None
        if getattr(self.main, "running", False):
            count_label = getattr(self.main, "count_label", None)
            mode = count_label.text() if count_label is not None else ""
            selected.add("cb23_btn" if mode == tr("CLAIM ATTEMPTS") else "start_btn")
        credit = getattr(self.main, "credit_dialog", None)
        if (
            getattr(credit, "target", None) is not None
            or getattr(credit, "alert_goal", None) is not None
        ):
            selected.add("credit_btn")
        # Match the dashboard's independent live status indicators. A watcher
        # stays enabled even if its visible capture area is temporarily covered.
        watch = getattr(self.main, "droid_alert", None)
        watch_active = bool(getattr(watch, "active", False))
        if watch_active:
            selected.add("watch_status_info_text_btn")
        timers = getattr(self.main, "timer_menu", None)
        drops = getattr(self.main, "drop_timers", None)
        values = {
            "rebirth": bool(getattr(timers, "rebirth", False)),
            "drop": bool(getattr(drops, "enabled", False)),
            "mission": bool(getattr(timers, "enabled", False)),
        }
        if any(values.values()) or getattr(
            getattr(timers, "timed_shutdown", None), "active", False
        ):
            selected.add("drop_btn")
        footer_state = getattr(self.main, "_watch_footer_state", "").upper()
        if "ERROR" in footer_state:
            watch_status = "ERROR"
        elif not watch_active:
            watch_status = "OFF"
        elif "STALLED" in footer_state:
            watch_status = "STALLED"
        elif "DELAYED" in footer_state or getattr(watch, "health_degraded", False):
            watch_status = "DELAYED"
        elif (
            "NOT VISIBLE" in footer_state
            or "PAUSED" in footer_state
            or not getattr(watch, "watch_visible", True)
        ):
            watch_status = "PAUSED"
        else:
            watch_status = "ON"
        self.dock.set_statuses(
            {
                **{key: "ON" if enabled else "OFF" for key, enabled in values.items()},
                "watch": watch_status,
            }
        )
        self.dock.mascot.set_shutdown_readout(
            timed_shutdown_readout(getattr(timers, "timed_shutdown", None))
        )
        self.dock.set_active(selected)

    def _sync_focus_hotkey(self, game):
        if self.hotkey_filter is None or os.name != "nt":
            return
        dock_active = self.dock.isVisible() and self.foreground_handle() == int(self.dock.winId())
        wanted = (
            self.enabled
            and self.dock.isVisible()
            and bool(game or dock_active or self._panel_foreground())
            and QApplication.activeModalWidget() is None
        )
        if wanted and not self._hotkey_attempted:
            self._hotkey_attempted = True
            self.hotkey_registered = register_focus_hotkey()
            self.dock.focus_hint.set_shortcut_available(self.hotkey_registered)
        elif not wanted:
            if self.hotkey_registered:
                unregister_focus_hotkey()
            self.hotkey_registered = False
            self._hotkey_attempted = False

    def toggle_focus_shortcut(self):
        """Switch only between an actual Fortnite window and its overlay."""
        if (
            not self.enabled
            or not self.dock.isVisible()
            or QApplication.activeModalWidget() is not None
        ):
            return False
        game = self.foreground_game()
        if game:
            if self._valid_bounds(game) is None:
                return False
            self.game = game
            self.dock.set_mouse_passthrough(False)
            success = request_window_focus(int(self.dock.winId()))
            self._update_pointer_access()
            return success
        dock_active = self.foreground_handle() == int(self.dock.winId())
        if (dock_active or self._panel_foreground()) and self._valid_bounds(self.game):
            success = request_window_focus(self.game)
            if success:
                # Dismiss overlay-owned controls, retaining an armed credit
                # target exactly as switching overlay buttons does.
                self._close_panels()
            self._update_pointer_access()
            return success
        return False

    def _update_pointer_access(self):
        # A click over the layered strip belongs to Fortnite while its window
        # is active. F7 or Alt-Tab to DroidOps Overlays to interact.
        game = self.foreground_game()
        self.dock.set_mouse_passthrough(bool(game))
        self._sync_focus_hotkey(game)
        return game

    def update(self):
        self._update_active()
        game = self._update_pointer_access()
        if game:
            self.game = game
        bounds = self._valid_bounds(self.game)
        if bounds is None and self.locate_game is not None:
            candidate = self.locate_game()
            if candidate:
                self.game = candidate
                bounds = self._valid_bounds(candidate)
        panel_active = self._panel_foreground()
        editing = bool(
            self.settings_dialog
            and self.settings_dialog.isVisible()
            and self.foreground_handle() == int(self.settings_dialog.winId())
        )
        dock_active = self.dock.isVisible() and self.foreground_handle() == int(self.dock.winId())
        game_context = bool(
            bounds and (game or panel_active or dock_active or self.opening or editing)
        )
        dock_context = game_context or (self.enabled and self._visible_dock_area(bounds))
        if dock_context:
            self.bounds = bounds
            credit = getattr(self.main, "credit_dialog", None)
            guard = getattr(credit, "lobby", None)
            # A lost credit reading is not a lobby. Keep the dock available
            # during OCR gaps; hide it only for positive lobby evidence or an
            # actual shutdown countdown, so a false OCR miss cannot strand it.
            checking_lobby = guard is not None and (
                guard.confirmed_since is not None or guard.deadline is not None
            )
            countdown = getattr(getattr(credit, "target", None), "deadline", None)
            if (
                self.enabled
                and QApplication.activeModalWidget() is None
                and not checking_lobby
                and countdown is None
            ):
                self.dock.present(bounds, self.game)
            else:
                self.dock.hide()
        else:
            self.dock.hide()
        self._sync_focus_hotkey(game)
        for window in tuple(self.windows):
            try:
                if not window.isVisible():
                    self.on_top.discard(window)
                    continue
                if game_context and window not in self.on_top:
                    place_native(window, topmost=True)
                    self.on_top.add(window)
                elif not game_context and window in self.on_top:
                    place_native(window, topmost=False)
                    self.on_top.discard(window)
            except RuntimeError:
                self.windows.discard(window)
                self.on_top.discard(window)

    def close(self):
        self.timer.stop()
        self.focus_timer.stop()
        if self.hotkey_registered:
            unregister_focus_hotkey()
            self.hotkey_registered = False
        if self.hotkey_filter is not None:
            QApplication.instance().removeNativeEventFilter(self.hotkey_filter)
            self.hotkey_filter = None
        for name, source in self.dock.sources.items():
            if name not in ("start_btn", "stop_btn"):
                try:
                    source.pressed.disconnect(self._dashboard_pressed)
                except RuntimeError:
                    pass
        self._close_panels()
        if self.settings_dialog:
            self.settings_dialog.close()
        self.dock.close()
        QApplication.instance().removeEventFilter(self)
        for window in tuple(self.on_top):
            try:
                place_native(window, topmost=False)
            except RuntimeError:
                pass
        self.on_top.clear()
        self.windows.clear()


class OverlaySettings(QDialog):
    """Modeless settings surface; the game dock can be dragged while it is open."""

    def __init__(self, parent, controller):
        super().__init__(parent)
        self.controller = controller
        self.setWindowTitle(tr("DroidOps | Overlays"))
        self.setObjectName("dropSettings")
        self.setMinimumWidth(440)
        self.setStyleSheet(
            """
        QDialog#dropSettings { background: #111219; }
        QLabel,QCheckBox { color: #f2eaf1; font: 14px 'Segoe UI'; }
        QLabel#overlayTitle { font: bold 23px 'Segoe UI'; color: #fff5f9; }
        QLabel#overlayHint { font: 13px 'Segoe UI'; color: #c0b3c0; }
        QPushButton { color: white; padding: 8px 16px; font: bold 14px 'Segoe UI';
                      background: #30202d; border: 1px solid #815469; border-radius: 5px; }
        QPushButton:hover { background: #4b2a40; }
        QSlider::groove:horizontal { height: 6px; border-radius: 3px; background: #45313e; }
        QSlider::handle:horizontal { background: #f18db2; width: 15px; margin: -5px 0; border-radius: 7px; }
        QSlider::groove:horizontal:disabled { background: #2c282f; }
        QSlider::handle:horizontal:disabled { background: #77707c; }
        """
            + alert_checkbox_style()
        )
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 20)
        root.setSpacing(13)
        title = QLabel(tr("Game button overlays"))
        title.setObjectName("overlayTitle")
        root.addWidget(title)
        self.display_hint = QLabel(
            tr(
                "Set Fortnite Window Mode to Windowed Fullscreen (borderless) for overlays and F7 mouse control."
            )
        )
        self.display_hint.setWordWrap(True)
        self.display_hint.setObjectName("overlayHint")
        self.display_hint.setStyleSheet("color:#ffb7c5; font-weight:700;")
        root.addWidget(self.display_hint)
        self.enabled = QCheckBox(tr("Show buttons over Fortnite"))
        root.addWidget(self.enabled)
        self.locked = QCheckBox(tr("Lock button position"))
        root.addWidget(self.locked)
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        self.hint.setObjectName("overlayHint")
        root.addWidget(self.hint)
        form = QFormLayout()
        self.controls = {}
        for name, title, minimum, maximum in (
            ("scale", "Button size", 70, 160),
            ("horizontal", "Horizontal", 0, 1000),
            ("vertical", "Vertical", 0, 1000),
        ):
            row = QHBoxLayout()
            slider = QSlider(Qt.Orientation.Horizontal)
            slider.setRange(minimum, maximum)
            slider.setSingleStep(1 if name == "scale" else 5)
            slider.setAccessibleName(tr(title))
            value = QLabel()
            value.setMinimumWidth(62)
            value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            row.addWidget(slider, 1)
            row.addWidget(value)
            form.addRow(tr(title), row)
            slider.valueChanged.connect(
                lambda result, n=name: controller.set_settings(**{n: result})
            )
            self.controls[name] = (slider, value)
        root.addLayout(form)
        row = QHBoxLayout()
        reset = QPushButton(tr("Reset layout"))
        reset.clicked.connect(
            lambda: controller.set_settings(scale=100, horizontal=1000, vertical=500)
        )
        row.addWidget(reset)
        row.addStretch()
        close = QPushButton(tr("Close"))
        close.clicked.connect(self.close)
        row.addWidget(close)
        root.addLayout(row)
        self.enabled.toggled.connect(lambda value: controller.set_settings(enabled=value))
        self.locked.toggled.connect(lambda value: controller.set_settings(locked=value))

    def refresh(self):
        c = self.controller
        with QSignalBlocker(self.enabled), QSignalBlocker(self.locked):
            self.enabled.setChecked(c.enabled)
            self.locked.setChecked(c.locked)
        for name, (slider, label) in self.controls.items():
            value = getattr(c, name)
            with QSignalBlocker(slider):
                slider.setValue(value)
            label.setText(tr(f"{value}%" if name == "scale" else f"{value / 10:.1f}%"))
            slider.setEnabled(name == "scale" or not c.locked)
        self.hint.setText(
            tr(
                "Locked: click buttons normally. Unlock to move them on the game or adjust their position."
                if c.locked
                else "Unlocked: drag any game button to move the entire group, or use the sliders. Lock to use the buttons again."
            )
        )
