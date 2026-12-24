from datetime import UTC, datetime, timedelta
from unittest import TestCase

from ratings.ready import RESULTS, hold


def at(month, day, hour, minute=0):
    return datetime(2027, month, day, hour, minute, tzinfo=UTC)


class ReadyTests(TestCase):
    def test_early_starts_wait_for_results(self):
        self.assertEqual(hold(at(1, 9, 8)), timedelta(hours=5, minutes=20))
        self.assertEqual(hold(at(1, 9, 13, 10)), timedelta(minutes=10))
        self.assertEqual(hold(at(1, 9, 10), run=8), timedelta(hours=3, minutes=30))

    def test_daytime_and_evening_starts_go_ahead(self):
        for hour in (14, 18, 21, 23, 0, 4):
            self.assertEqual(hold(at(1, 9, hour), run=3), timedelta(), hour)
        self.assertEqual(hold(at(1, 9, *RESULTS), run=3), timedelta())

    def test_useless_starts_stop(self):
        self.assertIsNone(hold(at(1, 9, 5)))  # Midnight Eastern
        self.assertIsNone(hold(at(1, 9, 7, 59)))
        self.assertIsNone(hold(at(4, 3, 4)))  # Midnight in daylight time
        for month in range(5, 11):
            self.assertIsNone(hold(at(month, 9, 18)))
        self.assertIsNone(hold(at(11, 1, 3)))  # Still October 31 in the East

    def test_never_outlasts_a_job(self):
        start = at(11, 1, 0)
        waits = [hold(start + timedelta(minutes=7 * i), run=i) for i in range(181 * 24 * 60 // 7)]
        self.assertLess(max(w for w in waits if w is not None), timedelta(hours=5, minutes=50))
