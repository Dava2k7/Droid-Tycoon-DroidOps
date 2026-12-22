"""Exercise the real capture loop with a controlled desktop API boundary."""

from types import SimpleNamespace
import threading

import pytest

from droidops import droid_alert as scanner
from droidops.screen_capture import ScreenCapture


@pytest.fixture(autouse=True)
def isolate_desktop_capture(monkeypatch):
    # These loop tests use fake frames, not the host's graphics hardware.
    # Keep DXGI off here even on Windows; test_screen_capture covers DXcam
    # separately with explicit fake camera and fallback implementations.
    monkeypatch.setattr(
        scanner, "ScreenCapture", lambda mss, log: ScreenCapture(mss, log, platform="test")
    )


@pytest.mark.parametrize(
    "region,bounds,expected",
    [
        ((2500, 700, 3550, 850), (1920, 0, 3840, 1080), (2452, 652, 3598, 898)),
        ((-3500, -600, -2300, -450), (-3840, -1080, -1920, 0), (-3548, -648, -2252, -402)),
        ((0, 0, 1500, 1000), (0, 0, 1920, 1080), (0, 0, 1500, 1000)),
    ],
)
def test_capture_accepts_offset_crops_and_keeps_padding_within_budget(
    monkeypatch, region, bounds, expected
):
    cancelled, finished = threading.Event(), threading.Event()
    grabs, published = [], []
    frame = object()

    class Desktop:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def grab(self, area):
            grabs.append(area)
            return frame

    visibility = SimpleNamespace(visible_window=lambda area: 41, area_clear=lambda *a: True)
    monkeypatch.setattr(scanner, "MSS", Desktop)
    monkeypatch.setattr(scanner, "FortniteVisibility", lambda identify: visibility)
    monkeypatch.setattr(scanner, "client_area", lambda hwnd: bounds)
    worker = SimpleNamespace(
        is_fortnite_window=lambda hwnd: True,
        visibility_changed=SimpleNamespace(emit=lambda *a: None),
    )

    def publish(item):
        published.append(item)
        cancelled.set()
        finished.set()

    scanner.DroidAlert.capture_frames(worker, region, cancelled, finished, publish)
    assert grabs == [expected]
    assert published[0][1][2] == expected
    assert published[0][2] is frame


def test_invalid_crop_reports_error_without_capturing(monkeypatch):
    grabs, published = [], []

    class Desktop:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def grab(self, area):
            grabs.append(area)

    monkeypatch.setattr(scanner, "MSS", Desktop)
    monkeypatch.setattr(
        scanner,
        "FortniteVisibility",
        lambda identify: SimpleNamespace(visible_window=lambda area: 41),
    )
    worker = SimpleNamespace(is_fortnite_window=lambda hwnd: True)
    scanner.DroidAlert.capture_frames(
        worker, (5000, 5000, 9000, 9000), threading.Event(), threading.Event(), published.append
    )
    assert grabs == []
    assert len(published) == 1
    assert isinstance(published[0], ValueError)
    assert "too large" in str(published[0])


def test_capture_paces_large_crops_and_backlogged_ocr():
    small = (0, 0, 800, 200)
    large = (0, 818, 1327, 1706)
    assert scanner.capture_wait_seconds(small, False, 0.01) == pytest.approx(0.115)
    assert scanner.capture_wait_seconds(large, False, 0.01) == pytest.approx(0.29)
    assert scanner.capture_wait_seconds(large, True, 0.01) == pytest.approx(0.39)
    assert scanner.capture_wait_seconds(large, True, 0.7) == 1.0


@pytest.mark.parametrize("persistent", [False, True])
def test_bitblt_failure_recreates_capture_and_backs_off(monkeypatch, persistent):
    cancelled, finished = threading.Event(), threading.Event()
    attempts, closed, waits, published, visibility_states = [], [], [], [], []
    frame = object()

    class Desktop:
        def __enter__(self):
            attempts.append(self)
            return self

        def __exit__(self, *args):
            closed.append(self)

        def grab(self, area):
            if persistent or len(attempts) == 1:
                raise scanner.ScreenShotError("Windows graphics function failed: BitBlt")
            return frame

    def publish(item):
        published.append(item)
        if isinstance(item, tuple):
            cancelled.set()

    monkeypatch.setattr(scanner, "MSS", Desktop)
    monkeypatch.setattr(
        scanner,
        "FortniteVisibility",
        lambda identify: SimpleNamespace(
            visible_window=lambda area: 41, area_clear=lambda *a: True
        ),
    )
    monkeypatch.setattr(scanner, "client_area", lambda hwnd: (0, 0, 1920, 1080))
    monkeypatch.setattr(scanner, "capture_wait", lambda c, f, delay: waits.append(delay))
    worker = SimpleNamespace(
        is_fortnite_window=lambda hwnd: True,
        visibility_changed=SimpleNamespace(emit=lambda c, v: visibility_states.append(v)),
    )
    scanner.DroidAlert.capture_frames(worker, (20, 20, 800, 200), cancelled, finished, publish)
    assert attempts == closed
    if persistent:
        assert len(attempts) == 4
        assert waits == [1.0, 2.0, 4.0]
        assert published[:-1] == [None] * 4
        assert isinstance(published[-1], scanner.ScreenShotError)
        assert visibility_states == [False]
    else:
        assert len(attempts) == 2
        assert waits[0] == 1.0
        assert published[0] is None
        assert published[-1][2] is frame
        assert visibility_states == [False, True]


def test_intermittent_capture_failure_cannot_retry_forever(monkeypatch):
    cancelled, finished = threading.Event(), threading.Event()
    waits, published, contexts = [], [], []

    class Desktop:
        def __enter__(self):
            contexts.append(self)
            self.first = True
            return self

        def __exit__(self, *args):
            pass

        def grab(self, area):
            if self.first:
                self.first = False
                return object()
            raise scanner.ScreenShotError("BitBlt")

    monkeypatch.setattr(scanner, "MSS", Desktop)
    monkeypatch.setattr(
        scanner,
        "FortniteVisibility",
        lambda identify: SimpleNamespace(
            visible_window=lambda area: 41, area_clear=lambda *a: True
        ),
    )
    monkeypatch.setattr(scanner, "client_area", lambda hwnd: (0, 0, 1920, 1080))
    monkeypatch.setattr(scanner, "capture_wait", lambda c, f, delay: waits.append(delay))
    worker = SimpleNamespace(
        is_fortnite_window=lambda hwnd: True,
        visibility_changed=SimpleNamespace(emit=lambda *a: None),
    )
    scanner.DroidAlert.capture_frames(
        worker, (20, 20, 800, 200), cancelled, finished, published.append
    )
    assert len(contexts) == 4
    assert [w for w in waits if w >= 1.0] == [1.0, 2.0, 4.0]
    assert isinstance(published[-1], scanner.ScreenShotError)


def test_unchanged_dxgi_frame_does_not_pause_or_publish_duplicate(monkeypatch):
    cancelled, finished = threading.Event(), threading.Event()
    frame = object()
    emitted, published = [], []
    samples = iter([scanner.NO_NEW_FRAME, frame])

    class Desktop:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def grab(self, area):
            return next(samples)

    monkeypatch.setattr(scanner, "ScreenCapture", lambda *args: Desktop())
    monkeypatch.setattr(
        scanner,
        "FortniteVisibility",
        lambda identify: SimpleNamespace(
            visible_window=lambda area: 41, area_clear=lambda *a: True
        ),
    )
    monkeypatch.setattr(scanner, "client_area", lambda hwnd: (0, 0, 1920, 1080))
    monkeypatch.setattr(scanner, "capture_wait", lambda *a: None)
    worker = SimpleNamespace(
        is_fortnite_window=lambda hwnd: True,
        visibility_changed=SimpleNamespace(emit=lambda _, state: emitted.append(state)),
    )

    def publish(item):
        published.append(item)
        cancelled.set()

    scanner.DroidAlert.capture_frames(worker, (20, 20, 800, 200), cancelled, finished, publish)
    assert emitted == [True]
    assert len(published) == 1 and published[0][2] is frame
