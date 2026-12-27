"""Optional top-level Windows overlay. Only window placement metadata is read."""

from .ui_text import tr
from .game_button_overlay import credit_countdown_status

import ctypes
from ctypes import wintypes
from datetime import datetime, timezone
from time import monotonic

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QLayout,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .alert_audio import audio
from .checkbox_style import alert_checkbox_style
from .resources import asset_path
from .drop_timers import (
    DEFAULT_ADVANCE_SECONDS,
    DEFAULT_MINUTES,
    DropReminderGate,
    drop_occurrence,
    countdown_text,
    format_minutes,
    parse_minutes,
    position,
    remaining_seconds,
)


class MonitorInfo(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", wintypes.DWORD),
    ]


def monitor_area(hwnd):
    user32 = ctypes.windll.user32
    user32.MonitorFromWindow.argtypes = (wintypes.HWND, wintypes.DWORD)
    user32.MonitorFromWindow.restype = wintypes.HMONITOR
    user32.GetMonitorInfoW.argtypes = (wintypes.HMONITOR, ctypes.POINTER(MonitorInfo))
    user32.GetMonitorInfoW.restype = wintypes.BOOL
    info = MonitorInfo()
    info.cbSize = ctypes.sizeof(info)
    monitor = user32.MonitorFromWindow(hwnd, 2)
    if monitor and user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
        r = info.rcWork
        return r.left, r.top, r.right, r.bottom
    return None


PREFIX = "dropTimers/"
DEFAULT_Y = 4
DISPLAY_ORDER = ("Kyber", "Mythic", "Stellar")
REMINDER_FILES = {name: f"drop_reminder_{name.lower()}.wav" for name in DISPLAY_ORDER}
COLORS = {"Kyber": "#b5ecff", "Mythic": "#ff6060", "Stellar": "#ffd700"}
STYLE = """
QDialog#dropSettings { background: #111219; }
QDialog#dropSettings QLabel, QDialog#dropSettings QCheckBox {
    color: #e8e5ee; font: 13px 'Segoe UI';
}
QDialog#dropSettings QLabel#dropTitle {
    color: #fff6f8; font: bold 23px 'Bahnschrift';
}
QDialog#dropSettings QLineEdit, QDialog#dropSettings QSpinBox {
    background: #171820; color: #fff6f8; border: 1px solid #675260;
    border-radius: 4px; padding: 5px; font: 14px 'Consolas';
}
QDialog#dropSettings QLabel#dropError { color: #ff9bad; }
QFrame#dropStrip { background: rgba(13, 14, 22, 226);
    border: 1px solid #78566e; border-radius: 8px; }
""" + alert_checkbox_style()


def read_setting(settings, key, default, lo, hi):
    try:
        return max(lo, min(hi, int(settings.value(PREFIX + key, default))))
    except (TypeError, ValueError):
        return default


class DropStrip(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("dropStrip")
        self.setStyleSheet(STYLE)
        row = QHBoxLayout(self)
        row.setSpacing(12)
        row.setContentsMargins(14, 7, 14, 7)
        self.labels = {}
        for i, name in enumerate(DISPLAY_ORDER):
            if i:
                separator = QLabel(tr("|"))
                separator.setStyleSheet("color: #827789; font: 16px 'Segoe UI';")
                row.addWidget(separator)
            label = QLabel()
            label.setTextFormat(Qt.TextFormat.RichText)
            label.setStyleSheet("background: transparent; font: bold 16px 'Consolas';")
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setMinimumWidth(134)
            row.addWidget(label, 1)
            self.labels[name] = label
        self.set_times(DEFAULT_MINUTES, datetime.now(timezone.utc), DEFAULT_ADVANCE_SECONDS)

    def set_times(self, schedule, now, advance_seconds=DEFAULT_ADVANCE_SECONDS):
        for name, label in self.labels.items():
            colour = COLORS[name]
            value = countdown_text(remaining_seconds(schedule[name], now, advance_seconds))
            text = f'<span style="color:{colour}">{tr(name.upper())}</span> <span style="color:#fff5fa">{value}</span>'
            if label.text() != text:
                label.setText(tr(text))
                label.setAccessibleName(f"{tr(name.upper())} {value}")


class CreditStrip(QFrame):
    """Read-only credit ETA using the same visual treatment as the top timers."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("dropStrip")
        self.setStyleSheet(STYLE)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 7, 14, 7)
        self.label = QLabel()
        self.label.setTextFormat(Qt.TextFormat.RichText)
        self.label.setStyleSheet("background: transparent; font: bold 16px 'Consolas';")
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addWidget(self.label)
        self.set_countdown("...")

    def set_countdown(self, value):
        title = tr("CREDIT TARGET")
        text = (
            f'<span style="color:#ffd886">{title}</span> <span style="color:#fff5fa">{value}</span>'
        )
        if self.label.text() != text:
            self.label.setText(text)
            self.label.setAccessibleName(f"{title} {value}")
            self.adjustSize()


class GameOverlay(QWidget):
    def __init__(self):
        super().__init__(
            None,
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowTransparentForInput
            | Qt.WindowType.WindowDoesNotAcceptFocus,
        )
        self.setWindowTitle(tr("DroidOps Drop Timers"))
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.strip = DropStrip(self)
        layout.addWidget(self.strip, 0, Qt.AlignmentFlag.AlignHCenter)
        self.credit_strip = CreditStrip(self)
        layout.addWidget(self.credit_strip, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.setSpacing(0)
        layout.setSizeConstraint(QLayout.SizeConstraint.SetFixedSize)
        self.credit_strip.hide()
        self.adjustSize()

    def set_rows(self, drops_enabled, credit_value):
        self.strip.setVisible(bool(drops_enabled))
        self.credit_strip.setVisible(credit_value != "OFF")
        if credit_value != "OFF":
            self.credit_strip.set_countdown(credit_value)
        self.layout().activate()
        self.adjustSize()

    def place(self, bounds, horizontal, vertical):
        # Use physical pixels for both windows. This avoids mixing Qt's logical
        # coordinates and Win32 coordinates on monitors with different scaling.
        hwnd = int(self.winId())
        user32 = ctypes.windll.user32
        get_style = user32.GetWindowLongPtrW
        get_style.argtypes = (wintypes.HWND, ctypes.c_int)
        get_style.restype = ctypes.c_ssize_t
        set_style = user32.SetWindowLongPtrW
        set_style.argtypes = (wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t)
        set_style.restype = ctypes.c_ssize_t
        current = get_style(hwnd, -20)
        # Layered, transparent, no-activate, tool-window.
        required = 0x80000 | 0x20 | 0x08000000 | 0x80
        if current & required != required:
            set_style(hwnd, -20, current | required)
        rect = wintypes.RECT()
        user32.GetWindowRect.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.RECT))
        user32.GetWindowRect.restype = wintypes.BOOL
        if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            self.hide()
            return
        x, y = position(
            bounds, (rect.right - rect.left, rect.bottom - rect.top), horizontal, vertical
        )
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
        if not set_pos(hwnd, -1, x, y, 0, 0, 0x0001 | 0x0010 | 0x0200):
            self.hide()
            return
        if not self.isVisible():
            self.show()


class DropTimers:
    """All settings are independent of Credit Target and Droid Watch."""

    def __init__(self, parent, settings, button, foreground_game, client_area, is_game):
        self.parent, self.settings, self.button = parent, settings, button
        self.foreground_game, self.client_area = foreground_game, client_area
        self.is_game = is_game
        self.last_game = None
        self.next_window_search = 0.0
        user32 = ctypes.windll.user32
        for function in (user32.IsWindowVisible, user32.IsIconic):
            function.argtypes = (wintypes.HWND,)
            function.restype = wintypes.BOOL
        self.enabled = str(settings.value(PREFIX + "enabled", False)).lower() in ("true", "1")
        self.horizontal = read_setting(settings, "horizontal", 0, -40, 40)
        self.vertical = read_setting(settings, "vertical", DEFAULT_Y, 0, 40)
        self.advance_seconds = read_setting(
            settings, "advanceSeconds", DEFAULT_ADVANCE_SECONDS, -60, 60
        )
        # Move the previous default higher once, while preserving other
        # customised positions and future choices of the original offset.
        if read_setting(settings, "layoutVersion", 1, 1, 2) == 1 and self.vertical == 7:
            self.vertical = DEFAULT_Y
            settings.setValue(PREFIX + "vertical", self.vertical)
            settings.setValue(PREFIX + "layoutVersion", 2)
            settings.sync()
        self.schedule = {}
        for name in DISPLAY_ORDER:
            default = DEFAULT_MINUTES[name]
            try:
                self.schedule[name] = parse_minutes(
                    str(settings.value(PREFIX + name, format_minutes(default)))
                )
            except ValueError:
                self.schedule[name] = default
        self.reminders = {
            name
            for name in DISPLAY_ORDER
            if settings.value(PREFIX + "reminder/" + name, False, type=bool)
        }
        self.reminder_gate = DropReminderGate()
        self.overlay = GameOverlay()
        self.preview = None
        self.preview_advance = None
        self.last_placement = None
        self.timer = QTimer(parent)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.setInterval(250)
        self.timer.timeout.connect(self.update)
        self.update_button()
        self.update()
        self.timer.start()

    def update_button(self):
        self.button.setText(tr("TIMERS/ALERTS"))

    def game_window(self):
        user32 = ctypes.windll.user32
        game = self.foreground_game()
        if game:
            self.last_game = game
            return game
        if self.last_game and user32.IsWindowVisible(self.last_game):
            return self.last_game
        self.last_game = None
        now = monotonic()
        if now < self.next_window_search:
            return None
        self.next_window_search = now + 1.0
        callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        user32.EnumWindows.argtypes = (callback_type, wintypes.LPARAM)
        user32.EnumWindows.restype = wintypes.BOOL

        @callback_type
        def find(hwnd, _):
            if user32.IsWindowVisible(hwnd) and self.is_game(hwnd):
                self.last_game = hwnd
                return False
            return True

        user32.EnumWindows(find, 0)
        return self.last_game

    def update(self):
        # Recompute from absolute UTC time every tick, even when hidden. This
        # naturally recovers after sleep, missed ticks and any clock correction.
        now = datetime.now(timezone.utc)
        self.overlay.strip.set_times(self.schedule, now, self.advance_seconds)
        if self.preview:
            self.preview.set_times(
                self.schedule,
                now,
                self.preview_advance if self.preview_advance is not None else self.advance_seconds,
            )
        self.update_reminders(now)
        credit_value = credit_countdown_status(getattr(self.parent, "credit_dialog", None))
        self.overlay.set_rows(self.enabled, credit_value)
        if self.enabled or credit_value != "OFF":
            game = self.game_window()
            # A credit-only overlay belongs over Fortnite, not an unrelated desktop.
            if not self.enabled and not game:
                self.overlay.hide()
                self.last_placement = None
                return
            bounds = (
                self.client_area(game) if game and not ctypes.windll.user32.IsIconic(game) else None
            )
            if not bounds or bounds[2] - bounds[0] < 640 or bounds[3] - bounds[1] < 360:
                # Keep showing on that display when the game is minimised.
                # Before the game is opened, use the app's display instead.
                anchor = game or (
                    int(self.overlay.winId())
                    if self.overlay.isVisible()
                    else int(self.parent.winId())
                )
                bounds = monitor_area(anchor)
            if bounds:
                horizontal, vertical = (
                    (self.horizontal, self.vertical) if self.enabled else (0, DEFAULT_Y)
                )
                placement = (
                    game,
                    bounds,
                    horizontal,
                    vertical,
                    self.overlay.width(),
                    self.overlay.height(),
                )
                if placement != self.last_placement or not self.overlay.isVisible():
                    self.overlay.place(bounds, horizontal, vertical)
                    self.last_placement = placement if self.overlay.isVisible() else None
                return
        self.overlay.hide()
        self.last_placement = None

    def reminder_valid(self, name, target, now=None):
        if not self.enabled or name not in self.reminders:
            return False
        seconds, current = drop_occurrence(
            self.schedule[name], now or datetime.now(timezone.utc), self.advance_seconds
        )
        # Existing alert playback is shared, but never play a stale one-minute reminder.
        return current == target and 45 <= seconds <= 60

    def update_reminders(self, now):
        if not self.enabled:
            return
        for name, target in self.reminder_gate.due(
            self.schedule, self.reminders, now, self.advance_seconds
        ):
            audio().enqueue(
                ("drop-reminder", name),
                asset_path(REMINDER_FILES[name]),
                valid=lambda name=name, target=target: self.reminder_valid(name, target),
            )

    def cancel_reminders(self):
        for name in DISPLAY_ORDER:
            audio().cancel(("drop-reminder", name), stop=True)

    def save(self):
        self.cancel_reminders()
        self.settings.setValue(PREFIX + "enabled", self.enabled)
        for name in DISPLAY_ORDER:
            self.settings.setValue(PREFIX + "reminder/" + name, name in self.reminders)
        self.settings.setValue(PREFIX + "horizontal", self.horizontal)
        self.settings.setValue(PREFIX + "vertical", self.vertical)
        self.settings.setValue(PREFIX + "advanceSeconds", self.advance_seconds)
        self.settings.setValue(PREFIX + "layoutVersion", 2)
        for name in DISPLAY_ORDER:
            minutes = self.schedule[name]
            self.settings.setValue(PREFIX + name, format_minutes(minutes))
        self.settings.sync()
        self.update_button()
        self.update()

    def configure(self, *, modeless=False, parent=None):
        dialog = QDialog(parent if parent is not None else self.parent)
        dialog.setObjectName("dropSettings")
        dialog.setWindowTitle(tr("DroidOps | Droid Drop Timer"))
        dialog.setStyleSheet(STYLE)
        dialog.setMinimumWidth(535)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(12)
        title = QLabel(tr("Droid Drop Timer"))
        title.setObjectName("dropTitle")
        layout.addWidget(title)
        self.preview = DropStrip(dialog)
        self.preview_advance = self.advance_seconds
        layout.addWidget(self.preview)
        header = QLabel(tr("1 minute voice reminder"))
        header.setStyleSheet("font: bold 14px 'Segoe UI';")
        layout.addWidget(header)
        reminder_row = QHBoxLayout()
        reminder_choices = {}
        for name in DISPLAY_ORDER:
            box = QCheckBox(tr(name))
            box.setStyleSheet(f"QCheckBox {{ color: {COLORS[name]}; font-weight: bold; }}")
            box.setChecked(name in self.reminders)
            box.setToolTip(tr(f"Voice only: {name} drop in one minute"))
            box.setAccessibleName(tr(f"{name} one minute voice reminder"))
            reminder_choices[name] = box
            reminder_row.addWidget(box, 1, Qt.AlignmentFlag.AlignHCenter)
        layout.addLayout(reminder_row)
        separator = QFrame()
        separator.setFrameShape(QFrame.Shape.HLine)
        separator.setStyleSheet("background: #302735; border: 0; max-height: 1px;")
        layout.addWidget(separator)
        enabled = QCheckBox(tr("Keep drop timer overlay visible (even outside Fortnite)"))
        enabled.setChecked(self.enabled)
        layout.addWidget(enabled)
        info = QLabel(tr("UTC minute marks each hour. Separate multiple marks with commas."))
        info.setWordWrap(True)
        layout.addWidget(info)
        form = QFormLayout()
        fields = {}
        for name in DISPLAY_ORDER:
            minutes = self.schedule[name]
            edit = QLineEdit(format_minutes(minutes))
            edit.setAccessibleName(tr(name + " UTC minute marks"))
            edit.setMaxLength(240)
            form.addRow(tr(name), edit)
            fields[name] = edit
        advance = QSpinBox()
        advance.setRange(-60, 60)
        advance.setSuffix(" s")
        advance.setValue(self.advance_seconds)
        advance.setAccessibleName(tr("Countdown timing adjustment in seconds"))
        form.addRow(tr("Timing adjustment"), advance)
        timing_help = QLabel(
            tr(
                "Positive seconds reach zero earlier. Negative seconds make it later. 0 uses unadjusted UTC."
            )
        )
        timing_help.setWordWrap(True)
        form.addRow(timing_help)

        def preview_adjustment(value):
            self.preview_advance = value
            self.update()

        advance.valueChanged.connect(preview_adjustment)
        x = QSpinBox()
        x.setRange(-40, 40)
        x.setSuffix("%")
        x.setValue(self.horizontal)
        x.setAccessibleName(tr("Horizontal offset from centre"))
        y = QSpinBox()
        y.setRange(0, 40)
        y.setSuffix("%")
        y.setValue(self.vertical)
        y.setAccessibleName(tr("Distance below top of game window"))
        form.addRow(tr("Horizontal offset"), x)
        form.addRow(tr("Below top of game"), y)
        layout.addLayout(form)
        reset = QPushButton(tr("Reset defaults"))
        layout.addWidget(reset)
        error = QLabel(tr(""))
        error.setObjectName("dropError")
        error.setWordWrap(True)
        layout.addWidget(error)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        layout.addWidget(buttons)
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("Back"))
        buttons.button(QDialogButtonBox.StandardButton.Save).setText(tr("Save"))
        buttons.rejected.connect(dialog.reject)

        def reset_values():
            for name, minutes in DEFAULT_MINUTES.items():
                fields[name].setText(format_minutes(minutes))
            x.setValue(0)
            y.setValue(DEFAULT_Y)
            advance.setValue(DEFAULT_ADVANCE_SECONDS)
            for box in reminder_choices.values():
                box.setChecked(False)

        def apply():
            try:
                schedule = {name: parse_minutes(edit.text()) for name, edit in fields.items()}
            except ValueError as exc:
                error.setText(tr(str(exc)))
                return
            self.enabled, self.schedule = enabled.isChecked(), schedule
            self.reminders = {name for name, box in reminder_choices.items() if box.isChecked()}
            self.horizontal, self.vertical = x.value(), y.value()
            self.advance_seconds = advance.value()
            self.save()
            dialog.accept()

        reset.clicked.connect(reset_values)
        buttons.accepted.connect(apply)
        self.update()

        def cleanup(*_):
            self.preview = None
            self.preview_advance = None
            dialog.deleteLater()

        if modeless:
            dialog.setWindowModality(Qt.WindowModality.NonModal)
            dialog.finished.connect(cleanup)
            dialog.show()
            return dialog
        try:
            dialog.exec()
        finally:
            cleanup()

    def close(self):
        self.cancel_reminders()
        self.timer.stop()
        self.overlay.close()
