"""Screen-only Playtime Reward check for the optional stick motion in Auto Scrap."""

import logging
import re
import threading
import time

from .resources import asset_path


def _text(ocr, pixels, alphabet=""):
    ocr.SetVariable("tessedit_char_whitelist", alphabet)
    height, width = pixels.shape
    ocr.SetImageBytes(pixels.tobytes(), width, height, 1, width)
    return ocr.GetUTF8Text().replace(" ", "").strip().upper()


def reward_region(bounds):
    """Lower left of the game client, including room for different HUD scales."""
    left, top, right, bottom = bounds
    w, h = right - left, bottom - top
    return left, top + round(h * 0.66), left + round(w * 0.17), top + round(h * 0.82)


def read_reward(frame, ocr):
    """Read only a white M:SS or MM:SS beneath the turquoise Playtime Reward title."""
    import cv2
    import numpy as np

    # Find the long uninterrupted cyan strip above the lettering. Use its
    # width as the scale, so the same check works in windowed and full screen.
    cyan = cv2.inRange(frame[:, :, :3], (145, 145, 0), (255, 255, 105))
    strip = cv2.morphologyEx(cyan, cv2.MORPH_OPEN, np.ones((1, 81), np.uint8))
    boxes = cv2.connectedComponentsWithStats(strip)[2][1:]
    for x, y, w, h, _ in boxes:
        if w < 95 or not 0.012 * w <= h <= 0.047 * w:
            continue
        scale = w / 340
        panel = frame[y : y + round(86 * scale), x : x + w, :3]
        if len(panel) < round(86 * scale):
            continue
        panel = cv2.resize(panel, (340, 86), interpolation=cv2.INTER_CUBIC)
        header = panel[2:33, 25:330, 1]
        clock = panel[37:85, 62:252].min(axis=2)
        if (header > 145).mean() < 0.35 or (clock < 75).mean() < 0.52:
            continue
        # Tesseract sometimes reads the stylised Y in PLAYTIME as a V.
        title = _text(ocr, cv2.threshold(header, 124, 255, cv2.THRESH_BINARY)[1])
        if title not in ("PLAYTIMEREWARD", "PLAVTIMEREWARD"):
            continue
        clock = cv2.resize(clock, (380, 96), interpolation=cv2.INTER_CUBIC)
        binary = cv2.threshold(clock, 140, 255, cv2.THRESH_BINARY_INV)[1]
        digits = _text(ocr, binary, "0123456789:CLAIM")
        match = re.fullmatch(r"([0-9]{1,2}):([0-5][0-9])", digits)
        if match:
            return int(match[1]) * 60 + int(match[2])
    return None


class Countdown:
    """Require a real downward tick and expire stale or stationary readings."""

    def __init__(self):
        self.previous = None
        self.last_seen = self.last_tick = float("-inf")

    def observe(self, seconds, now):
        if not seconds or now - self.last_seen > 0.85:
            self.last_tick = float("-inf")
        elif seconds != self.previous:
            self.last_tick = now if self.previous == seconds + 1 else float("-inf")
        self.previous = seconds
        self.last_seen = now
        return bool(seconds) and now - self.last_tick < 1.25


class RewardNudge:
    """One local observer per Auto Scrap session. Never owns or sends controller input."""

    def __init__(self, identify):
        self.identify = identify
        self.stopped = threading.Event()
        self.valid_until = 0.0
        self.resume_at = 0.0
        self.worker = threading.Thread(target=self._watch, name="PlaytimeReward", daemon=True)

    def start(self):
        try:
            self.worker.start()
        except RuntimeError:
            pass  # Auto Scrap can still run without the optional movement.

    def close(self):
        self.stopped.set()
        if self.worker.is_alive():
            self.worker.join(timeout=0.5)

    def due(self, now, interval):
        if self.stopped.is_set() or now >= self.valid_until or now < self.resume_at:
            return False
        self.resume_at = now + interval
        return True

    def _watch(self):
        while not self.stopped.is_set():
            try:
                self._sample()
            except Exception:
                # Reopen capture after a display change without interrupting scrap.
                self.valid_until = 0.0
                logging.getLogger(__name__).warning("Reward timer unavailable", exc_info=True)
                self.stopped.wait(3.0)

    def _sample(self):
        import numpy as np
        from mss import MSS
        from tesserocr import PSM, PyTessBaseAPI
        from .droid_alert import FortniteVisibility, client_area, find_game_window

        visibility = FortniteVisibility(self.identify)
        window = None
        timer = Countdown()
        with (
            MSS() as screen,
            PyTessBaseAPI(path=str(asset_path("tessdata")), psm=PSM.SINGLE_LINE) as ocr,
        ):
            while not self.stopped.is_set():
                # Resume scanning shortly before the next nudge is due.
                delay = self.resume_at - time.monotonic() - 2.0
                if delay > 0 and self.stopped.wait(delay):
                    break
                if not window or not self.identify(window):
                    window = find_game_window(self.identify)
                    timer = Countdown()
                bounds = client_area(window) if window else None
                region = reward_region(bounds) if bounds else None
                now = time.monotonic()
                seconds = None
                if region and visibility.area_clear(window, region):
                    seconds = read_reward(np.asarray(screen.grab(region)), ocr)
                self.valid_until = now + 0.40 if timer.observe(seconds, now) else 0.0
                self.stopped.wait(0.25 if seconds is not None else 0.75)
