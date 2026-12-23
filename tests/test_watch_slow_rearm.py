"""Regressions for long OCR passes and simultaneous droid counts."""

import pytest
from droidops.droid_alert import (
    DroidTracker,
    DroidMatch,
    UncertainMatchConfirmation,
    handle_scan_continuity,
    ocr_cooldown_seconds,
)
from droidops.droid_catalog import ALERT_CHOICES
from droidops.grouped_watch_audio import compose_group_alert, group_fragments
from droidops.resources import asset_path

VIEW = (1, 1, (0, 0, 800, 300))


@pytest.mark.parametrize("pair", ALERT_CHOICES)
def test_rearm_after_confirmed_replacement_across_slow_captures(pair):
    tracker = DroidTracker()
    uncertain = UncertainMatchConfirmation()
    visual = UncertainMatchConfirmation()
    original = DroidMatch(pair, (10, 20, 180, 40))
    other = next(p for p in ALERT_CHOICES if p != pair)
    replacement = DroidMatch(other, original.box)
    assert tracker.update([original], 1) == [original]
    handle_scan_continuity(tracker, uncertain, visual, (VIEW, 1), VIEW, 3)
    assert tracker.update([replacement], 3) == [replacement]
    handle_scan_continuity(tracker, uncertain, visual, (VIEW, 3), VIEW, 6)
    assert tracker.update([replacement], 6) == []
    handle_scan_continuity(tracker, uncertain, visual, (VIEW, 6), VIEW, 9)
    assert tracker.update([original], 9) == [original]
    assert tracker.update([original], 10) == []


def test_no_repeated_alert_from_slow_ocr_dropout_alone():
    tracker = DroidTracker()
    u, v = UncertainMatchConfirmation(), UncertainMatchConfirmation()
    original = DroidMatch("Kyber Mythic", (10, 20, 180, 40))
    assert tracker.update([original], 1) == [original]
    for previous, t in [(1, 4), (4, 8), (8, 12), (12, 60)]:
        handle_scan_continuity(tracker, u, v, (VIEW, previous), VIEW, t)
        assert tracker.update([], t) == []
    assert tracker.update([original], 61) == []


def test_visibility_gap_does_not_finalize_an_earlier_replacement():
    tracker = DroidTracker()
    u, v = UncertainMatchConfirmation(), UncertainMatchConfirmation()
    first, replaced = (DroidMatch(p, (10, 20, 180, 40)) for p in ("Kyber Mythic", "Stellar Rare"))
    tracker.update([first], 1)
    tracker.update([replaced], 2)
    hidden_view = (2, 1, VIEW[2])
    handle_scan_continuity(tracker, u, v, (VIEW, 2), hidden_view, 8)
    tracker.update([replaced], 8)
    assert tracker.update([first], 9) == []


def test_uncertain_two_frame_window_not_cut_short_by_ocr_timing():
    tracker = DroidTracker()
    u, v = UncertainMatchConfirmation(), UncertainMatchConfirmation()
    candidate = DroidMatch("Kyber Mythic", (10, 20, 180, 40))
    assert u.confirm([candidate], 1) == []
    handle_scan_continuity(tracker, u, v, (VIEW, 1), VIEW, 2.1)
    assert u.confirm([candidate], 2.1) == [candidate]
    handle_scan_continuity(tracker, u, v, (VIEW, 2.1), VIEW, 5)
    assert u.confirm([candidate], 5) == []


@pytest.mark.parametrize("elapsed", [0.2, 1.2, 2.5, 3.2])
def test_no_extra_sleep_when_fresh_frame_is_waiting(elapsed):
    assert ocr_cooldown_seconds(elapsed, True) == 0
    assert 0.03 <= ocr_cooldown_seconds(elapsed, False) <= 0.1


@pytest.mark.parametrize("n", [3, 4])
@pytest.mark.parametrize("pair", ALERT_CHOICES)
def test_three_and_four_same_droid_rows_count_once_each(n, pair):
    tracker = DroidTracker()
    rows = [DroidMatch(pair, (10, 20 + 30 * i, 180, 40 + 30 * i)) for i in range(n)]
    assert tracker.update(rows, 1) == rows
    assert tracker.update(rows, 2) == []
    counts = [
        "number_three" if n == 3 else "number_four",
        pair.lower().replace(" ", "_") + "_plural",
        "detected",
    ]
    assert group_fragments([row.pair for row in rows]) == counts
    blob = compose_group_alert([row.pair for row in rows], asset_path)
    assert blob[:4] == b"RIFF"
