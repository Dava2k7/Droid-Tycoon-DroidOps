"""Regression tests for the Auto Scrap nudge. No controller or desktop is used."""

import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace
from threading import Event, Lock

from droidops.playtime_reward import Countdown, RewardNudge, reward_region


class RewardTests(unittest.TestCase):
    def test_lower_left_client_relative(self):
        self.assertEqual(reward_region((-2000, 60, 0, 1060)), (-2000, 720, -1660, 880))

    def test_start_claim_restart_disappear_and_return(self):
        timer = Countdown()
        readings = [15, 15, 14, 14, None, None, 900, 899, None, 898, 897]
        permitted = [timer.observe(v, i * 0.35) for i, v in enumerate(readings)]
        expected = [False, False, True, True, False, False, False, True, False, False, True]
        self.assertEqual(permitted, expected)

    def test_zero_ocr_jumps_stale_and_frozen(self):
        timer = Countdown()
        readings = [2, 1, 0, 40, 22, 21, 21, 21, 21]
        permitted = [timer.observe(v, i / 2) for i, v in enumerate(readings)]
        self.assertEqual(permitted, [False, True, False, False, False, True, True, True, False])
        self.assertFalse(timer.observe(20, 9.0))

    def test_interval_and_expiry(self):
        gate = RewardNudge(None)
        self.assertFalse(gate.due(1, 15))
        gate.valid_until = 1.40
        self.assertTrue(gate.due(1.1, 15))
        self.assertFalse(gate.due(1.2, 15))
        self.assertFalse(gate.due(16.1, 15))
        gate.valid_until = 17
        self.assertTrue(gate.due(16.2, 15))
        gate.close()
        gate.valid_until = 34
        self.assertFalse(gate.due(33, 15))

    def test_scrap_continues_through_nudge_changes(self):
        from ui_support import load_view

        view = load_view()
        enabled = [False, True, False, False, True, False]
        controller = SimpleNamespace(stop_event=Event(), pad_lock=Lock(), pad=Mock(), events=Mock())
        pulses = []

        def pulse(control, duration, *, nudge):
            pulses.append((control, duration, nudge))
            if len(pulses) == len(enabled):
                controller.stop_event.set()

        controller.pulse_once = pulse
        with (
            patch.object(view, "RewardNudge") as observer,
            patch.object(view, "PickaxeGuard") as guard,
        ):
            guard.return_value.startup_action.return_value = "ready"
            guard.return_value.consume.return_value = False
            observer.return_value.due.side_effect = enabled
            view.Clicker.loop(controller, "Right Trigger", 0.001, 0.0005)
            observer.return_value.close.assert_called_once()
        self.assertEqual(pulses, [("Right Trigger", 0.0005, allowed) for allowed in enabled])
        controller.pad.reset.assert_called_once()
        controller.events.error.emit.assert_not_called()
        controller.events.finished.emit.assert_called_once_with("Stopped")


if __name__ == "__main__":
    unittest.main()
