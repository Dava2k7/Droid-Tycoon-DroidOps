"""Offline SRB cycle paths and fusion recipes."""

from .ui_text import tr

from PySide6.QtCore import QEvent, QPoint, QSize, Qt, Signal
from PySide6.QtGui import QPixmap, QPainter, QShortcut, QKeySequence
from PySide6.QtWidgets import QSlider
from PySide6.QtCore import QSignalBlocker
from math import log
from PySide6.QtWidgets import (
    QDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
)

from .resources import asset_path

REFERENCES = tuple((f"Cycle {n}", f"cycle-{n}.png") for n in range(1, 7)) + (
    ("Fusion Recipe Guide", "fusion-recipe.png"),
)
MIN_ZOOM, MAX_ZOOM = 1, 800
STYLE = """
QDialog#srbReference { background: #121016; }
QDialog#srbReference QLabel { color: #f5e8ed; }
QDialog#srbReference QLabel#referenceTitle { color: #ff8aa4; font-size: 21px; font-weight: 700; }
QDialog#srbReference QPushButton {
    color: #fff0f4; background: #301b26; border: 1px solid #844258;
    border-radius: 6px; padding: 8px 16px;
}
QDialog#srbReference QPushButton:hover { background: #54283c; }
QDialog#srbReference QPushButton:focus { border-color: #ff8aa4; }
QDialog#srbReference QScrollArea { background: #17131b; border: 1px solid #654052; }
"""


class ReferenceImage(QLabel):
    double_clicked = Signal(QPoint)

    def __init__(self, image):
        super().__init__()
        # Downsample once for smaller windows. Never allocate an enlarged bitmap.
        self.levels = [image]
        while min(self.levels[-1].width(), self.levels[-1].height()) > 250:
            prev = self.levels[-1]
            self.levels.append(
                prev.scaledToWidth(prev.width() // 2, Qt.TransformationMode.SmoothTransformation)
            )

    def paintEvent(self, event):
        source = self.levels[0]
        for level in self.levels[1:]:
            if level.width() < self.width():
                break
            source = level
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            painter.drawPixmap(self.rect(), source)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.double_clicked.emit(event.position().toPoint())
            event.accept()
        else:
            super().mouseDoubleClickEvent(event)


class ImageViewport(QScrollArea):
    zoom_changed = Signal(int)

    def __init__(self, image, title):
        super().__init__()
        self.image = image
        self.zoom = 100
        self.fit = True
        self.picture = ReferenceImage(image)
        self.picture.setAccessibleName(tr(f"{title} reference image"))
        self.picture.setToolTip(
            tr("Wheel to zoom here. Drag to pan. Double-click for detail or Fit.")
        )
        self._drag = None
        self.picture.installEventFilter(self)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setWidget(self.picture)
        self.setMinimumSize(240, 160)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.picture.double_clicked.connect(self.double_click)
        for bar in (self.horizontalScrollBar(), self.verticalScrollBar()):
            bar.rangeChanged.connect(self._update_cursor)
        self.refresh()

    def _can_pan(self):
        return not self.fit and bool(
            self.horizontalScrollBar().maximum() or self.verticalScrollBar().maximum()
        )

    def _update_cursor(self, *_):
        if not self._can_pan():
            self._drag = None
            cursor = Qt.CursorShape.ArrowCursor
        else:
            cursor = (
                Qt.CursorShape.ClosedHandCursor if self._drag else Qt.CursorShape.OpenHandCursor
            )
        self.picture.setCursor(cursor)

    def _end_drag(self):
        self._drag = None
        self._update_cursor()

    def eventFilter(self, watched, event):
        if watched is self.picture:
            kind = event.type()
            if (
                kind == QEvent.Type.MouseButtonPress
                and event.button() == Qt.MouseButton.LeftButton
                and self._can_pan()
            ):
                self._drag = (
                    event.globalPosition(),
                    self.horizontalScrollBar().value(),
                    self.verticalScrollBar().value(),
                )
                self._update_cursor()
                return True
            if kind == QEvent.Type.MouseMove and self._drag is not None:
                if not event.buttons() & Qt.MouseButton.LeftButton:
                    self._end_drag()
                    return False
                position, horizontal, vertical = self._drag
                delta = event.globalPosition() - position
                self.horizontalScrollBar().setValue(horizontal - round(delta.x()))
                self.verticalScrollBar().setValue(vertical - round(delta.y()))
                return True
            if (
                kind == QEvent.Type.MouseButtonRelease
                and event.button() == Qt.MouseButton.LeftButton
                and self._drag is not None
            ):
                self._end_drag()
                return True
            if kind in (
                QEvent.Type.MouseButtonDblClick,
                QEvent.Type.UngrabMouse,
                QEvent.Type.Hide,
                QEvent.Type.WindowDeactivate,
            ):
                self._end_drag()
        return super().eventFilter(watched, event)

    def refresh(self):
        size = (
            self.image.size().scaled(self.viewport().size(), Qt.AspectRatioMode.KeepAspectRatio)
            if self.fit
            else self.image.size() * (self.zoom / 100)
        )
        if size.isEmpty():
            return
        self.picture.setFixedSize(size)
        if self.fit:
            self.zoom = round(100 * size.width() / self.image.width())
        self._update_cursor()
        self.zoom_changed.emit(self.zoom)

    def set_zoom(self, percent, position=None):
        if position is None:
            position = self.picture.mapFrom(self.viewport(), self.viewport().rect().center())
        target = self.picture.mapTo(self.viewport(), position)
        x = min(1, max(0, position.x() / max(1, self.picture.width())))
        y = min(1, max(0, position.y() / max(1, self.picture.height())))
        self.fit = False
        self.zoom = max(MIN_ZOOM, min(MAX_ZOOM, round(percent)))
        self.refresh()
        self.horizontalScrollBar().setValue(round(x * self.picture.width()) - target.x())
        self.verticalScrollBar().setValue(round(y * self.picture.height()) - target.y())

    def fit_window(self):
        self.fit = True
        self.refresh()

    def step(self, direction, position=None):
        target = round(self.zoom * 1.12 ** max(-12, min(12, direction)))
        if target == self.zoom:
            target += 1 if direction > 0 else -1
        self.set_zoom(target, position)

    def wheelEvent(self, event):
        steps = event.angleDelta().y() / 120 or event.pixelDelta().y() / 60
        if steps:
            self.step(steps, self.picture.mapFrom(self.viewport(), event.position().toPoint()))
        event.accept()

    def double_click(self, position):
        if self.fit:
            self.set_zoom(max(100, self.zoom * 2), position)
        else:
            self.fit_window()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.fit:
            self.refresh()


def viewer_size(image, available, chrome):
    """Use native image dimensions plus controls, capped to the work area."""
    return (image + chrome).boundedTo(available - QSize(24, 48))


def _raise_existing(parent, key):
    dlg = getattr(parent, "_references", {}).get(key)
    if dlg is None:
        return False
    if dlg.isMinimized():
        dlg.showNormal()
    dlg.raise_()
    dlg.activateWindow()
    return True


def _show(parent, key, dlg):
    if not hasattr(parent, "_references"):
        parent._references = {}
    windows = parent._references
    windows[key] = dlg
    dlg.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    dlg.finished.connect(lambda _: windows.pop(key, None))
    dlg.show()


def close_references(parent):
    for dlg in list(getattr(parent, "_references", {}).values()):
        dlg.close()


def open_reference(parent, title, filename):
    if _raise_existing(parent, filename):
        return
    # Independent windows allow the dashboard to come to the front.
    dlg = QDialog(None, Qt.WindowType.Window)
    dlg.setWindowIcon(parent.windowIcon())
    dlg.setObjectName("srbReference")
    dlg.setWindowTitle(tr(f"DroidOps | {title}"))
    dlg.setStyleSheet(STYLE)
    dlg.setSizeGripEnabled(True)
    root = QVBoxLayout(dlg)
    root.setContentsMargins(12, 12, 12, 12)
    root.setSpacing(8)
    image = QPixmap(str(asset_path("references") / filename))
    buttons = QHBoxLayout()
    if image.isNull():
        message = QLabel(tr("This reference image could not be opened."))
        message.setWordWrap(True)
        root.addWidget(message)
    else:
        area = ImageViewport(image, title)
        root.addWidget(area, 1)
        bar = QHBoxLayout()
        bar.setSpacing(5)
        minus, plus = QPushButton(tr("-")), QPushButton(tr("+"))
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(0, 600)
        slider.setAccessibleName(tr("Guide zoom"))
        slider.setMinimumWidth(64)
        slider.valueChanged.connect(lambda v: area.set_zoom(MAX_ZOOM ** (v / 600)))
        ratio = QLabel()
        ratio.setMinimumWidth(42)
        ratio.setAlignment(Qt.AlignmentFlag.AlignCenter)
        actual = QPushButton(tr("100%"))
        fit = QPushButton(tr("Fit"))
        fit.setCheckable(True)
        fit.setStyleSheet("QPushButton:checked {background:#78314c; border-color:#ff8aa4;}")
        for button, tip, action, keys in (
            (minus, "Zoom out", lambda: area.step(-1), ["-", "Ctrl+-"]),
            (plus, "Zoom in", lambda: area.step(1), ["+", "=", "Ctrl++", "Ctrl+="]),
            (actual, "Actual size", lambda: area.set_zoom(100), ["Ctrl+1"]),
            (fit, "Fit automatically as you resize", area.fit_window, ["Ctrl+0"]),
        ):
            button.setAccessibleName(tr(tip))
            button.setToolTip(tr(tip + " (" + keys[0] + ")"))
            button.setAutoDefault(False)
            button.setStyleSheet(button.styleSheet() + "QPushButton {padding:5px 8px;}")
            button.clicked.connect(action)
            for key in keys:
                shortcut = QShortcut(QKeySequence(key), dlg)
                shortcut.activated.connect(action)

        def update_zoom(percent):
            with QSignalBlocker(slider):
                slider.setValue(round(600 * log(max(1, percent), MAX_ZOOM)))
            ratio.setText(tr(f"{percent}%"))
            fit.setChecked(area.fit)
            minus.setEnabled(percent > MIN_ZOOM)
            plus.setEnabled(percent < MAX_ZOOM)

        area.zoom_changed.connect(update_zoom)
        update_zoom(area.zoom)
        for control in (minus, slider, plus, ratio, actual, fit):
            bar.addWidget(control, int(control is slider))
        root.addLayout(bar)
    buttons.addStretch()
    more = QPushButton(tr("More guides"))
    more.clicked.connect(lambda: open_reference_menu(parent))
    buttons.addWidget(more)
    back = QPushButton(tr("Close"))
    back.clicked.connect(dlg.accept)
    root.addLayout(buttons)
    if not image.isNull():
        margins = root.contentsMargins()
        edge = area.frameWidth() * 2
        chrome = QSize(
            margins.left() + margins.right() + edge,
            margins.top()
            + margins.bottom()
            + buttons.sizeHint().height()
            + bar.sizeHint().height()
            + 2 * root.spacing()
            + edge,
        )
        screen = parent.screen().availableGeometry()
        dlg.resize(viewer_size(image.size(), screen.size(), chrome))
        offset = 26 * (sum(k != "menu" for k in getattr(parent, "_references", {})) % 7)
        pos = screen.center() - dlg.rect().center() + QPoint(offset, offset)
        dlg.move(
            min(pos.x(), screen.right() - dlg.width() - 10),
            min(pos.y(), screen.bottom() - dlg.height() - 40),
        )
    _show(parent, filename, dlg)


def open_reference_menu(parent, *, owner=None):
    target_owner = owner if owner is not None else parent
    existing = getattr(parent, "_references", {}).get("menu")
    if existing is not None:
        if existing.parentWidget() is not target_owner:
            existing.setParent(target_owner, Qt.WindowType.Dialog)
            if owner is None:
                existing.move(target_owner.frameGeometry().center() - existing.rect().center())
            existing.show()
        _raise_existing(parent, "menu")
        return existing
    dlg = QDialog(target_owner)
    dlg.setObjectName("srbReference")
    dlg.setWindowTitle(tr("DroidOps | SRB Path/Fusion"))
    dlg.setStyleSheet(STYLE)
    dlg.setMinimumWidth(520)
    root = QVBoxLayout(dlg)
    root.setContentsMargins(18, 16, 18, 16)
    root.setSpacing(10)
    heading = QLabel(tr("SRB Path/Fusion"))
    heading.setObjectName("referenceTitle")
    root.addWidget(heading)
    description = QLabel(tr("Select any number of guides. Each opens in its own window."))
    description.setWordWrap(True)
    root.addWidget(description)
    grid = QGridLayout()
    grid.setSpacing(8)
    for index, (title, filename) in enumerate(REFERENCES):
        button = QPushButton(tr(title))
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.clicked.connect(
            lambda checked=False, t=title, f=filename: open_reference(parent, t, f)
        )
        if index < 6:
            grid.addWidget(button, index // 2, index % 2)
        else:
            grid.addWidget(button, 3, 0, 1, 2)
    root.addLayout(grid)
    close = QPushButton(tr("Close"))
    close.clicked.connect(dlg.accept)
    root.addWidget(close, 0, Qt.AlignmentFlag.AlignRight)
    _show(parent, "menu", dlg)
    return dlg
