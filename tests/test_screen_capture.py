import logging
from types import SimpleNamespace

import numpy as np
import pytest

from droidops.screen_capture import NO_NEW_FRAME, CaptureFrame, ScreenCapture


class Camera:
    def __init__(self, results, events):
        self.results = iter(results)
        self.events = events

    def grab(self, **kwargs):
        assert kwargs["new_frame_only"] and kwargs["copy"]
        item = next(self.results)
        if isinstance(item, Exception):
            raise item
        return item

    def release(self):
        self.events.append("dxcam released")


def adapters(results, events, info="Device[0] Output[0]: Res:(3840, 2160) Rot:0 Primary:True"):
    class MSS:
        def __enter__(self):
            events.append("mss started")
            return self

        def grab(self, region):
            events.append(("mss grab", region))
            return "mss frame"

        def __exit__(self, *args):
            events.append("mss closed")

    def create(**kwargs):
        events.append(("dxcam started", kwargs["device_idx"], kwargs["output_idx"]))
        return Camera(results, events)

    dxcam = SimpleNamespace(output_info=lambda: info, create=create)
    return ScreenCapture(
        MSS, logging.getLogger("test"), platform="win32", dxcam_loader=lambda: dxcam
    )


def test_primary_capture_returns_valid_pixels_and_no_duplicate_frame():
    events = []
    frame = np.zeros((20, 30, 4), dtype=np.uint8)
    frame[0, 0] = [10, 20, 30, 255]
    with adapters([frame, None], events) as capture:
        first = capture.grab((2, 4, 32, 24))
        assert isinstance(first, CaptureFrame)
        assert first.size == (30, 20)
        assert first.raw[:4] == bytes([10, 20, 30, 255])
        assert first.raw is first.bgra
        assert capture.grab((2, 4, 32, 24)) is NO_NEW_FRAME
    assert events == [("dxcam started", 0, 0), "dxcam released"]


@pytest.mark.parametrize("region", [(-100, 0, -10, 50), (3800, 0, 4000, 60)])
def test_non_primary_and_spanning_regions_use_mss(region):
    events = []
    with adapters([], events) as capture:
        assert capture.grab(region) == "mss frame"
    assert events == ["mss started", ("mss grab", region), "mss closed"]


def test_failed_dxgi_capture_is_released_before_mss_uses_desktop():
    events = []
    region = (0, 0, 30, 20)
    with adapters([RuntimeError("DXGI_ERROR_ACCESS_LOST")], events) as capture:
        assert capture.grab(region) == "mss frame"
        assert capture.grab(region) == "mss frame"
    assert events == [
        ("dxcam started", 0, 0),
        "dxcam released",
        "mss started",
        ("mss grab", region),
        ("mss grab", region),
        "mss closed",
    ]


def test_initial_unavailable_frames_are_bounded():
    events = []
    with adapters([None] * 4, events) as capture:
        for _ in range(3):
            assert capture.grab((0, 0, 30, 20)) is NO_NEW_FRAME
        assert capture.grab((0, 0, 30, 20)) == "mss frame"
    assert events[1:3] == ["dxcam released", "mss started"]


def test_missing_package_uses_existing_mss():
    events = []
    capture = adapters([], events)

    def missing():
        raise ImportError("Not bundled")

    capture.dxcam_loader = missing
    with capture:
        assert capture.grab((0, 0, 30, 20)) == "mss frame"
    assert events[0] == "mss started"
