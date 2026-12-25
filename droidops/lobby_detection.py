"""Conservative, resolution-independent lobby safeguard for armed Credit Target.

No game inputs. Missing credits alone can warn, never shut down. Recognition
uses spatially related words from the actual visible Fortnite client.
"""

from dataclasses import dataclass
import re

NAV = frozenset(("SHOP", "LOCKER", "PASSES", "CREW", "QUESTS"))
CONFIRM_SECONDS = 15
FAILURE_SECONDS = 60
MAX_GAP = 6


@dataclass(frozen=True)
class Word:
    text: str
    confidence: float
    box: tuple[float, float, float, float]

    @property
    def x(self):
        return (self.box[0] + self.box[2]) / 2

    @property
    def y(self):
        return (self.box[1] + self.box[3]) / 2


@dataclass(frozen=True)
class LobbyScan:
    recognised: bool = False
    valid_frame: bool = False
    evidence: str = ""
    protected: tuple = ()


def qualify(words, visual_logo=False):
    """Return evidence only when two separate groups of controls agree."""
    good = [w for w in words if w.confidence >= 60]
    nav = [w for w in good if w.text in NAV and w.y <= 0.35]
    for seed in nav:
        row = [w for w in nav if abs(w.y - seed.y) <= 0.045]
        names = {w.text for w in row}
        if len(names) < 3 or max(w.x for w in row) - min(w.x for w in row) < 0.12:
            continue
        for privacy in good:
            if privacy.text not in ("PUBLIC", "PRIVATE") or privacy.y <= seed.y + 0.12:
                continue
            for play in good:
                if play.text != "PLAY" or not 0.025 <= play.y - privacy.y <= 0.22:
                    continue
                if abs(play.x - privacy.x) > 0.17:
                    continue
                title = [
                    w
                    for w in good
                    if w.text in ("DROID", "TYCOON")
                    and privacy.y - 0.32 <= w.y < privacy.y - 0.02
                    and abs(w.x - privacy.x) <= 0.20
                ]
                # A changed logo/background can fail OCR; four independent
                # navigation labels plus the stacked privacy/play controls
                # still provide a strong text-only lobby signature.
                if len(names) >= 4 or visual_logo or {w.text for w in title} == {"DROID", "TYCOON"}:
                    return LobbyScan(
                        True,
                        True,
                        f"{','.join(sorted(names))}; {privacy.text} / PLAY",
                        tuple(w.box for w in row + [privacy, play] + title),
                    )
    return LobbyScan(False, True)


def _words(image, ocr, rect, full_size, light):
    import cv2
    import numpy as np
    from tesserocr import RIL

    x, y, X, Y = rect
    crop = image[y:Y, x:X, :3]
    if crop.size == 0:
        return []
    if light == "strict-dark":
        mask = np.uint8(crop.max(axis=2) > 37) * 255
    elif light:
        mask = np.uint8(crop.min(axis=2) < 218) * 255
    else:
        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        mask = np.uint8(gray >= 90) * 255
    # Normalise small displays for OCR; cap large crops for predictable speed.
    h, w = mask.shape
    scale = min(2.0, max(0.5, 1600 / w)) if w > 1600 or w < 800 else 1.0
    if scale != 1:
        mask = cv2.resize(mask, None, fx=scale, fy=scale, interpolation=cv2.INTER_NEAREST)
    ocr.SetImageBytes(mask.tobytes(), mask.shape[1], mask.shape[0], 1, mask.shape[1])
    ocr.Recognize()
    it = ocr.GetIterator()
    result = []
    fw, fh = full_size
    if it:
        while True:
            try:
                raw = it.GetUTF8Text(RIL.WORD) or ""
                token = re.sub(r"[^A-Z]", "", raw.upper())
                confidence = it.Confidence(RIL.WORD)
                box = it.BoundingBox(RIL.WORD)
                if token in NAV | {"PLAY", "PUBLIC", "PRIVATE", "DROID", "TYCOON"} and box:
                    a, b, c, d = box
                    result.append(
                        Word(
                            token,
                            confidence,
                            (
                                (x + a / scale) / fw,
                                (y + b / scale) / fh,
                                (x + c / scale) / fw,
                                (y + d / scale) / fh,
                            ),
                        )
                    )
            except RuntimeError:
                pass
            if not it.Next(RIL.WORD):
                break
    return result


def _logo_match(frame, rect, privacy, visible):
    """Multi-scale match of the supplied logo silhouette; no background pixels."""
    import cv2
    import numpy as np
    from .resources import asset_path

    exemplar = cv2.imread(str(asset_path("lobby_logo.png")), cv2.IMREAD_GRAYSCALE)
    if exemplar is None:
        return False
    h, w = frame.shape[:2]
    x, y, X, Y = rect
    # Search above the privacy control, wherever the card moved.
    top = max(y, round((privacy.y - 0.35) * h))
    bottom = min(Y, round((privacy.y - 0.015) * h))
    if bottom <= top:
        return False
    zone = np.uint8(frame[top:bottom, x:X, :3].min(axis=2) > 225) * 255
    base = w / 2047
    for multiplier in (0.7, 0.85, 1.0, 1.15, 1.35):
        tw = max(20, round(exemplar.shape[1] * base * multiplier))
        th = max(8, round(exemplar.shape[0] * base * multiplier))
        if zone.shape[0] < th or zone.shape[1] < tw:
            continue
        template = cv2.resize(exemplar, (tw, th), interpolation=cv2.INTER_NEAREST)
        _, score, _, loc = cv2.minMaxLoc(cv2.matchTemplate(zone, template, cv2.TM_CCOEFF_NORMED))
        a, b = loc
        marker = Word(
            "LOGO", 100, ((x + a) / w, (top + b) / h, (x + a + tw) / w, (top + b + th) / h)
        )
        if score >= 0.72 and abs(marker.x - privacy.x) < 0.20 and visible(marker):
            return True
    return False


def scan_lobby(frame, ocr, visible=lambda word: True):
    """OCR broad, overlapping relative areas, not fixed pixels or artwork."""
    h, w = frame.shape[:2]
    if w < 640 or h < 360 or not frame[:, :, :3].any():
        return LobbyScan()

    def nav_count(words):
        return len({a.text for a in words if a.text in NAV and a.confidence >= 60})

    words = _words(frame, ocr, (0, 0, w, round(h * 0.18)), (w, h), True)
    if nav_count(words) < 3:
        words += _words(frame, ocr, (0, 0, w, round(h * 0.35)), (w, h), True)
    if nav_count(words) < 3:
        # UI themes can reverse foreground/background colours.
        words += _words(frame, ocr, (0, 0, w, round(h * 0.18)), (w, h), "strict-dark")
        if nav_count(words) < 3:
            words += _words(frame, ocr, (0, 0, w, round(h * 0.35)), (w, h), False)
    words = [a for a in words if visible(a)]
    if nav_count(words) < 3:
        return LobbyScan(False, True)
    # Default left card first; overlap middle/right for layout and scaling changes.
    for start, end in ((0, 0.45), (0.25, 0.75), (0.55, 1)):
        rect = (round(w * start), round(h * 0.24), round(w * end), h)
        dark = _words(frame, ocr, rect, (w, h), False)
        current = words + [a for a in dark if visible(a)]
        scan = qualify(current)
        if scan.recognised:
            return scan
        # A reversed theme or redesigned card is still recognisable from words.
        light = _words(frame, ocr, rect, (w, h), True)
        current += [a for a in light if visible(a)]
        scan = qualify(current)
        if scan.recognised:
            return scan
        # Strong visual-logo corroboration for a 3-of-5 header.
        if (
            any(a.text in ("PUBLIC", "PRIVATE") for a in current)
            and any(a.text == "PLAY" for a in current)
            and any(
                _logo_match(frame, rect, a, visible)
                for a in current
                if a.text in ("PUBLIC", "PRIVATE") and a.confidence >= 60
            )
        ):
            scan = qualify(current, visual_logo=True)
            if scan.recognised:
                return scan
    return LobbyScan(False, True)


class LobbyGuard:
    """Per-arm state. Positive detection must persist through a fresh warning."""

    def __init__(self, warning_seconds=60):
        self.warning_seconds = warning_seconds
        self.play_seen = False
        self.last = None
        self.missing_since = None
        self.confirmed_since = None
        self.deadline = None
        self.warned = False
        self.fired = False

    def observe(self, has_balance, scan, stamp):
        if self.fired or (self.last is not None and stamp <= self.last):
            return None
        if self.last is not None and stamp - self.last > MAX_GAP:
            self.confirmed_since = self.deadline = self.missing_since = None
        self.last = stamp
        if has_balance:
            self.play_seen = True
            self.confirmed_since = self.deadline = self.missing_since = None
            self.warned = False
            return None
        if not self.play_seen:
            return None
        if scan.valid_frame and scan.recognised:
            self.missing_since = None
            if self.confirmed_since is None:
                self.confirmed_since = stamp
            if self.deadline is None and stamp - self.confirmed_since >= CONFIRM_SECONDS:
                self.deadline = stamp + self.warning_seconds
                return "recognised"
            if self.deadline is not None and stamp >= self.deadline:
                self.fired = True
                return "shutdown"
        else:
            self.confirmed_since = self.deadline = None
            if self.missing_since is None:
                self.missing_since = stamp
            if not self.warned and stamp - self.missing_since >= FAILURE_SECONDS:
                self.warned = True
                return "not_detected"
        return None
