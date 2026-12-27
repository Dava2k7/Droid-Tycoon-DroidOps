"""Credit target regressions. No input or power request is sent to Windows."""

import os
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from droidops.credit_target import (
    UNITS,
    BalanceScan,
    Target,
    capture_balance,
    credit_region,
    credits,
    parse_target,
)

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


class CreditTests(unittest.TestCase):
    def test_all_markers_and_rollovers(self):
        self.assertEqual(list(UNITS), ["", "K", "M", "B", "T", "Qa", "Qt"])
        for left, right in zip(UNITS, list(UNITS)[1:]):
            self.assertEqual(credits("1000", left), credits("1", right))
            self.assertLess(credits("999", left), credits("1", right))
        self.assertEqual(credits("0", "", reading=True), 0)
        self.assertEqual(credits("1,700,000", ""), credits("1.7", "M"))
        self.assertEqual(credits("0.50", "B"), credits("500", "M"))

    def test_pasted_units_and_grouping(self):
        for amount in ("1.7M", "1.7 m", "1.7 Million", "1.7 million"):
            self.assertEqual(parse_target(amount, "Qt"), ("1.7", "M", 1700000))
        self.assertEqual(parse_target("1,700,000 credits", "B")[2], 1700000)
        self.assertEqual(parse_target("1,700 K", "M")[2], 1700000)
        self.assertEqual(parse_target("2 billion", "K")[2], 2000000000)
        for value in ("0.1 credits", "1,7", "1,000 Qt", "2Q", "2.8xyz"):
            with self.assertRaises(ValueError):
                parse_target(value, "M")

    def test_rollovers_and_decimal(self):
        self.assertEqual(credits("1000", "T"), credits("1", "Qa"))
        self.assertEqual(credits("1000", "Qa"), credits("1", "Qt"))
        self.assertEqual(credits("1.7", "Qt"), credits("1700", "Qa"))
        self.assertEqual(credits("1.7", "Qt"), credits("1.70", "Qt"))
        self.assertLess(credits("1.17", "Qt"), credits("1.7", "Qt"))
        self.assertLess(credits("999.99", "Qa"), credits("1.00", "Qt"))

    def test_invalid_inputs(self):
        for value in ("", "-1", "1.700", "0.00", "1,7", ".7", "1e3", "NaN", "1.7Qt"):
            with self.assertRaises(ValueError):
                credits(value, "Qt")
        with self.assertRaises(ValueError):
            credits("1", "Q")

    def test_region_tracks_game(self):
        self.assertEqual(credit_region((-2000, 100, 0, 1100)), (-1976, 878, -1620, 989))

    def test_credit_row_visibility_and_blank_frames(self):
        import numpy as np

        screen, visibility = Mock(), Mock()
        bounds = (0, 0, 2000, 1000)
        visibility.window_at_centre.return_value = 99
        self.assertEqual(
            capture_balance(screen, 5, bounds, visibility, None),
            BalanceScan(None, "Credit area covered"),
        )
        screen.grab.assert_not_called()
        visibility.window_at_centre.side_effect = lambda rect: (
            5 if 60 <= rect[0] <= 340 and rect[1] == 830 else 99
        )
        screen.grab.return_value = np.zeros((111, 356, 4), dtype=np.uint8)
        self.assertEqual(
            capture_balance(screen, 5, bounds, visibility, None),
            BalanceScan(None, "Blank game capture"),
        )
        screen.grab.assert_called_once_with(credit_region(bounds))

    def test_three_frames_then_full_warning_then_only_once(self):
        goal = credits("1.7", "Qt")
        watch = Target(goal)
        self.assertFalse(watch.observe(credits("1.69", "Qt"), 0))
        for t in (1, 1, 1, 2):
            self.assertFalse(watch.observe(goal, t))
        self.assertIsNone(watch.deadline)
        for t in range(3, 63):
            self.assertFalse(watch.observe(credits("1.71", "Qt"), t))
        self.assertEqual(watch.deadline, 63)
        self.assertTrue(watch.observe(goal, 63))
        self.assertFalse(watch.observe(goal, 64))

    def test_loss_drop_or_stall_clears_warning(self):
        for t, reading in ((4, None), (4, 99), (80, 100)):
            watch = Target(100)
            for tick in (1, 2, 3):
                watch.observe(100, tick)
            self.assertIsNotNone(watch.deadline)
            self.assertFalse(watch.observe(reading, t))
            self.assertIsNone(watch.deadline)

    def test_windows_request_forces_apps_closed_without_windows_countdown(self):
        from droidops import credit_dialog

        with (
            patch.dict(os.environ, {"DROIDOPS_HEALTH_CHECK": "", "SystemRoot": "C:/Windows"}),
            patch.object(credit_dialog.subprocess, "run") as run,
            patch.object(credit_dialog.subprocess, "CREATE_NO_WINDOW", 0, create=True),
        ):
            credit_dialog.request_shutdown()
            run.assert_called_once()
            command = run.call_args.args[0]
            self.assertTrue(command[0].endswith("shutdown.exe"))
            self.assertEqual(command[1:], ["/s", "/f", "/t", "0"])

    def test_diagnostics_block_windows_shutdown(self):
        from droidops import credit_dialog

        with (
            patch.dict(os.environ, {"DROIDOPS_HEALTH_CHECK": "1"}),
            patch.object(credit_dialog.subprocess, "run") as run,
            self.assertRaisesRegex(RuntimeError, "Shutdown disabled during diagnostics"),
        ):
            credit_dialog.request_shutdown()
        run.assert_not_called()

    def test_preview_cancel_hidden_warning_and_shutdown(self):
        from PySide6.QtWidgets import QApplication, QWidget
        from droidops import credit_dialog

        qt = QApplication.instance() or QApplication([])
        parent = QWidget()
        parent.stop = Mock()
        ui = credit_dialog.CreditDialog(parent)
        clock = SimpleNamespace(now=10)
        with (
            patch.object(credit_dialog, "request_shutdown") as shutdown,
            patch.object(credit_dialog, "time", SimpleNamespace(monotonic=lambda: clock.now)),
        ):
            ui.session = threading.Event()
            ui.show()
            ui.amount.setText("1.7 million")
            ui._normalise()
            self.assertEqual(ui.unit.currentData(), "M")
            self.assertIn("1,700,000 credits", ui.equivalent.text())
            for marker in UNITS:
                ui.unit.setCurrentIndex(ui.unit.findData(marker))
                self.assertEqual(ui.unit.currentData(), marker)
            ui.unit.setCurrentIndex(ui.unit.findData("Qt"))
            ui.amount.setText("1.19")
            self.assertIn("1,190,000,000,000,000,000 credits", ui.equivalent.text())

            def tick(result):
                clock.now += 1
                scan = BalanceScan(result, "Live balance" if result else "Digits unclear")
                ui._receive(ui.session, scan, clock.now, "")

            tick(("1.17", "Qt"))
            self.assertIsNone(ui.target)
            ui.action.click()
            ui.dismiss.click()
            for _ in range(3):
                tick(("1.19", "Qt"))
            self.assertTrue(ui.isVisible())
            self.assertTrue(ui.action.isVisible())
            self.assertTrue(ui.action.isEnabled())
            self.assertEqual(ui.action.text(), "Cancel shutdown")
            self.assertIsNotNone(ui.target.deadline)
            tick(None)
            self.assertIsNone(ui.target.deadline)
            self.assertEqual(ui.balance.text(), "Digits unclear")
            for _ in range(3):
                tick(("1.20", "Qt"))
            self.assertIsNotNone(ui.target.deadline)
            self.assertEqual(ui.balance.text(), "1.20 Qt")
            ui.action.click()
            self.assertIsNone(ui.target)
            shutdown.assert_not_called()
            ui.action.click()
            for _ in range(62):
                tick(("1.20", "Qt"))
            shutdown.assert_not_called()
            tick(("1.20", "Qt"))
            shutdown.assert_called_once_with()
            parent.stop.assert_called_once()
            self.assertIsNone(ui.target)
            ui.reject()
            parent.close()
            qt.processEvents()

    def test_window_close_and_escape_keep_armed_target_and_countdown(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QApplication, QWidget
        from droidops import credit_dialog

        qt = QApplication.instance() or QApplication([])
        parent = QWidget()
        parent.stop = Mock()
        ui = credit_dialog.CreditDialog(parent)
        clock = SimpleNamespace(now=10)
        with (
            patch.object(credit_dialog, "request_shutdown") as shutdown,
            patch.object(credit_dialog, "time", SimpleNamespace(monotonic=lambda: clock.now)),
        ):
            session = threading.Event()
            ui.session = session
            ui.show()
            ui.amount.setText("1.19")
            ui._toggle()
            target = ui.target
            ui.close()
            self.assertFalse(ui.isVisible())
            self.assertIs(ui.target, target)
            self.assertIs(ui.session, session)
            self.assertFalse(session.is_set())
            self.assertTrue(ui.armed_event.is_set())
            # Reopening does not recreate or disarm an existing target.
            ui.open_panel()
            self.assertIs(ui.target, target)
            QTest.keyClick(ui, Qt.Key.Key_Escape)
            self.assertFalse(ui.isVisible())
            self.assertIs(ui.target, target)
            for _ in range(3):
                clock.now += 1
                ui._receive(session, BalanceScan(("1.20", "Qt"), "Live balance"), clock.now, "")
            self.assertIsNotNone(target.deadline)
            ui.close()
            self.assertIs(ui.target, target)
            self.assertIsNotNone(target.deadline)
            shutdown.assert_not_called()
            # Explicit cancel and app-level reject still disarm.
            ui.cancel()
            self.assertIsNone(ui.target)
            self.assertTrue(session.is_set())
            ui.reject()
        parent.close()
        qt.processEvents()


if __name__ == "__main__":
    unittest.main()
