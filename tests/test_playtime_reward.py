"""Regression tests for the Auto Scrap nudge. No controller or desktop is used."""

import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace
from threading import Event, Lock

from droidops.playtime_reward import (
    Countdown,
    RewardNudge,
    reward_region,
    INACTIVE_REWARD,
    read_inactive_reward,
)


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

    def test_slow_capture_skipped_ticks_and_mid_session_return(self):
        timer, gate = Countdown(), RewardNudge(None)
        gate.record_sample(timer, None, 0.0, 0.1)
        self.assertFalse(gate.due(0.2, 15))
        # Reward appears long after Auto Scrap starts (e.g. midnight).
        gate.record_sample(timer, 900, 3600.0, 3600.55)
        self.assertFalse(gate.due(3600.6, 15))
        gate.record_sample(timer, 898, 3602.0, 3602.65)
        self.assertTrue(gate.due(3602.7, 15))
        # Claim/invisible panel immediately revokes permission.
        gate.record_sample(timer, None, 3603.0, 3603.2)
        self.assertFalse(gate.due(3603.25, 15))
        # Recognition resumes during the same session, without restart.
        gate.record_sample(timer, 600, 3620.0, 3620.5)
        gate.record_sample(timer, 599, 3621.1, 3621.6)
        self.assertTrue(gate.due(3621.7, 15))

    def test_no_permission_from_expired_capture_or_unrealistic_drop(self):
        timer, gate = Countdown(), RewardNudge(None)
        gate.record_sample(timer, 100, 1.0, 1.1)
        gate.record_sample(timer, 90, 1.4, 1.5)
        self.assertFalse(gate.due(1.55, 15))
        gate.record_sample(timer, 89, 2.4, 3.6)
        self.assertFalse(gate.due(3.65, 15))
        gate.record_sample(timer, 89, 4.0, 4.3)
        self.assertFalse(gate.due(4.35, 15))

    def test_explicit_inactive_recovers_mid_cooldown_but_never_claim(self):
        timer, gate = Countdown(), RewardNudge(None)
        gate.record_sample(timer, 200, 0.5, 0.7)
        gate.record_sample(timer, 199, 1.5, 1.7)
        self.assertTrue(gate.due(1.8, 15))
        gate.record_sample(timer, INACTIVE_REWARD, 5, 5.2)
        self.assertFalse(gate.due(5.3, 15))
        gate.record_sample(timer, INACTIVE_REWARD, 5.5, 5.7)
        self.assertTrue(gate.due(5.8, 15))
        gate.record_sample(timer, INACTIVE_REWARD, 6, 6.2)
        self.assertFalse(gate.due(6.3, 15))
        gate.record_sample(timer, None, 7, 7.2)
        self.assertFalse(gate.due(7.3, 15))
        gate.record_sample(timer, INACTIVE_REWARD, 8, 8.2)
        gate.record_sample(timer, INACTIVE_REWARD, 8.5, 8.7)
        self.assertFalse(gate.due(8.8, 15))
        gate.record_sample(timer, INACTIVE_REWARD, 21, 21.2)
        gate.record_sample(timer, INACTIVE_REWARD, 21.5, 21.7)
        self.assertTrue(gate.due(21.8, 15))

    def test_inactive_panel_requires_title_banner_and_positive_clock(self):
        import cv2
        import numpy as np

        # Geometry from the supplied inactive-reward panel; no game inputs.
        frame = np.full((181, 474, 3), (220, 145, 25), dtype=np.uint8)
        frame[58:93, 135:454] = 135
        frame[93:155, 135:454] = 15
        # Leave black lettering in the grey title so the panel is not one
        # unrealistically tall uninterrupted strip.
        cv2.putText(
            frame, "PLAYTIME REWARD", (145, 85), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (0, 0, 0), 2
        )
        with patch(
            "droidops.playtime_reward._text",
            side_effect=lambda _, __, alphabet: (
                "PLAYTIMEREWARD" if alphabet.startswith("ABC") else "05:34"
            ),
        ):
            self.assertIsNone(read_inactive_reward(frame, Mock()))
        answers = iter(["PLAYTIMEREWARD", "PLAYERINACTIVE", "05:34"])
        with patch("droidops.playtime_reward._text", side_effect=lambda *args: next(answers, "")):
            self.assertEqual(read_inactive_reward(frame, Mock()), INACTIVE_REWARD)
        answers = iter(["PLAYTIMEREWARD", "PLAYERINACTIVE", "CLAIM"])
        with patch("droidops.playtime_reward._text", side_effect=lambda *args: next(answers, "")):
            self.assertIsNone(read_inactive_reward(frame, Mock()))

    def test_inactive_panel_real_ocr_with_scaled_fixture(self):
        import cv2
        import numpy as np
        from tesserocr import PyTessBaseAPI, PSM
        from droidops.resources import asset_path

        frame = np.full((181, 474, 3), (220, 145, 25), np.uint8)
        frame[58:93, 135:454] = 135
        frame[93:155, 135:454] = 15
        cv2.putText(
            frame,
            "PLAYTIME REWARD",
            (147, 85),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.82,
            (0, 0, 0),
            2,
            cv2.LINE_AA,
        )
        cv2.putText(
            frame,
            "PLAYER INACTIVE",
            (180, 43),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (0, 0, 0),
            5,
            cv2.LINE_AA,
        )
        cv2.putText(
            frame,
            "PLAYER INACTIVE",
            (180, 43),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (240, 240, 240),
            2,
            cv2.LINE_AA,
        )
        cv2.putText(
            frame,
            "05:34",
            (208, 134),
            cv2.FONT_HERSHEY_SIMPLEX,
            1.25,
            (255, 255, 255),
            3,
            cv2.LINE_AA,
        )
        with PyTessBaseAPI(path=str(asset_path("tessdata")), psm=PSM.SINGLE_LINE) as ocr:
            for scale in (0.75, 1, 1.5):
                scaled = cv2.resize(frame, None, fx=scale, fy=scale, interpolation=cv2.INTER_LINEAR)
                self.assertEqual(
                    read_inactive_reward(scaled, ocr), INACTIVE_REWARD, f"scale={scale}"
                )
            no_banner = frame.copy()
            no_banner[:56] = (220, 145, 25)
            self.assertIsNone(read_inactive_reward(no_banner, ocr))
            claim = frame.copy()
            claim[93:155, 135:454] = 15
            cv2.putText(
                claim,
                "Claim",
                (208, 134),
                cv2.FONT_HERSHEY_SIMPLEX,
                1.25,
                (255, 255, 255),
                3,
                cv2.LINE_AA,
            )
            self.assertIsNone(read_inactive_reward(claim, ocr))

    def test_real_banner_signature_fallback(self):
        import base64, zlib
        import cv2
        import numpy as np
        from droidops.playtime_reward import _INACTIVE_BANNER_MASK, inactive_banner_matches

        mask = np.frombuffer(
            zlib.decompress(base64.b64decode(_INACTIVE_BANNER_MASK)), dtype=np.uint8
        ).reshape(20, 156)
        for scale in (0.55, 0.75, 1, 1.5, 2):
            m = cv2.resize(mask, None, fx=scale, fy=scale, interpolation=cv2.INTER_NEAREST)
            crop = np.full((m.shape[0] + 12, m.shape[1] + 20, 3), (220, 145, 80), np.uint8)
            crop[5 : 5 + m.shape[0], 10 : 10 + m.shape[1]][m != 0] = (15, 15, 15)
            self.assertTrue(inactive_banner_matches(crop, round(224 * scale)))
            crop[:] = (220, 145, 80)
            self.assertFalse(inactive_banner_matches(crop, round(224 * scale)))

    def test_blue_title_and_clock_current_layout(self):
        import base64, zlib
        import cv2, numpy as np
        from tesserocr import PyTessBaseAPI, PSM
        from droidops.resources import asset_path
        from droidops.playtime_reward import _BLUE_TITLE_MASK, read_blue_layout

        title = np.frombuffer(
            zlib.decompress(base64.b64decode(_BLUE_TITLE_MASK)), dtype=np.uint8
        ).reshape(19, 195)
        frame = np.full((230, 435, 3), (180, 125, 80), np.uint8)
        frame[110:129, 123:318] = (240, 220, 20)
        frame[110:129, 123:318][title != 0] = (15, 15, 15)
        frame[129:166, 116:330] = (15, 15, 15)
        cv2.putText(
            frame,
            "07:30",
            (164, 156),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.85,
            (255, 255, 255),
            2,
            cv2.LINE_AA,
        )
        with PyTessBaseAPI(path=str(asset_path("tessdata")), psm=PSM.SINGLE_LINE) as ocr:
            for scale in (0.75, 1, 1.5):
                sample = cv2.resize(frame, None, fx=scale, fy=scale, interpolation=cv2.INTER_LINEAR)
                self.assertEqual(read_blue_layout(sample, ocr), (True, 450), f"scale={scale}")
            frame[129:166, 116:330] = (15, 15, 15)
            cv2.putText(
                frame,
                "Claim",
                (164, 156),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.85,
                (255, 255, 255),
                2,
                cv2.LINE_AA,
            )
            self.assertEqual(read_blue_layout(frame, ocr), (True, None))
            frame[:] = (180, 125, 80)
            self.assertEqual(read_blue_layout(frame, ocr), (False, None))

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
