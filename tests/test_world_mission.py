import unittest
from droidops.world_mission import MissionGate


class MissionTests(unittest.TestCase):
    def alerts(self, sequence, threshold=60):
        gate = MissionGate()
        return [i for i, s in enumerate(sequence) if gate.observe(s, i, threshold)]

    def test_once_and_rearm(self):
        self.assertEqual(self.alerts([61, 60, 59, None, 57, 56, 65, 64, 63, 62, 61, 60]), [1, 11])

    def test_frozen(self):
        self.assertEqual(self.alerts([50, None, 50, 50, 50, 50]), [])

    def test_late(self):
        self.assertEqual(self.alerts([52, 51, 50]), [1])

    def test_zero(self):
        self.assertEqual(self.alerts([2, 1, 0, 0], 0), [2])

    def test_implausible(self):
        self.assertEqual(self.alerts([920, 10, 918, 917]), [])


def test_background_window_remains_selected_when_another_app_has_focus():
    from droidops.world_mission import select_mission_window

    game_bounds = (-1920, 0, 0, 1080)

    def bounds_of(hwnd):
        return game_bounds if hwnd == 100 else None

    assert select_mission_window(None, bounds_of, lambda test: 100, 999) == (100, game_bounds)
    assert select_mission_window(100, bounds_of, lambda test: None, 999) == (100, game_bounds)
    assert select_mission_window(100, bounds_of, lambda test: None, 100) == (100, game_bounds)


def test_visible_timer_read_on_non_foreground_screen_and_dimming():
    from unittest.mock import Mock, patch
    import numpy as np
    from droidops.world_mission import visible_clock

    region = (-1920, 0, -1820, 100)
    screen = Mock()
    screen.grab.return_value = np.full((100, 100, 4), 100, np.uint8)
    visibility = Mock()
    visibility.window_at_centre.return_value = 100
    row = np.zeros((66, 205), np.uint8)

    def candidates(frame):
        # A dim HUD becomes recognisable after the brightness retry.
        return [((10, 10, 20), row)] if frame[0, 0, 0] >= 135 else []

    with (
        patch("droidops.world_mission.candidates", side_effect=candidates),
        patch("droidops.world_mission.read_clock", return_value=55) as read,
    ):
        value, position, status = visible_clock(screen, 100, region, visibility, Mock())
    assert value == 55 and position == (-1910, 10, 20)
    read.assert_called_once()
    screen.grab.assert_called_once_with(region)


def test_covered_clock_cannot_trigger_even_if_digits_are_recognisable():
    from unittest.mock import Mock, patch
    import numpy as np
    from droidops.world_mission import visible_clock

    screen = Mock()
    screen.grab.return_value = np.zeros((100, 100, 4), np.uint8)
    visibility = Mock()
    visibility.window_at_centre.return_value = 999
    row = np.zeros((66, 205), np.uint8)

    with (
        patch("droidops.world_mission.candidates", return_value=[((10, 10, 20), row)]),
        patch("droidops.world_mission.read_clock", return_value=55) as read,
    ):
        assert visible_clock(screen, 100, (0, 0, 100, 100), visibility, Mock()) == (
            None,
            None,
            "Mission timer covered",
        )
        read.assert_not_called()


def test_capture_failure_during_alt_tab_is_retryable():
    from unittest.mock import Mock
    from mss.exception import ScreenShotError
    from droidops.world_mission import visible_clock

    screen = Mock()
    screen.grab.side_effect = ScreenShotError("Temporary display change")
    value, position, status = visible_clock(screen, 100, (0, 0, 100, 100), Mock(), Mock())
    assert value is None and position is None
    assert status == "Capture temporarily unavailable; retrying"
    assert not status.startswith("Capture unavailable")  # TimerMenu stops only for fatal errors
