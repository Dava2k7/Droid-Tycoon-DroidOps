"""Read the green globe clock. Neither screen position nor mission icon is fixed."""

import re
import time


def candidates(frame):
    import cv2
    import numpy as np

    mask = cv2.inRange(frame[:, :, :3], (65, 135, 0), (250, 255, 120))
    # The green outline joins the globe. A thin outline can break when scaled,
    # so also look for the circular component alone.
    contours = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]
    for c in contours:
        x, y, w, h = cv2.boundingRect(c)
        if h < 20 or not (3.65 < w / h < 7 or 0.84 < w / h < 1.17):
            continue
        if x + 3 * h > frame.shape[1]:
            continue
        globe = mask[y : y + h, x : x + h]
        if not 0.36 < cv2.countNonZero(globe) / (h * h) < 0.76:
            continue
        panel = frame[y : y + h, x : x + round(3.2 * h), :3]
        if panel.shape[1] < 3 * h:
            continue
        norm = cv2.resize(
            panel, (round(panel.shape[1] * 100 / h), 100), interpolation=cv2.INTER_CUBIC
        )
        green = cv2.inRange(norm, (65, 135, 0), (250, 255, 120))
        # Dark globe grid lines and bright cells distinguish this from a solid badge.
        cells = cv2.connectedComponentsWithStats(green[:, :100])[2][1:]
        if sum(45 <= a <= 500 for _, _, _, _, a in cells) < 4:
            continue
        row = green[18:84, 110:315]
        if np.mean(norm[18:84, 110:300].max(axis=2) < 95) < 0.42:
            continue
        parts = cv2.connectedComponentsWithStats(row)[2][1:]
        dots = [
            (int(l), int(t))
            for l, t, b, d, a in parts
            if 5 <= b <= 20 and 4 <= d <= 16 and 22 <= a <= 200
        ]
        if not any(
            65 <= l <= 119 and abs(l - j) < 13 and 13 <= k - t <= 29
            for l, t in dots
            for j, k in dots
        ):
            continue
        yield (x, y, h), row


def read_clock(row, api):
    import cv2
    import numpy as np

    api.SetVariable("tessedit_char_whitelist", "0123456789:")
    votes = {}
    for skew in (0, 0.15, 0.25, 0.32):
        image = 255 - cv2.warpAffine(
            row, np.float32([[1, skew, 12 - skew * 33], [0, 1, 0]]), (230, 66)
        )
        api.SetImageBytes(image.tobytes(), 230, 66, 1, 230)
        text = api.GetUTF8Text().strip()
        if not re.fullmatch(r"[0-9]{2}:[0-5][0-9]", text) or api.MeanTextConf() < 55:
            continue
        votes[text] = votes.get(text, 0) + 1
        if votes[text] >= 2:
            return int(text[:2]) * 60 + int(text[3:])
    return None


class MissionGate:
    """Require a ticking clock, then alert once until a new countdown is confirmed."""

    def __init__(self):
        self.previous = self.fired_until = None
        self.confirmed = False

    def observe(self, seconds, stamp, threshold):
        if seconds is None:
            return False
        prev = self.previous
        if prev and stamp <= prev[1]:
            return False
        if prev and seconds == prev[0] and stamp - prev[1] < 2:
            return False
        self.previous = seconds, stamp
        self.confirmed = bool(
            prev
            and 0 < prev[0] - seconds <= 5
            and stamp - prev[1] <= 5
            and abs(prev[0] - seconds - (stamp - prev[1])) < 1.35
        )
        if not self.confirmed:
            return False
        end = stamp + seconds
        if self.fired_until is not None:
            if end <= self.fired_until + 6:
                return False
            self.fired_until = None
        if seconds <= threshold:
            self.fired_until = end
            return True
        return False


def monitor(stop, publish):
    import numpy as np
    from mss import MSS
    from tesserocr import PSM, PyTessBaseAPI
    from .resources import asset_path
    from .droid_alert import (
        FortniteVisibility,
        client_area,
        find_game_window,
        identify_fortnite_for_scan as identify,
    )
    from .credit_target import _game_bounds

    vis = FortniteVisibility(identify)

    def bounds_of(hwnd):
        return _game_bounds(hwnd, vis, identify, client_area)

    window = cached = None
    with (
        MSS() as screen,
        PyTessBaseAPI(path=str(asset_path("tessdata")), psm=PSM.SINGLE_LINE) as api,
    ):
        while not stop.is_set():
            bounds = bounds_of(window)
            if not bounds:
                window = find_game_window(bounds_of)
                bounds = bounds_of(window)
                cached = None
            result = None
            stamp = time.monotonic()
            status = "Fortnite not visible"
            if bounds:
                status = "Looking for the green mission timer"
                left, top, right, bottom = bounds
                region = (
                    cached
                    if cached
                    and left <= cached[0] < cached[2] <= right
                    and top <= cached[1] < cached[3] <= bottom
                    else bounds
                )
                frame = np.asarray(screen.grab(region))
                for (x, y, h), row in candidates(frame):
                    x += region[0]
                    y += region[1]
                    if any(
                        vis.window_at_centre((px, y + h // 2, px + 1, y + h // 2)) != window
                        for px in (x + h // 2, x + 3 * h // 2, x + 2 * h, x + 5 * h // 2)
                    ):
                        status = "Mission timer covered"
                        continue
                    result = read_clock(row, api)
                    if result is not None:
                        cached = (
                            max(left, x - h // 2),
                            max(top, y - h // 2),
                            min(right, x + 7 * h),
                            min(bottom, y + 2 * h),
                        )
                        break
                    status = "Mission digits unclear"
                if result is None:
                    cached = None
                del frame
            if not stop.is_set():
                publish(result, stamp, status)
            stop.wait(0.45 if cached else 0.85)
