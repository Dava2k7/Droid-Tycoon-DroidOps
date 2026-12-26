"""Interactive, non-activating countdown on the captured Fortnite client."""

from .ui_text import tr

import ctypes
from ctypes import wintypes
import os
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget


def watch_protection(bounds, target, margin=16):
    """Convert the saved notification crop to padded client-relative bounds."""
    if not bounds or target is None:
        return ()
    left, top, right, bottom = bounds
    w, h = right - left, bottom - top
    if w <= 0 or h <= 0:
        return ()
    if all(hasattr(target, key) for key in ("x0", "y0", "x1", "y1")):
        a, b, c, d = target.x0, target.y0, target.x1, target.y1
    else:
        try:
            l, t, r, bottom_target = target
            a, b, c, d = (l - left) / w, (t - top) / h, (r - left) / w, (bottom_target - top) / h
        except (TypeError, ValueError):
            return ()
    if c <= 0 or a >= 1 or d <= 0 or b >= 1:
        return ()
    return (
        (
            max(0, a - margin / w),
            max(0, b - margin / h),
            min(1, c + margin / w),
            min(1, d + margin / h),
        ),
    )


def overlay_position(bounds, size, protected=()):
    """Prefer exact centre; move only as far as necessary to avoid HUD/Watch."""
    left, top, right, bottom = bounds
    w, h = right - left, bottom - top
    ow, oh = size
    protected = tuple(protected) + ((0, 0.0, 1, 0.20), (0.0, 0.77, 0.20, 0.9))
    cx, cy = left + (w - ow) / 2, top + (h - oh) / 2

    def clamp_x(value):
        return max(left, min(right - ow, round(value)))

    def clamp_y(value):
        return max(top, min(bottom - oh, round(value)))

    xs = {clamp_x(cx)}
    ys = {clamp_y(cy)}
    boxes = []
    for a, b, c, d in protected:
        l, t, r, bt = (
            left + w * (a - 0.01),
            top + h * (b - 0.01),
            left + w * (c + 0.01),
            top + h * (d + 0.01),
        )
        boxes.append((l, t, r, bt))
        xs.update((clamp_x(l - ow), clamp_x(r)))
        ys.update((clamp_y(t - oh), clamp_y(bt)))

    def score(x, y):
        overlap = sum(
            max(0, min(x + ow, r) - max(x, l)) * max(0, min(y + oh, b) - max(y, t))
            for l, t, r, b in boxes
        )
        return overlap, (x - cx) ** 2 + (y - cy) ** 2, x, y

    _, _, x, y = min(score(x, y) for x in xs for y in ys)
    return x, y


class ShutdownOverlay(QWidget):
    def __init__(self, cancel):
        super().__init__(
            None,
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowDoesNotAcceptFocus,
        )
        self.setWindowTitle(tr("DroidOps shutdown warning"))
        self.setObjectName("shutdownOverlay")
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setStyleSheet("""
        QWidget#shutdownOverlay { background: #211419; border: 3px solid #fa4a65; border-radius: 8px; }
        QLabel { color: #fff5f6; font: bold 16px 'Segoe UI'; background: transparent; }
        QLabel#shutdownSeconds { color: #ffb7bf; font: bold 26px 'Segoe UI'; }
        QPushButton { background: #b72540; color: white; font: bold 17px 'Segoe UI';
                      border: 1px solid #ff8294; border-radius: 5px; padding: 9px; }
        QPushButton:hover { background: #e03753; }
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        self.reason = QLabel(tr("PC SHUTDOWN"))
        self.reason.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.reason)
        self.seconds = QLabel()
        self.seconds.setObjectName("shutdownSeconds")
        self.seconds.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.seconds)
        self.cancel_button = QPushButton(tr("CANCEL SHUTDOWN"))
        self.cancel_button.setAccessibleName(tr("Cancel shutdown"))
        self.cancel_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_button.clicked.connect(cancel)
        layout.addWidget(self.cancel_button)
        self.setMinimumWidth(320)
        self.adjustSize()

    def present(self, seconds, lobby, bounds, protected=()):
        self.reason.setText(tr("LOBBY MENU RECOGNISED" if lobby else "CREDIT TARGET REACHED"))
        self.seconds.setText(tr(f"PC shutdown in {seconds}s"))
        if not bounds or bounds[2] - bounds[0] < 640 or bounds[3] - bounds[1] < 360:
            self.hide()
            return False
        # This overlay is intentionally interactive, not transparent for input.
        # Use physical Win32 coordinates to track the game across monitors/DPI.
        if os.name == "nt":
            try:
                self.adjustSize()
                hwnd = int(self.winId())
                user32 = ctypes.windll.user32
                user32.GetWindowRect.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.RECT))
                user32.GetWindowRect.restype = wintypes.BOOL
                rect = wintypes.RECT()
                if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
                    self.hide()
                    return False
                x, y = overlay_position(
                    bounds, (rect.right - rect.left, rect.bottom - rect.top), protected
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
                    return False
            except (AttributeError, OSError):
                self.hide()
                return False
        else:
            self.adjustSize()
            self.move(*overlay_position(bounds, (self.width(), self.height()), protected))
        if not self.isVisible():
            self.show()
        return True
