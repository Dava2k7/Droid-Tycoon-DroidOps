"""Conservative screen-only hotbar recognition for a running Auto Scrap session.

No game memory, injected hook or screenshot retention. The detector reads the
visible six-slot outline and returns None for uncertain frames. Only the
existing Auto Scrap worker may use a fresh, confirmed recovery request.
"""

from dataclasses import dataclass
import logging
import math
import threading
import time


CANONICAL_HEIGHT = 1150
SLOT_STEP = 79


def hotbar_region(bounds):
    left, top, right, bottom = bounds
    w, h = right - left, bottom - top
    return left + round(w * 0.60), top + round(h * 0.81), right, bottom


def hotbar_probe_regions(bounds):
    """Prefer the inset lower-right HUD; retain the wider crop for layouts."""
    left, top, right, bottom = bounds
    w, h = right - left, bottom - top
    # Do not reject the hotbar merely because an unrelated window overlaps
    # a far edge of the wider capture. Both crops must still be visible.
    compact = (
        left + round(w * 0.66),
        top + round(h * 0.84),
        right - max(2, round(w * 0.01)),
        bottom - 2,
    )
    broad = hotbar_region(bounds)
    return (compact, broad) if compact[2] > compact[0] and compact[3] > compact[1] else (broad,)


@dataclass(frozen=True)
class Layout:
    scale: float
    x: int
    y: int


@dataclass(frozen=True)
class HotbarReading:
    slot: int
    layout: Layout
    quality: float


def _outline(scale, selected):
    import numpy as np

    factor = scale * (1.24 if selected else 1.0)
    points = []
    # Geometry of the rounded, slightly skewed card, not its item illustration
    # or rarity colour. Sample straight edges away from the rounded corners.
    for t in np.linspace(-1, 1, 15):
        points.extend(((4 + 25 * t, -42), (-4 + 25 * t, 42)))
    for t in np.linspace(-1, 1, 14):
        y = 33 * t
        points.extend(((-33 - y * 0.10, y), (33 - y * 0.10, y)))
    return np.array([(round(x * factor), round(y * factor)) for x, y in points])


def _proximity(frame, client_height):
    import cv2
    import numpy as np

    if frame is None or frame.ndim != 3 or min(frame.shape[:2]) < 40 or client_height <= 0:
        return None
    scale = CANONICAL_HEIGHT / client_height
    if abs(scale - 1) > 0.01:
        frame = cv2.resize(
            frame[:, :, :3],
            None,
            fx=scale,
            fy=scale,
            interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR,
        )
    else:
        frame = frame[:, :, :3]
    # Individual colour channel edges remain visible on gold, cyan and grey
    # slots even where their luminance is similar to the scenery.
    edges = np.maximum.reduce([cv2.Canny(frame[:, :, i], 35, 80) for i in range(3)])
    dist = cv2.distanceTransform(255 - edges, cv2.DIST_L2, 3)
    return np.exp(-((np.minimum(dist, 12.0) / 2.0) ** 2)).astype(np.float32)


def _qualified(normal, enlarged, slot, *, cached=False):
    values = normal.copy()
    values[slot] = enlarged[slot]
    # Require the whole grid, all six individual card outlines, and a unique
    # enlarged outline. An empty/cropped/covered HUD must never request input.
    margin = enlarged[slot] - normal[slot]
    competing = max(enlarged[i] - normal[i] for i in range(6) if i != slot)
    mean = float(sum(values) / 6)
    if min(values) >= 0.72 and mean >= 0.82 and margin >= 0.35 and competing <= 0.12:
        return mean
    # Once a complete, strongly verified lattice has been found, tolerate an
    # interrupted outline on ONE unselected card (animation/contrast). Require
    # a strong, unique selected card and five of six credible card outlines.
    # Never use this relaxed path to discover a previously unseen hotbar.
    if (
        cached
        and enlarged[slot] >= 0.80
        and margin >= 0.35
        and competing <= 0.10
        and min(values) >= 0.35
        and mean >= 0.76
        and sum(float(v) >= 0.71 for v in values) >= 5
    ):
        return mean
    return None


def _sample_layout(proximity, layout):
    import numpy as np

    h, w = proximity.shape
    step = round(SLOT_STEP * layout.scale)
    result = []
    for selected in (False, True):
        pts = _outline(layout.scale, selected)
        ys = layout.y + pts[:, 1]
        xs = layout.x + np.arange(6)[:, None] * step + pts[:, 0]
        if ys.min() < 0 or ys.max() >= h or xs.min() < 0 or xs.max() >= w:
            return None
        result.append(proximity[ys[None, :], xs].mean(axis=1))
    return result


def _read_cached(proximity, layout):
    candidates = []
    for dy in (-4, -2, 0, 2, 4):
        for dx in (-4, -2, 0, 2, 4):
            candidate = Layout(layout.scale, layout.x + dx, layout.y + dy)
            values = _sample_layout(proximity, candidate)
            if values is None:
                continue
            normal, enlarged = values
            for slot in range(6):
                score = _qualified(normal, enlarged, slot, cached=True)
                if score is not None:
                    candidates.append(HotbarReading(slot, candidate, score))
    if not candidates:
        return None
    candidates.sort(key=lambda item: item.quality, reverse=True)
    best = candidates[0]
    if any(c.slot != best.slot and c.quality > best.quality - 0.12 for c in candidates):
        return None
    return best


def _find_layout(proximity):
    import cv2
    import numpy as np

    h, w = proximity.shape
    candidates = []
    # Multiple UI scales and aspect ratios. Do the expensive search only
    # before locking a visible geometry or after a genuine layout change.
    for scale in np.arange(0.55, 1.56, 0.05):
        step = round(SLOT_STEP * scale)
        lo = round(46 * scale)
        hi = w - 5 * step - lo
        edge = round(54 * scale)
        if hi <= lo or h < 2 * edge + 1:
            continue
        maps = []
        for selected in (False, True):
            pts = _outline(scale, selected)
            size = int(np.abs(pts).max()) * 2 + 3
            kernel = np.zeros((size, size), np.float32)
            center = size // 2
            kernel[center + pts[:, 1], center + pts[:, 0]] = 1
            kernel /= kernel.sum()
            maps.append(cv2.filter2D(proximity, -1, kernel, borderType=cv2.BORDER_CONSTANT))
        normal = np.stack([maps[0][:, lo + i * step : hi + i * step] for i in range(6)])
        large = np.stack([maps[1][:, lo + i * step : hi + i * step] for i in range(6)])
        margins = large - normal
        for slot in range(6):
            values = normal.copy()
            values[slot] = large[slot]
            mean = values.mean(axis=0)
            low = values.min(axis=0)
            other_margin = np.max(np.delete(margins, slot, axis=0), axis=0)
            valid = (
                (mean >= 0.82) & (low >= 0.72) & (margins[slot] >= 0.35) & (other_margin <= 0.12)
            )
            rank = np.where(valid, mean, -1.0)
            rank[:edge, :] = -1
            rank[h - edge :, :] = -1
            y, x = np.unravel_index(np.argmax(rank), rank.shape)
            if rank[y, x] >= 0:
                candidates.append(
                    HotbarReading(
                        slot, Layout(float(scale), int(lo + x), int(y)), float(rank[y, x])
                    )
                )
    if not candidates:
        return None
    candidates.sort(key=lambda item: item.quality, reverse=True)
    best = candidates[0]
    if any(c.slot != best.slot and c.quality > best.quality - 0.12 for c in candidates):
        return None
    return best


class HotbarMatcher:
    def __init__(self):
        self.layout = None
        self.next_search = 0.0

    def observe(self, frame, client_height, now):
        proximity = _proximity(frame, client_height)
        if proximity is None:
            return None
        if self.layout is not None:
            result = _read_cached(proximity, self.layout)
            if result is not None:
                self.layout = result.layout
                return result
        if now < self.next_search:
            return None
        self.next_search = now + 1.25
        result = _find_layout(proximity)
        if result is not None:
            self.layout = result.layout
        return result


class RecoveryLatch:
    """One recovery per positively observed transition away from the pickaxe."""

    def __init__(self):
        self.lock = threading.Lock()
        self.armed = False
        self.startup_attempted = False
        self.slot = None
        self.count = 0
        self.seen = float("-inf")

    def reset(self):
        with self.lock:
            self.armed = False
            self.slot = None
            self.count = 0
            self.seen = float("-inf")

    def observe(self, reading, now):
        with self.lock:
            slot = reading.slot if reading is not None else None
            if slot is None or slot != self.slot or now - self.seen > 1.6:
                self.count = 0
            self.slot = slot
            self.seen = now
            if slot is not None:
                self.count += 1
                if slot == 0 and self.count >= 2:
                    self.armed = True

    def startup_action(self, now):
        """Offer one fresh-evidence initial correction, including after startup."""
        with self.lock:
            if self.slot is None or not math.isfinite(self.seen) or now - self.seen > 0.55:
                return "waiting"
            if self.slot == 0 and self.count >= 2:
                self.startup_attempted = True
                return "ready"
            if self.slot != 0 and self.count >= 3 and not self.startup_attempted:
                self.startup_attempted = True
                self.armed = False
                self.count = 0
                return "recover"
            return "waiting"

    def consume(self, now):
        with self.lock:
            if (
                not self.armed
                or self.slot is None
                or self.slot == 0
                or self.count < 3
                or not math.isfinite(self.seen)
                or now - self.seen > 0.55
            ):
                return False
            # No repeat if the controller mapping is different or the toggle
            # didn't work. Re-arm only after seeing the pickaxe selected again.
            self.armed = False
            self.count = 0
            return True


class PickaxeGuard:
    """Local observer; the owning Auto Scrap worker is responsible for input."""

    def __init__(self, identify):
        self.identify = identify
        self.stopped = threading.Event()
        self.latch = RecoveryLatch()
        self.worker = threading.Thread(target=self._watch, daemon=True, name="PickaxeGuard")

    def start(self):
        try:
            self.worker.start()
        except RuntimeError:
            pass

    def startup_action(self, now):
        if self.stopped.is_set():
            return "waiting"
        return self.latch.startup_action(now)

    def consume(self, now):
        return not self.stopped.is_set() and self.latch.consume(now)

    def close(self):
        self.stopped.set()
        if self.worker.is_alive():
            self.worker.join(timeout=0.5)

    def _watch(self):
        while not self.stopped.is_set():
            try:
                self._sample()
            except Exception:
                self.latch.observe(None, time.monotonic())
                logging.getLogger(__name__).warning("Pickaxe HUD not available", exc_info=True)
                self.stopped.wait(3.0)

    def _sample(self):
        import numpy as np
        from mss import MSS
        from .droid_alert import FortniteVisibility, client_area, find_game_window

        visibility = FortniteVisibility(self.identify)
        window = None
        last_bounds = None
        matchers = {}
        preferred = None
        with MSS() as screen:
            while not self.stopped.is_set():
                if not window or not self.identify(window):
                    window = find_game_window(self.identify)
                bounds = client_area(window) if window else None
                if bounds != last_bounds:
                    matchers = (
                        {r: HotbarMatcher() for r in hotbar_probe_regions(bounds)} if bounds else {}
                    )
                    preferred = None
                    self.latch.reset()
                    last_bounds = bounds
                now = time.monotonic()
                result = None
                if bounds:
                    regions = list(matchers)
                    if preferred in matchers:
                        regions.remove(preferred)
                        regions.insert(0, preferred)
                    for region in regions:
                        if self.stopped.is_set():
                            break
                        if not visibility.area_clear(window, region):
                            continue
                        # Fresh screenshot time, not the earlier visibility scan.
                        now = time.monotonic()
                        frame = np.asarray(screen.grab(region))
                        result = matchers[region].observe(frame, bounds[3] - bounds[1], now)
                        if result is not None:
                            preferred = region
                            break
                self.latch.observe(result, now)
                self.stopped.wait(0.38 if result is not None else 0.65)
