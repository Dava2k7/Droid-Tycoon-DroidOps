import unittest
from datetime import datetime, timedelta, timezone
from droidops.drop_timers import (
    DEFAULT_ADVANCE_SECONDS,
    DEFAULT_MINUTES,
    countdown_text,
    parse_minutes,
    position,
    remaining_seconds,
)


class DropTimersTests(unittest.TestCase):
    def at(self, hour, minute, second):
        return datetime(2026, 12, 18, hour, minute, second, tzinfo=timezone.utc)

    def test_default_schedule_at_hour_rollover(self):
        for name, want in (("Mythic", 3301), ("Kyber", 901), ("Stellar", 301)):
            self.assertEqual(remaining_seconds(DEFAULT_MINUTES[name], self.at(23, 59, 59)), want)
            self.assertEqual(remaining_seconds(DEFAULT_MINUTES[name], self.at(0, 0, 0)), want - 1)

    def test_event_second_and_repeat(self):
        for name, minute, wait in (
            ("Mythic", 55, 3599),
            ("Kyber", 15, 3599),
            ("Stellar", 5, 1799),
            ("Stellar", 35, 1799),
        ):
            schedule = DEFAULT_MINUTES[name]
            self.assertEqual(remaining_seconds(schedule, self.at(11, minute - 1, 59)), 1)
            self.assertEqual(remaining_seconds(schedule, self.at(11, minute, 0)), 0)
            self.assertEqual(remaining_seconds(schedule, self.at(11, minute, 1)), wait)

    def test_timing_adjustment(self):
        self.assertEqual(DEFAULT_ADVANCE_SECONDS, 2)
        for name, minute, wait in (
            ("Mythic", 55, 3599),
            ("Kyber", 15, 3599),
            ("Stellar", 5, 1799),
            ("Stellar", 35, 1799),
        ):
            schedule = DEFAULT_MINUTES[name]
            self.assertEqual(remaining_seconds(schedule, self.at(11, minute - 1, 57), 2), 1)
            self.assertEqual(remaining_seconds(schedule, self.at(11, minute - 1, 58), 2), 0)
            self.assertEqual(remaining_seconds(schedule, self.at(11, minute - 1, 59), 2), wait)
            self.assertEqual(remaining_seconds(schedule, self.at(11, minute, 2), -2), 0)
        self.assertEqual(remaining_seconds((0,), self.at(23, 59, 58), 2), 0)
        self.assertEqual(remaining_seconds((0,), self.at(23, 59, 59), 2), 3599)
        self.assertEqual(remaining_seconds((59,), self.at(0, 0, 0), -60), 0)

    def test_sleep_and_clock_change(self):
        before = self.at(11, 54, 59)
        self.assertEqual(remaining_seconds((55,), before), 1)
        self.assertEqual(remaining_seconds((55,), before + timedelta(hours=4, seconds=15)), 3586)
        self.assertEqual(remaining_seconds((55,), before - timedelta(minutes=10)), 601)
        other_zone = before.astimezone(timezone(timedelta(hours=5, minutes=30)))
        self.assertEqual(remaining_seconds((55,), other_zone), 1)
        with self.assertRaises(ValueError):
            remaining_seconds((55,), before.replace(tzinfo=None))

    def test_editable_minute_marks(self):
        self.assertEqual(parse_minutes("35, 5, 05"), (5, 35))
        self.assertEqual(parse_minutes("00, 59"), (0, 59))
        for invalid in ("", "-1", "60", "05,", "a", "1.5", "1 2"):
            with self.assertRaises(ValueError, msg=invalid):
                parse_minutes(invalid)

    def test_label_and_relative_position(self):
        self.assertEqual(countdown_text(0), "00:00")
        self.assertEqual(countdown_text(3599), "59:59")
        self.assertEqual(position((0, 0, 2560, 1440), (400, 34), 0, 7), (1080, 101))
        self.assertEqual(position((-1920, 0, 0, 1080), (400, 34), 0, 7), (-1160, 76))
        self.assertEqual(position((100, 200, 1100, 800), (400, 34), 40, 7), (700, 242))


if __name__ == "__main__":
    unittest.main()
