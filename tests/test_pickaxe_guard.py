"""Synthetic hotbar shape and one-shot recovery regressions; no game or pad."""

from threading import Event, Lock
from types import SimpleNamespace
from unittest.mock import Mock, patch

import cv2
import numpy as np

from droidops.pickaxe_guard import (
    HotbarMatcher,
    HotbarReading,
    Layout,
    RecoveryLatch,
    hotbar_region,
)


def sample(selected, scale=1.0):
    # Generic card outlines matching the geometry of the visible hotbar.
    # No user image or item identity is embedded in the tests.
    frame = np.full((220, 800, 3), (58, 82, 106), np.uint8)
    for index in range(6):
        cx = 150 + index * round(79 * scale)
        cy = 125
        factor = scale * (1.24 if index == selected else 1.0)
        outline = np.array(
            [
                (cx + round((x + 4) * factor), cy + round(y * factor))
                if y < 0
                else (cx + round((x - 4) * factor), cy + round(y * factor))
                for x, y in [
                    (-30, -42),
                    (30, -42),
                    (33, -37),
                    (33, 37),
                    (29, 42),
                    (-29, 42),
                    (-33, 37),
                    (-33, -37),
                ]
            ],
            np.int32,
        )
        cv2.fillConvexPoly(frame, outline, (145, 153, 70) if index else (135, 135, 135))
        cv2.polylines(frame, [outline], True, (238, 236, 235), 2, cv2.LINE_AA)
    return frame


def test_hotbar_selected_slot_read_and_cached_transition():
    matcher = HotbarMatcher()
    first = matcher.observe(sample(0), 1150, 0)
    assert first is not None and first.slot == 0
    second = matcher.observe(sample(2), 1150, 0.4)
    assert second is not None and second.slot == 2
    assert matcher.observe(np.zeros((220, 800, 3), np.uint8), 1150, 0.8) is None


def test_hotbar_region_multimonitor():
    assert hotbar_region((-2047, 0, 0, 1150)) == (-819, 932, 0, 1150)


def test_recovery_one_shot_only_after_verified_initial_pickaxe_and_distinct_item():
    latch = RecoveryLatch()
    layout = Layout(1, 100, 100)

    def read(slot, now):
        latch.observe(HotbarReading(slot, layout, 0.95) if slot is not None else None, now)

    for now in (0, 0.4, 0.8):
        read(2, now)
    assert not latch.consume(0.9)  # never saw the pickaxe
    read(0, 1.2)
    read(0, 1.6)
    assert not latch.consume(1.7)
    read(2, 2.0)
    read(2, 2.4)
    assert not latch.consume(2.5)
    read(2, 2.8)
    assert not latch.consume(3.4)  # stale frame
    read(2, 3.2)
    assert latch.consume(3.3)
    assert not latch.consume(3.4)
    for now in (3.6, 4.0, 4.4):
        read(2, now)
    assert not latch.consume(4.5)  # no toggle spam if recovery failed
    read(0, 4.8)
    read(0, 5.2)
    read(2, 5.6)
    read(None, 6)
    read(2, 6.4)
    assert not latch.consume(6.5)
    read(2, 6.8)
    read(2, 7.2)
    assert latch.consume(7.3)
    latch.reset()
    for now in (8, 8.4, 8.8):
        read(2, now)
    assert not latch.consume(8.9)


def test_auto_scrap_sends_single_y_then_resumes_existing_pulse():
    from ui_support import load_view

    view = load_view()
    controller = SimpleNamespace(
        stop_event=Event(),
        pad_lock=Lock(),
        pad=Mock(),
        events=Mock(),
        press=Mock(),
        release=Mock(),
    )
    hits = []

    def pulse(control, duration, *, nudge):
        hits.append(control)
        if len(hits) >= 3:
            controller.stop_event.set()

    controller.pulse_once = pulse
    with patch.object(view, "RewardNudge") as reward, patch.object(view, "PickaxeGuard") as guard:
        reward.return_value.due.return_value = False
        guard.return_value.consume.side_effect = [False, True, False]
        view.Clicker.loop(controller, "Right Trigger", 0.001, 0.0005)
        guard.return_value.start.assert_called_once()
        guard.return_value.close.assert_called_once()
    controller.press.assert_called_once_with("Y")
    controller.release.assert_called_once_with("Y")
    assert hits == ["Right Trigger"] * 3
    controller.events.error.emit.assert_not_called()


def test_other_input_loop_never_starts_pickaxe_guard():
    from ui_support import load_view

    view = load_view()
    controller = SimpleNamespace(stop_event=Event(), pad_lock=Lock(), pad=Mock(), events=Mock())
    controller.pulse_once = Mock(side_effect=lambda *a, **k: controller.stop_event.set())
    with patch.object(view, "RewardNudge") as reward, patch.object(view, "PickaxeGuard") as guard:
        reward.return_value.due.return_value = False
        view.Clicker.loop(controller, "A", 0.001, 0.0005)
        guard.assert_not_called()
    controller.events.error.emit.assert_not_called()
