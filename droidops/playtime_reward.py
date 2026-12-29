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


# Title outline from the current blue Playtime Reward HUD, cropped to text only.
_BLUE_TITLE_MASK = "eNrtlUkCwyAMA6X/f7o9tARbMoQk7QmfSFiswQvAtm1PGZt9PvJMG/drv3PdPh570qneT7cy7svO6bfyOgL+gcAFBD1oggAwST4EmNs0fhj8nENoK6hKy6NBf0znNydYGjyLgCGCSpQ/MXhFjUDDDVR+guiUl9CPmC4wYtYRsIRAj4CIELzBZQALBBd+3yEAzaN4q6pRixm+PIu0NTOq9B6CyEBVCjQC+ghijMAZwig6zq1tZ7az2XxOCPVDwEkpwD8RVxFcuY6q2SPQIaDSVSFoyE0jTsLag3EHQfPdvQ6u1+WkWkLwfcwh8BcI27Zte9sLZ4kFgw=="


def read_blue_layout(frame, ocr):
    """Match the current title independently of the background cyan strip.

    Return (matched_title, seconds). A recognised Claim or unreadable clock
    remains ineligible. Only the white numeric clock directly under the title
    is accepted, so the adjacent World Mission clock cannot cause a nudge.
    """
    import base64
    import zlib
    import cv2
    import numpy as np

    scale = 230 / frame.shape[0]
    pixels = cv2.resize(frame[:, :, :3], None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    dark = (pixels[:, :, 1] < 100).astype(np.uint8)
    cyan = cv2.inRange(pixels, (145, 145, 0), (255, 255, 105))
    template = np.frombuffer(
        zlib.decompress(base64.b64decode(_BLUE_TITLE_MASK)), dtype=np.uint8
    ).reshape(19, 195)
    candidates = []
    for factor in (1.0, 0.90, 1.10, 0.80, 1.20, 0.70, 1.35, 0.60, 1.50):
        w, h = max(1, round(195 * factor)), max(1, round(19 * factor))
        if w > dark.shape[1] or h > dark.shape[0]:
            continue
        t = cv2.resize(template, (w, h), interpolation=cv2.INTER_NEAREST)
        _, score, _, (x, y) = cv2.minMaxLoc(cv2.matchTemplate(dark, t, cv2.TM_CCOEFF_NORMED))
        if score >= 0.68:
            if cyan[y : y + h, x : x + w].mean() >= 100:
                candidates.append((score, x, y, w, h))
    for _, x, y, w, h in sorted(candidates, reverse=True)[:3]:
        left = x + round(0.12 * w)
        right = x + round(0.82 * w)
        top = y + round(0.105 * w)
        bottom = y + round(0.275 * w)
        if bottom > len(pixels) or right > pixels.shape[1]:
            continue
        clock = pixels[top:bottom, left:right].min(axis=2)
        if not clock.size or (clock < 75).mean() < 0.50:
            continue
        for threshold in (140, 155, 115):
            image = cv2.resize(clock, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
            binary = cv2.threshold(image, threshold, 255, cv2.THRESH_BINARY_INV)[1]
            binary = cv2.copyMakeBorder(binary, 8, 8, 10, 10, cv2.BORDER_CONSTANT, value=255)
            digits = _text(ocr, binary, "0123456789:CLAIM")
            if digits == "CLAIM":
                return True, None
            match = re.fullmatch(r"([0-9]{1,2}):([0-5][0-9])", digits)
            if match:
                return True, int(match[1]) * 60 + int(match[2])
    return bool(candidates), None


def read_reward(frame, ocr):
    """Read only a white M:SS or MM:SS beneath the turquoise Playtime Reward title."""
    import cv2
    import numpy as np

    matched, seconds = read_blue_layout(frame, ocr)
    if matched:
        return seconds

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


INACTIVE_REWARD = "inactive"

# Binary outline signature cropped from the confirmed English PLAYER INACTIVE
# HUD (no player name, account or surrounding game image). Scale to the grey band.
_INACTIVE_BANNER_MASK = "eNrtlksOwjAMRMf3vzQCNWRmbKelFMECL0hJGvv5qwJ/OS0xZHuS3XnaiCuZaviNtYpG5/0aaYdtx1hjPuulbaUrjyX4JohwGpjXhq0cNceJCAFmUlasPszNQWMqUGggZ0RlvMxW2kDL5pZOstHxVgH0j06oDjlR4zxplNfI1+eC9MslxzUyT2FsaNkis5Hxs2we244tUm60ZzTvGmN3iWONolu0QKtyE8UjviWbGrSagwSnZ8v5ibpjfcA4W6RZIzNg0WEps7lh8oRLtn0wM6TFKdVA6uM8+46yFRWIRo3llOuoKhubjYX/9Qz0VvgyWzRsPym4Du5yF4texPI7oSVYuIi9HZT+7bPhA2w4wvb/bn1DbqWEBSc="


def inactive_banner_matches(pixels, band_width):
    import base64
    import zlib
    import cv2
    import numpy as np

    if pixels.size == 0:
        return False
    lo, hi = pixels.min(axis=2), pixels.max(axis=2)
    image = ((hi.astype(np.int16) - lo <= 35) & (lo < 95)).astype(np.uint8)
    template = np.frombuffer(
        zlib.decompress(base64.b64decode(_INACTIVE_BANNER_MASK)), dtype=np.uint8
    ).reshape(20, 156)
    for factor in (0.90, 0.95, 1.0, 1.05, 1.10, 1.15):
        scale = band_width / 224 * factor
        w, h = max(1, round(156 * scale)), max(1, round(20 * scale))
        if w > image.shape[1] or h > image.shape[0]:
            continue
        resized = cv2.resize(template, (w, h), interpolation=cv2.INTER_NEAREST)
        if cv2.matchTemplate(image, resized, cv2.TM_CCOEFF_NORMED).max() >= 0.68:
            return True
    return False


def read_inactive_reward(frame, ocr):
    """Recognise only the explicit grey PLAYER INACTIVE reward panel.

    A stationary numeric timer alone is not sufficient. Require the grey title,
    positive numeric clock and separate PLAYER INACTIVE banner over that panel.
    """
    import cv2
    import numpy as np

    pixels = frame[:, :, :3]
    lo = pixels.min(axis=2)
    hi = pixels.max(axis=2)
    grey = ((hi.astype(np.int16) - lo <= 24) & (lo >= 75) & (hi <= 195)).astype(np.uint8) * 255
    strip = cv2.morphologyEx(
        grey, cv2.MORPH_OPEN, np.ones((1, max(35, round(frame.shape[1] * 0.11))), np.uint8)
    )
    boxes = cv2.connectedComponentsWithStats(strip)[2][1:]
    for x, y, w, h, _ in sorted(boxes, key=lambda box: box[2], reverse=True)[:20]:
        if w < 80 or not 0.008 * w <= h <= 0.13 * w:
            continue
        # Grey bands immediately above the title, below it, or spanning its
        # background can give slightly different origins at different scales.
        for offset in (0, -0.035, -0.075):
            top = y + round(offset * w)
            start = top - round(0.17 * w)
            bottom = top + round(0.32 * w)
            if start < 0 or bottom > len(frame):
                continue
            header = lo[
                top + round(0.008 * w) : top + round(0.115 * w),
                x + round(0.015 * w) : x + round(0.98 * w),
            ]
            clock = lo[top + round(0.115 * w) : bottom, x + round(0.14 * w) : x + round(0.78 * w)]
            banner = lo[start:top, x + round(0.07 * w) : x + round(0.97 * w)]
            if not header.size or not clock.size or not banner.size or (clock < 75).mean() < 0.50:
                continue
            # Skip non-grey bands before spending time on OCR.
            if grey[top : top + round(0.10 * w), x : x + w].mean() < 80:
                continue

            # The title is black on grey, the countdown and banner white on dark.
            def recognize(part, threshold, invert, alphabet):
                enlarged = cv2.resize(part, None, fx=2.5, fy=2.5, interpolation=cv2.INTER_CUBIC)
                mode = cv2.THRESH_BINARY_INV if invert else cv2.THRESH_BINARY
                binary = cv2.threshold(enlarged, threshold, 255, mode)[1]
                binary = cv2.copyMakeBorder(binary, 6, 6, 8, 8, cv2.BORDER_CONSTANT, value=255)
                return _text(ocr, binary, alphabet)

            title = recognize(header, 70, False, "ABCDEFGHIJKLMNOPQRSTUVWXYZ")
            if title not in ("PLAYTIMEREWARD", "PLAVTIMEREWARD"):
                continue
            inactive = recognize(banner, 155, True, "ABCDEFGHIJKLMNOPQRSTUVWXYZ")
            if inactive != "PLAYERINACTIVE" and not inactive_banner_matches(
                pixels[start:top, x + round(0.07 * w) : x + round(0.97 * w)], w
            ):
                continue
            digits = recognize(clock, 140, True, "0123456789:CLAIM")
            match = re.fullmatch(r"([0-9]{1,2}):([0-5][0-9])", digits)
            if match and int(match[1]) * 60 + int(match[2]) > 0:
                return INACTIVE_REWARD
    return None


class Countdown:
    """Require a real downward tick and expire stale or stationary readings."""

    def __init__(self):
        self.previous = None
        self.last_seen = self.last_tick = float("-inf")

    def observe(self, seconds, now):
        gap = now - self.last_seen
        if not seconds or self.previous is None or self.previous <= 0 or not 0 < gap <= 2.5:
            self.last_tick = float("-inf")
        elif seconds != self.previous:
            # OCR and capture can skip a second when the game is busy. Accept
            # only a plausible elapsed-time decrease, not arbitrary OCR jumps.
            drop = self.previous - seconds
            self.last_tick = now if 1 <= drop <= 3 and abs(drop - gap) <= 1.0 else float("-inf")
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
        self.inactive_at = float("-inf")
        self.inactive_confirmed = False
        self.last_inactive_rearm = float("-inf")
        self.log = None
        self.last_logged_mode = None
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
        if self.log:
            self.log.info("playtime_nudge mode=%s interval=%.1f", self.last_logged_mode, interval)
        return True

    def record_sample(self, timer, seconds, captured, finished):
        # Use the capture time for elapsed ticks, but allow a fresh affirmative
        # OCR result to reach the input loop even if recognition took >400 ms.
        # Never prolong an old frame or an inactive, missing, or Claim panel.
        if seconds == INACTIVE_REWARD:
            timer.observe(None, captured)
            confirmed = 0 < captured - self.inactive_at <= 2.5
            self.inactive_at = captured
            if confirmed and 0 <= finished - captured <= 1.0:
                if not self.inactive_confirmed and finished - self.last_inactive_rearm >= 15.0:
                    # Wake a newly inactive player promptly, even if the normal
                    # nudge cooldown has not yet elapsed; never keep rearming it.
                    self.resume_at = min(self.resume_at, finished)
                    self.last_inactive_rearm = finished
                self.inactive_confirmed = True
                self.valid_until = min(finished + 0.55, captured + 1.5)
            else:
                self.valid_until = 0.0
            return
        self.inactive_at = float("-inf")
        self.inactive_confirmed = False
        active = timer.observe(seconds, captured)
        if active and 0 <= finished - captured <= 1.0:
            self.valid_until = min(finished + 0.55, captured + 1.5, timer.last_tick + 1.25)
        else:
            self.valid_until = 0.0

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

        from .droid_alert import watch_logger

        self.log = watch_logger()
        self.log.info("playtime_observer_start")
        visibility = FortniteVisibility(self.identify)
        window = None
        timer = Countdown()
        with (
            MSS() as screen,
            PyTessBaseAPI(path=str(asset_path("tessdata")), psm=PSM.SINGLE_LINE) as ocr,
        ):
            while not self.stopped.is_set():
                # Watch continuously for the entire Auto Scrap session.
                # In particular, rewards may reset or first appear at midnight.
                # The input cooldown belongs in due(), not in screen sampling.
                if not window or not self.identify(window):
                    window = find_game_window(self.identify)
                    timer = Countdown()
                bounds = client_area(window) if window else None
                region = reward_region(bounds) if bounds else None
                now = time.monotonic()
                seconds = None
                if region and visibility.area_clear(window, region):
                    frame = np.asarray(screen.grab(region))
                    seconds = read_reward(frame, ocr)
                    if seconds is None or (
                        timer.previous == seconds and now - timer.last_tick >= 1.25
                    ):
                        inactive = read_inactive_reward(frame, ocr)
                        if inactive is not None:
                            seconds = inactive
                finished = time.monotonic()
                self.record_sample(timer, seconds, now, finished)
                mode = (
                    "inactive"
                    if seconds == INACTIVE_REWARD
                    else "countdown"
                    if seconds is not None
                    else "unreadable_or_claim"
                )
                if mode != self.last_logged_mode:
                    self.last_logged_mode = mode
                    self.log.info("playtime_reward mode=%s", mode)
                self.stopped.wait(0.25 if seconds is not None else 0.45)
