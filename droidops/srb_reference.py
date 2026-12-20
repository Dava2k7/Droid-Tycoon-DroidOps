"""Offline SRB cycle paths and fusion recipes."""

from PySide6.QtCore import QEvent, QPoint, QSize, Qt, Signal
from PySide6.QtGui import QPixmap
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
LEVELS = (25, 50, 75, 100, 125, 150, 200, 250, 300)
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
        self.fit = False
        self.picture = ReferenceImage()
        self.picture.setAccessibleName(f"{title} reference image")
        self.picture.setToolTip(
            "Drag to move the image. Double-click to zoom in or return to 100%."
        )
        self._drag = None
        self.picture.installEventFilter(self)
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
        policy = (
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
            if self.fit
            else Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )
        self.setHorizontalScrollBarPolicy(policy)
        self.setVerticalScrollBarPolicy(policy)
        size = (
            self.viewport().size().boundedTo(self.image.size())
            if self.fit
            else self.image.size() * (self.zoom / 100)
        )
        if size.isEmpty():
            return
        pixmap = (
            self.image
            if size == self.image.size()
            else self.image.scaled(
                size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
            )
        )
        self.picture.setPixmap(pixmap)
        self.picture.setFixedSize(pixmap.size())
        if self.fit:
            self.zoom = round(100 * pixmap.width() / self.image.width())
        self._update_cursor()
        self.zoom_changed.emit(self.zoom)

    def set_zoom(self, percent, position=None):
        if position is None:
            position = self.picture.mapFrom(self.viewport(), self.viewport().rect().center())
        target = self.picture.mapTo(self.viewport(), position)
        x = min(1, max(0, position.x() / max(1, self.picture.width())))
        y = min(1, max(0, position.y() / max(1, self.picture.height())))
        self.fit = False
        self.zoom = percent
        self.refresh()
        self.horizontalScrollBar().setValue(round(x * self.picture.width()) - target.x())
        self.verticalScrollBar().setValue(round(y * self.picture.height()) - target.y())

    def fit_window(self):
        self.fit = True
        self.refresh()

    def step(self, direction):
        if direction > 0:
            zoom = next((z for z in LEVELS if z > self.zoom), LEVELS[-1])
        else:
            zoom = next((z for z in reversed(LEVELS) if z < self.zoom), LEVELS[0])
        self.set_zoom(zoom)

    def double_click(self, position):
        self.set_zoom(200 if self.zoom < 200 else 100, position)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.fit:
            self.refresh()


def viewer_size(image, available, chrome):
    """Use native image dimensions plus controls, capped to the work area."""
    return (image + chrome).boundedTo(available - QSize(24, 48))


def open_reference(parent, title, filename):
    dlg = QDialog(parent)
    dlg.setObjectName("srbReference")
    dlg.setWindowTitle(f"DroidOps | {title}")
    dlg.setStyleSheet(STYLE)
    dlg.setSizeGripEnabled(True)
    root = QVBoxLayout(dlg)
    root.setContentsMargins(12, 12, 12, 12)
    root.setSpacing(8)
    image = QPixmap(str(asset_path("references") / filename))
    buttons = QHBoxLayout()
    if image.isNull():
        message = QLabel("This reference image couldn’t be opened.")
        message.setWordWrap(True)
        root.addWidget(message)
    else:
        area = ImageViewport(image, title)
        root.addWidget(area, 1)
        minus, plus = QPushButton("−"), QPushButton("+")
        minus.setAccessibleName("Zoom out")
        plus.setAccessibleName("Zoom in")
        minus.clicked.connect(lambda: area.step(-1))
        plus.clicked.connect(lambda: area.step(1))
        actual = QPushButton("100%")
        actual.setAccessibleName("Actual size")
        actual.clicked.connect(lambda: area.set_zoom(100))
        fit = QPushButton("Fit")
        fit.setAccessibleName("Fit image to window")
        fit.clicked.connect(area.fit_window)
        ratio = QLabel("100%")
        ratio.setMinimumWidth(72)
        area.zoom_changed.connect(
            lambda percent: ratio.setText(f"{percent}%" + (" (fit)" if area.fit else ""))
        )
        for control in (minus, plus, actual, fit, ratio):
            buttons.addWidget(control)
    buttons.addStretch()
    back = QPushButton("Back")
    back.clicked.connect(dlg.accept)
    root.addLayout(buttons)
    if not image.isNull():
        margins = root.contentsMargins()
        edge = area.frameWidth() * 2
        chrome = QSize(
            margins.left() + margins.right() + edge,
            margins.top() + margins.bottom() + buttons.sizeHint().height() + root.spacing() + edge,
        )
        screen = parent.screen().availableGeometry()
        dlg.resize(viewer_size(image.size(), screen.size(), chrome))
        dlg.move(screen.center() - dlg.rect().center())
    dlg.exec()
    dlg.deleteLater()


def open_reference_menu(parent):
    dlg = QDialog(parent)
    dlg.setObjectName("srbReference")
    dlg.setWindowTitle("DroidOps | SRB Path/Fusion")
    dlg.setStyleSheet(STYLE)
    dlg.setMinimumWidth(405)
    root = QVBoxLayout(dlg)
    root.setContentsMargins(18, 16, 18, 16)
    root.setSpacing(10)
    heading = QLabel("SRB Path/Fusion")
    heading.setObjectName("referenceTitle")
    root.addWidget(heading)
    root.addWidget(QLabel("Choose a cycle path or open the fusion recipes."))
    grid = QGridLayout()
    grid.setSpacing(8)
    for index, (title, filename) in enumerate(REFERENCES):
        button = QPushButton(title)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.clicked.connect(lambda checked=False, t=title, f=filename: open_reference(dlg, t, f))
        if index < 6:
            grid.addWidget(button, index // 2, index % 2)
        else:
            grid.addWidget(button, 3, 0, 1, 2)
    root.addLayout(grid)
    close = QPushButton("Close")
    close.clicked.connect(dlg.accept)
    root.addWidget(close, 0, Qt.AlignmentFlag.AlignRight)
    dlg.exec()
    dlg.deleteLater()
