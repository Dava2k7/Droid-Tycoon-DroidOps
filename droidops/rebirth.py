"""Track the fixed READY! lettering independently of the rotating badge."""

from functools import lru_cache
import pkgutil
import time


@lru_cache(maxsize=1)
def template():
    import cv2
    import numpy as np

    raw = pkgutil.get_data("droidops", "ready.png")
    return cv2.imdecode(np.frombuffer(raw, np.uint8), 0)[23:81, 8:326]


def ready(frame, height):
    import cv2

    # Normalise the HUD to 1080p, allowing different HUD scales.
    mask = cv2.inRange(frame[:, :, :3], (0, 145, 0), (185, 255, 100))
    if cv2.countNonZero(mask) < 80:
        return False
    mask = cv2.resize(mask, None, fx=1080 / height, fy=1080 / height)
    for h in (29, 27, 31, 25, 33, 23, 35, 21, 37, 19, 40, 43, 46, 49):
        word = cv2.resize(template(), (round(h * 318 / 58), h), interpolation=cv2.INTER_AREA)
        if word.shape[1] > mask.shape[1] or h > mask.shape[0]:
            continue
        if cv2.minMaxLoc(cv2.matchTemplate(mask, word, cv2.TM_CCOEFF_NORMED))[1] >= 0.74:
            return True
    return False


class RebirthGate:
    def __init__(self):
        self.episode = 0
        self.last = self.clear_since = self.started = None
        self.pending = self.reminded = False

    def visible(self, stamp):
        return self.last is not None and 0 <= stamp - self.last < 1.5

    def observe(self, state, stamp):
        if state is not True:
            self.last = None
            # A missed reminder is never replayed later when the HUD returns.
            if self.started is not None and stamp - self.started >= 60:
                self.reminded = True
                self.pending = False
            if state is None:
                self.clear_since = None
            elif self.clear_since is None:
                self.clear_since = stamp
            elif stamp - self.clear_since >= 3 and self.started is not None:
                self.episode += 1
                self.started = None
                self.reminded = self.pending = False
            return False
        self.clear_since = None
        self.last = stamp
        if self.pending or self.reminded:
            return False
        if self.started is None or stamp - self.started >= 60:
            self.pending = True
            return True
        return False

    def claim(self, episode, now):
        if self.episode != episode or not self.pending:
            return False
        self.pending = False
        if not self.visible(now):
            return False
        if self.started is None:
            self.started = now
        else:
            self.reminded = True
        return True


def monitor(stop, publish):
    import numpy as np
    from mss import MSS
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

    window = None
    with MSS() as screen:
        while not stop.is_set():
            bounds = bounds_of(window)
            if not bounds:
                window = find_game_window(bounds_of)
                bounds = bounds_of(window)
            state = None
            status = "Fortnite not visible"
            stamp = time.monotonic()
            if bounds:
                l, t, r, b = bounds
                mid, height = (l + r) // 2, b - t
                dx = min(int(height * 0.19), (r - l) // 2)
                area = (mid - dx, t + int(height * 0.81), mid + dx, t + int(height * 0.94))
                y = t + int(height * 0.872)
                status = "Rebirth area covered"
                if all(
                    vis.window_at_centre((x, y, x + 1, y + 1)) == window
                    for x in (mid + int(height * f) for f in (-0.025, 0.03, 0.09))
                ):
                    state = ready(np.asarray(screen.grab(area)), height)
                    status = "READY! detected" if state else "Waiting for READY!"
            publish(state, stamp, status)
            stop.wait(0.45 if bounds else 1)
