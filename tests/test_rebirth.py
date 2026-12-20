from unittest import TestCase
from droidops.rebirth import RebirthGate


class RebirthTests(TestCase):
    def setUp(self):
        self.g = RebirthGate()

    def tick(self, state, stamp):
        return self.g.observe(state, stamp) and self.g.claim(self.g.episode, stamp)

    def test_once_then_one_reminder(self):
        self.assertEqual([i for i in range(181) if self.tick(True, i)], [0, 60])

    def test_cleared(self):
        self.assertTrue(self.tick(True, 0))
        for i in range(1, 120):
            self.assertFalse(self.tick(False, i))
        self.assertTrue(self.tick(True, 120))

    def test_lost_while_queued(self):
        self.tick(True, 0)
        self.assertTrue(self.g.observe(True, 60))
        self.g.observe(False, 60.2)
        self.assertFalse(self.g.claim(0, 60.4))

    def test_timer_starts_on_playback(self):
        self.g.observe(True, 0)
        self.g.observe(True, 5)
        self.assertTrue(self.g.claim(0, 5))
        self.assertFalse(self.tick(True, 60))
        self.assertTrue(self.tick(True, 65))

    def test_hidden_and_stale(self):
        self.g.observe(True, 0)
        self.assertFalse(self.g.claim(0, 3))
        self.assertTrue(self.tick(True, 4))
        self.assertFalse(self.tick(None, 64))
        self.assertFalse(self.tick(False, 65))
        self.assertFalse(self.tick(True, 66))
