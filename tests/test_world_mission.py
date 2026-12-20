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
