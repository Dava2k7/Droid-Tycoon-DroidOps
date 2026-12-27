"""Read the displayed credit balance and qualify a one-shot PC shutdown."""

from dataclasses import dataclass, replace
from decimal import Decimal
import re
import time

UNIT_NAMES = {
    "": "Credits",
    "K": "Thousand",
    "M": "Million",
    "B": "Billion",
    "T": "Trillion",
    "Qa": "Quadrillion",
    "Qt": "Quintillion",
}
UNITS = {unit: 1000**index for index, unit in enumerate(UNIT_NAMES)}
WARNING_SECONDS = 60
CONFIRMATIONS = 3
PREVIEW_WIDTH, PREVIEW_HEIGHT = 432, 76


def credits(amount, unit, *, reading=False):
    if unit not in UNITS or not re.fullmatch(
        r"(?:[0-9]{1,21}|[0-9]{1,3}(?:,[0-9]{3}){1,6})(?:\.[0-9]{1,2})?", amount
    ):
        raise ValueError("Enter a positive amount with up to two decimal places.")
    value = Decimal(amount.replace(",", "")) * UNITS[unit]
    if not reading and value <= 0:
        raise ValueError("Enter an amount above zero.")
    if value != value.to_integral_value():
        raise ValueError("Enter a whole number of credits or choose a larger unit.")
    if value >= 1000 * UNITS["Qt"]:
        raise ValueError("Choose a target below 1,000 Qt.")
    return int(value)


def parse_target(text, selected):
    """Allow a pasted unit to override the selection only when explicitly recognised."""
    match = re.fullmatch(r"([0-9.,]+)\s*([A-Za-z]+)?", text.strip())
    if not match:
        raise ValueError("Enter an amount such as 1.7 or 1,700,000.")
    amount, suffix = match.groups()
    if suffix:
        names = {"credit": ""}
        for marker, name in UNIT_NAMES.items():
            names[marker.lower()] = marker
            names[name.lower()] = marker
        if suffix.lower() not in names:
            raise ValueError("Choose Credits, K, M, B, T, Qa or Qt.")
        selected = names[suffix.lower()]
    return amount, selected, credits(amount, selected)


class Target:
    """Decide on fresh frames only. A missing or low balance clears all progress."""

    def __init__(self, goal):
        self.goal = goal
        self.count = 0
        self.deadline = None
        self.last = None
        self.fired = False

    def observe(self, value, now):
        if self.fired or (self.last is not None and now <= self.last):
            return False
        if value is None or value < self.goal or (self.last is not None and now - self.last > 3):
            self.count = 0
            self.deadline = None
        self.last = now
        if value is None or value < self.goal:
            return False
        self.count += 1
        if self.count >= CONFIRMATIONS and self.deadline is None:
            self.deadline = now + WARNING_SECONDS
        if self.deadline is not None and now >= self.deadline:
            self.fired = True
        return self.fired


def credit_region(bounds):
    left, top, right, bottom = bounds
    w, h = right - left, bottom - top
    # Keep the complete long Qa/Qt amount and some clearance. The coin
    # starts near 2.75%; six-digit balances can extend beyond 16.5%.
    # The coin-relative reader still isolates the first contiguous white row.
    return (
        left + round(w * 0.012),
        top + round(h * 0.778),
        left + round(w * 0.19),
        top + round(h * 0.889),
    )


def _single_marker(glyph, ocr):
    """Read a single letter or a final unscaled digit, without forcing a unit."""
    import cv2
    import numpy as np

    image = cv2.copyMakeBorder(glyph, 14, 14, 21, 21, cv2.BORDER_CONSTANT)
    height, width = image.shape
    ocr.SetVariable("tessedit_char_whitelist", "")
    votes = {}
    for skew in (0, 0.18, 0.26):
        transform = np.float32([[1, skew, -skew * height / 2], [0, 1, 0]])
        data = 255 - cv2.warpAffine(image, transform, (width, height))
        ocr.SetImageBytes(data.tobytes(), width, height, 1, width)
        text = ocr.GetUTF8Text().strip().upper()
        if not re.fullmatch("[0-9KMB]", text) or ocr.MeanTextConf() < 65:
            continue
        votes[text] = votes.get(text, 0) + 1
        if votes[text] >= 2:
            return text
    return None


def _suffix(glyphs, ocr):
    """Check Q descender and terminal letter shape, independently of digit OCR."""
    import cv2
    import numpy as np

    def hole(glyph):
        contours, _ = cv2.findContours(glyph, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        return sum(cv2.contourArea(c) > 0.03 * glyph.size for c in contours) >= 2

    last = glyphs[-1]
    lh, lw = last.shape
    q = glyphs[-2] if len(glyphs) > 1 else None
    if q is not None and 63 <= len(q) <= 76 and hole(q):
        if 49 <= lh <= 61 and 28 <= lw <= 43 and not hole(last):
            return "Qt", 2
        if 35 <= lh <= 52 and 34 <= lw <= 60 and hole(last):
            return "Qa", 2
        return None, 0
    # Capital T has a wide continuous crossbar and a much narrower stem.
    if 50 <= lh <= 64 and not hole(last):
        ink = (last > 0).sum(axis=1)
        middle = last[lh // 2 - 2 : lh // 2 + 3].nonzero()[1].mean()
        bottom = last[-10:-3].nonzero()[1].mean()
        if (
            ink[2:9].mean() >= lw * 0.78
            and ink[-12:-3].mean() < lw * 0.57
            and abs(middle - bottom) < lw * 0.17
        ):
            return "T", 1
    if not 49 <= lh <= 64:
        return None, 0
    char = _single_marker(last, ocr)
    if char in ("K", "M") and not hole(last) and lw >= lh * 0.82:
        return char, 1
    if char == "B" and hole(last):
        # An 8 has two curved lobes. A B has a straight, possibly italic stem.
        edge = np.argmax(last > 0, axis=1)[2:-2]
        rows = np.arange(len(edge))
        fitted = np.polyval(np.polyfit(rows, edge, 1), rows)
        if np.max(np.abs(edge - fitted)) < 0.06 * lw:
            return "B", 1
    if char and char.isdigit():
        return "", 0
    return None, 0


def read_amount(mask, ocr):
    """Only the white main row. Require an independent decimal and digit count."""
    import cv2
    import numpy as np

    _, labels, boxes, _ = cv2.connectedComponentsWithStats(mask)
    parts = []
    for i, (x, y, w, h, area) in enumerate(boxes[1:], 1):
        if area < 70 or x < 4:
            continue
        dot = 8 <= h <= 20 and 11 <= w <= 29 and 48 <= y <= 64
        letter = 34 <= h <= 78 and 16 <= w <= 92 and y < 34
        if dot or letter:
            parts.append((x, y, w, h, i, dot))
    parts.sort()
    if not parts or parts[0][0] > 40:
        return None
    split = False
    for index, (prev, part) in enumerate(zip(parts, parts[1:]), 1):
        if part[0] - (prev[0] + prev[2]) > 16:
            # Chips, highlights or scenery to the right are separate from
            # the first contiguous run. Do not read a broken number as raw credits.
            parts = parts[:index]
            split = True
            break
    # Never interpret a cropped terminal character as another unit.
    if any(x + w >= mask.shape[1] - 1 or y + h >= mask.shape[0] - 1 for x, y, w, h, _, _ in parts):
        return None
    glyphs = [np.uint8(labels[y : y + h, x : x + w] == i) * 255 for x, y, w, h, i, dot in parts]
    unit, length = _suffix(glyphs, ocr)
    if unit is None:
        return None
    if not unit and split:
        return None
    number = parts[:-length] if length else parts
    if not number or any(not d and not 49 <= h <= 63 for _, _, _, h, _, d in number):
        return None
    pattern = "".join("." if p[-1] else "#" for p in number)
    if not unit and "." in pattern:
        return None
    if not re.fullmatch(r"#{1,3}(?:\.#{1,2})?", pattern):
        return None
    # The credit font's 1 and 7 are easy to confuse in a tight italic row.
    # Use their measured shapes as an independent check on the OCR digits.
    shapes = []
    for part, glyph in zip(number, glyphs):
        gh, gw = glyph.shape
        if part[-1]:
            shapes.append(".")
        elif 0.51 < gw / gh < 0.68 and 0.52 < (glyph > 0).mean() < 0.69:
            shapes.append("1")
        elif (
            0.84 < gw / gh < 1.05
            and (glyph[1:8] > 0).mean() > 0.83
            and glyph[-10:-3].nonzero()[1].mean() < gw * 0.34
        ):
            shapes.append("7")
        else:
            shapes.append(None)
    image = np.isin(labels, [p[4] for p in number]).astype(np.uint8) * 255
    # Remove the suffix by component, even where italic letters overlap in x.
    x, y, w, h = cv2.boundingRect(image)
    image = cv2.copyMakeBorder(image[y : y + h, x : x + w], 12, 12, 22, 22, cv2.BORDER_CONSTANT)
    height, width = image.shape
    ocr.SetVariable("tessedit_char_whitelist", "0123456789.")
    votes = {}
    for skew, ratio in ((0, 1), (0.18, 1), (0.26, 1), (0, 0.65), (-0.05, 0.65)):
        transform = np.float32([[1, skew, -skew * height / 2], [0, 1, 0]])
        data = 255 - cv2.warpAffine(image, transform, (width, height))
        if ratio != 1:
            data = cv2.resize(data, (int(width * ratio), height))
        ocr.SetImageBytes(data.tobytes(), data.shape[1], height, 1, data.shape[1])
        text = ocr.GetUTF8Text().strip()
        # Restore an omitted decimal only when its white component exists
        # and every digit matches the independently measured 1/7 shapes.
        if all(shapes) and "." in shapes and text == "".join(shapes).replace(".", ""):
            text = "".join(shapes)
        if re.sub("[0-9]", "#", text) != pattern or ocr.MeanTextConf() < 60:
            continue
        if any(shape and shape != char for shape, char in zip(shapes, text)):
            continue
        votes[text] = votes.get(text, 0) + 1
        if votes[text] >= 2 and (unit == "" or Decimal(text) > 0):
            return text, unit
    return None


@dataclass(frozen=True)
class BalanceScan:
    result: tuple[str, str] | None
    status: str
    preview: bytes = b""
    lobby: object = None
    game_bounds: tuple | None = None


def scan_balance(frame, ocr):
    """Find the credit coin and read only the white row immediately beside it."""
    import cv2
    import numpy as np

    bgr = frame[:, :, :3]
    gold = cv2.inRange(bgr, (0, 100, 150), (110, 230, 255))
    boxes = cv2.connectedComponentsWithStats(gold)[2][1:]
    # Prefer the large gold icon to transient, coin-coloured background details.
    preview = b""
    for x, y, w, h, area in sorted(boxes, key=lambda box: -int(box[4])):
        if w < 30 or not (0.79 < h / w < 0.99 and 0.36 < area / (w * h) < 0.69):
            continue
        scale = w / 104
        left, top = x + round(108 * scale), y + round(6 * scale)
        roi = bgr[top : top + round(87 * scale), left : left + round(465 * scale)]
        if roi.shape[0] < round(86 * scale) or roi.shape[1] < 72 * scale:
            continue
        # The old preview stopped 95 reference pixels before the OCR
        # region, visibly cropping long Qa/Qt suffixes. Include the complete
        # actual reader region and retain its aspect ratio in the preview.
        margin = max(2, round(4 * scale))
        crop = bgr[
            max(0, y - margin) : max(y + h, top + roi.shape[0]) + margin,
            max(0, x - margin) : left + roi.shape[1] + margin,
        ]
        ch, cw = crop.shape[:2]
        fit = min(PREVIEW_WIDTH / cw, PREVIEW_HEIGHT / ch)
        pw, ph = max(1, round(cw * fit)), max(1, round(ch * fit))
        resized = cv2.resize(
            crop, (pw, ph), interpolation=cv2.INTER_AREA if fit < 1 else cv2.INTER_CUBIC
        )
        rgb = np.zeros((PREVIEW_HEIGHT, PREVIEW_WIDTH, 3), dtype=np.uint8)
        px, py = (PREVIEW_WIDTH - pw) // 2, (PREVIEW_HEIGHT - ph) // 2
        rgb[py : py + ph, px : px + pw] = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)
        preview = rgb.tobytes()
        row = cv2.resize(roi, (round(roi.shape[1] / scale), 87), interpolation=cv2.INTER_CUBIC)
        white = row.min(axis=2)
        # The white HUD has a black outline. A stricter second pass filters
        # bright sand or a character behind the number without losing the dot.
        for cutoff in (178, 219):
            result = read_amount(np.uint8(white >= cutoff) * 255, ocr)
            if result:
                return BalanceScan(result, "Live balance", preview)
    if preview:
        return BalanceScan(None, "Digits unclear", preview)
    return BalanceScan(None, "Gold icon not found")


def read_balance(frame, ocr):
    return scan_balance(frame, ocr).result


def _game_bounds(window, visibility, identify, client_area):
    if not window or not visibility.window_drawn(window) or not identify(window):
        return None
    bounds = client_area(window)
    if not bounds or bounds[2] - bounds[0] < 640 or bounds[3] - bounds[1] < 360:
        return None
    return bounds


def capture_balance(screen, window, bounds, visibility, ocr):
    """Test the credit row itself. A window outside the row must not block it."""
    import numpy as np

    left, top, right, bottom = bounds
    width, height = right - left, bottom - top
    # On the reference HUD a long amount can extend to 16.5%. Check
    # visibility of the suffix area as well as the coin and digits.
    for fx in (0.04, 0.065, 0.085, 0.105, 0.12, 0.14, 0.16, 0.17):
        x = left + round(width * fx)
        y = top + round(height * 0.83)
        if visibility.window_at_centre((x, y, x + 1, y + 1)) != window:
            return BalanceScan(None, "Credit area covered")
    frame = np.asarray(screen.grab(credit_region(bounds)))
    if not frame[:, :, :3].any():
        return BalanceScan(None, "Blank game capture")
    return scan_balance(frame, ocr)


def capture_lobby(screen, window, bounds, visibility, ocr):
    """Capture only the game client, and reject words obscured by other apps."""
    import numpy as np
    from .lobby_detection import LobbyScan, scan_lobby

    left, top, right, bottom = bounds
    width, height = right - left, bottom - top

    def visible(word):
        x = left + round(word.x * width)
        y = top + round(word.y * height)
        return visibility.window_at_centre((x, y, x + 1, y + 1)) == window

    frame = np.asarray(screen.grab(bounds))
    if frame.shape[:2] != (height, width):
        return LobbyScan()
    return scan_lobby(frame, ocr, visible)


def monitor_balance(stop, publish, armed=None):
    """Capture only while previewing or armed, following the visible game client."""
    from mss import MSS
    from tesserocr import PSM, PyTessBaseAPI

    from .droid_alert import (
        FortniteVisibility,
        client_area,
        find_game_window,
        identify_fortnite_for_scan,
    )
    from .resources import asset_path

    visibility = FortniteVisibility(identify_fortnite_for_scan)
    window = None

    def bounds_of(hwnd):
        return _game_bounds(hwnd, visibility, identify_fortnite_for_scan, client_area)

    with (
        MSS() as screen,
        PyTessBaseAPI(path=str(asset_path("tessdata")), psm=PSM.SINGLE_LINE) as ocr,
        PyTessBaseAPI(path=str(asset_path("tessdata")), psm=PSM.SPARSE_TEXT) as lobby_ocr,
    ):
        while not stop.is_set():
            # Ignore launcher and helper windows belonging to the same process.
            foreground = visibility.user32.GetForegroundWindow()
            if foreground != window and bounds_of(foreground):
                window = foreground
            bounds = bounds_of(window)
            if not bounds:
                window = find_game_window(bounds_of)
                bounds = bounds_of(window)
            stamp = time.monotonic()
            if bounds:
                scan = capture_balance(screen, window, bounds, visibility, ocr)
            else:
                scan = BalanceScan(None, "Fortnite not visible")
            if armed is not None and armed.is_set() and scan.result is None:
                from .lobby_detection import LobbyScan

                try:
                    lobby = (
                        capture_lobby(screen, window, bounds, visibility, lobby_ocr)
                        if bounds
                        else LobbyScan()
                    )
                except (OSError, RuntimeError, ValueError):
                    lobby = LobbyScan()
                scan = replace(scan, lobby=lobby)
            scan = replace(scan, game_bounds=bounds)
            if not stop.is_set():
                publish(scan, stamp)
            stop.wait(0.75)
