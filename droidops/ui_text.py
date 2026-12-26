"""Translate display text without changing OCR, internal states or settings keys."""

import re
import sys
from functools import lru_cache
from pathlib import Path

from .locale import current_language, set_language
from .ui_catalog import ROWS

LANGS = ("es", "fr", "de", "pt-BR", "it")
TABLE = {}
for line in ROWS.strip().splitlines():
    if not line or line.startswith("#"):
        continue
    source, *values = line.split("¦")
    if len(values) != len(LANGS):
        raise ValueError("Invalid translation row: " + source)
    TABLE[source] = dict(zip(LANGS, values))


def load_installed_language():
    """Read the file that the installer writes beside the application package.

    Direct source runs and old installations without that file stay English.
    No live changes while scanning or while a shutdown target is armed.
    """
    try:
        root = (
            Path(sys.executable).resolve().parent
            if getattr(sys, "frozen", False)
            else Path(__file__).resolve().parent.parent
        )
        selected = (root / "installed-language.txt").read_text(encoding="utf-8-sig").strip()
    except (OSError, UnicodeError):
        selected = "en"
    return set_language(selected)


def _patterns():
    for key, values in TABLE.items():
        if not re.search(r"\{\d+\}", key):
            continue
        bits = re.split(r"(\{\d+\})", key)
        if sum(len(b) for b in bits if not re.fullmatch(r"\{\d+\}", b)) < 3:
            continue
        result = ""
        groups = set()
        for bit in bits:
            if re.fullmatch(r"\{\d+\}", bit):
                group = "v" + bit[1:-1]
                if group in groups:
                    result += f"(?P={group})"
                else:
                    groups.add(group)
                    result += f"(?P<{group}>.*?)"
            else:
                result += re.escape(bit)
        yield re.compile(result, re.DOTALL), values


PATTERNS = tuple(_patterns())


def tr(value):
    """Translate a string; overloaded Qt constructors can also pass objects."""
    lang = current_language()
    if lang == "en" or not isinstance(value, str) or not value:
        return value
    return _translate(value, lang)


@lru_cache(maxsize=8192)
def _translate(value, lang):
    translations = TABLE.get(value)
    if translations:
        return translations[lang]
    for pattern, translations in PATTERNS:
        match = pattern.fullmatch(value)
        if match:
            return re.sub(
                r"\{(\d+)\}",
                lambda m: _translate(match.group("v" + m.group(1)), lang),
                translations[lang],
            )
    # Multi-line status messages and compound title/status text.
    for sep in ("\n", " + ", " • ", " · ", " / ", " | ", "  –  "):
        if sep in value:
            return sep.join(_translate(piece, lang) for piece in value.split(sep))
    # Numeric credits, preserve exact units and punctuation.
    if value.endswith(" credits"):
        return value[: -len("credits")] + TABLE["credits"][lang]
    if value.endswith(" UTC minute marks"):
        return (
            _translate(value[: -len(" UTC minute marks")], lang)
            + " "
            + TABLE["UTC minute marks"][lang]
        )
    if value.isupper() and value.capitalize() in TABLE:
        return TABLE[value.capitalize()][lang].upper()
    # Canonical variant and rarity combination (rather than touching OCR keys).
    words = value.split(" ")
    if len(words) == 2 and words[-1].lower() in {"common", "rare", "epic", "legendary", "mythic"}:

        def match_case(word):
            if word.isupper():
                return _translate(word.capitalize(), lang).upper()
            return _translate(word, lang)

        return " ".join(match_case(word) for word in words)
    return value


def fit_dialog_height(dialog, available_height=None, available_width=None):
    """On short/high-DPI displays, scroll lengthy localized dialogs safely.

    Ordinary-size displays retain the original layout and geometry. The inner
    controls and all signals remain the same; only a constrained viewport is
    added when the full content would extend beyond the usable screen.
    """
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtGui import QColor, QPalette
    from PySide6.QtWidgets import QFrame, QScrollArea, QVBoxLayout, QWidget

    layout = dialog.layout()
    if layout is None:
        return
    screen = dialog.screen()
    # A dialog created on the dashboard may subsequently move to a different
    # monitor. Recalculate its viewport once Qt reports the new screen.
    if not getattr(dialog, "_i18n_screen_hook_pending", False):
        dialog._i18n_screen_hook_pending = True

        def bind_screen():
            handle = dialog.windowHandle()
            if handle is not None:
                handle.screenChanged.connect(lambda *_: fit_dialog_height(dialog))
            else:
                dialog._i18n_screen_hook_pending = False

        QTimer.singleShot(0, dialog, bind_screen)
    if available_height is None:
        available_height = screen.availableGeometry().height() if screen is not None else 1040
    if available_width is None:
        available_width = screen.availableGeometry().width() if screen is not None else 1920
    max_height = max(240, int(available_height) - 44)
    max_width = max(280, int(available_width) - 24)

    def resize_viewport(scroll, content_width, content_height):
        # A second call can occur after display scaling changes or moving to a
        # smaller screen. Reuse the original widget tree and update both bounds.
        width = min(max_width, content_width + scroll.verticalScrollBar().sizeHint().width() + 2)
        height = min(
            max_height,
            content_height
            + (scroll.horizontalScrollBar().sizeHint().height() if width < content_width else 0),
        )
        dialog.setMinimumHeight(min(240, height))
        dialog.setMaximumHeight(max_height)
        dialog.setFixedWidth(width)
        dialog.resize(width, height)

    existing_scroll = getattr(dialog, "_i18n_scroll", None)
    if existing_scroll is not None:
        content = existing_scroll.widget()
        resize_viewport(existing_scroll, content.minimumWidth(), content.minimumHeight())
        return
    required = max(
        dialog.minimumHeight(), layout.minimumSize().height(), layout.sizeHint().height()
    )
    width = max(dialog.width(), dialog.minimumWidth(), layout.sizeHint().width())
    if required <= max_height and width <= max_width:
        return
    content = QWidget()
    content.setObjectName("localizedDialogContent")
    # A scroll area's default viewport uses the platform's light Base palette.
    # Match the original dark dialog without changing inherited label styling.
    background = "#111219" if dialog.objectName() == "credit" else "#18151a"
    palette = content.palette()
    for role in (QPalette.ColorRole.Window, QPalette.ColorRole.Base):
        palette.setColor(role, QColor(background))
    palette.setColor(QPalette.ColorRole.WindowText, QColor("#f5f0f1"))
    palette.setColor(QPalette.ColorRole.Text, QColor("#f5f0f1"))
    content.setPalette(palette)
    content.setAutoFillBackground(True)
    content.setStyleSheet(f"QWidget#localizedDialogContent {{ background-color: {background}; }}")
    content.setLayout(layout)
    content.setMinimumSize(width, required)
    scroll = QScrollArea(dialog)
    scroll.setObjectName("localizedDialogScroll")
    scroll.setFrameShape(QFrame.Shape.NoFrame)
    scroll.setPalette(palette)
    scroll.viewport().setPalette(palette)
    scroll.viewport().setAutoFillBackground(True)
    scroll.setStyleSheet(
        f"QScrollArea#localizedDialogScroll {{ background-color: {background}; border: 0; }}"
        "QScrollArea#localizedDialogScroll > QWidget > QScrollBar:vertical,"
        "QScrollArea#localizedDialogScroll > QScrollBar:vertical {"
        "background: #211822; width: 12px; margin: 0; }"
        "QScrollArea#localizedDialogScroll QScrollBar::handle:vertical {"
        "background: #783649; border: 1px solid #aa5367; border-radius: 3px; min-height: 20px; }"
        "QScrollArea#localizedDialogScroll QScrollBar::add-line:vertical,"
        "QScrollArea#localizedDialogScroll QScrollBar::sub-line:vertical {height: 0;}"
        "QScrollArea#localizedDialogScroll QScrollBar::add-page:vertical,"
        "QScrollArea#localizedDialogScroll QScrollBar::sub-page:vertical {background: #211822;}"
    )
    scroll.setWidgetResizable(True)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    scroll.setWidget(content)
    outer = QVBoxLayout(dialog)
    outer.setContentsMargins(0, 0, 0, 0)
    outer.addWidget(scroll)
    dialog._i18n_scroll = scroll
    resize_viewport(scroll, width, required)
