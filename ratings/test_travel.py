"""Travel must use real distances, earlier seasons' bases and nothing it does not know."""

from collections import Counter
from unittest import TestCase

from .ratings import Ratings, Team
from .travel import bases, miles, trip

BOSTON, LA, DENVER = (42.36, -71.06), (34.05, -118.24), (39.74, -104.99)


class TravelTests(TestCase):
    def test_distance_and_direction(self):
        self.assertAlmostEqual(miles(BOSTON, LA), 2590, delta=15)
        self.assertGreater(trip(BOSTON, LA, BOSTON), 0)
        self.assertEqual(trip(BOSTON, LA, DENVER), -trip(LA, BOSTON, DENVER))
        for missing in ((None, LA, DENVER), (BOSTON, None, DENVER), (BOSTON, LA, None)):
            self.assertEqual(trip(*missing), 0)

    def test_base_ignores_the_season_being_forecast(self):
        hosted = {(1, 2020): Counter({BOSTON: 9, LA: 1}), (1, 2021): Counter({LA: 12})}
        self.assertEqual(bases([1, 2], 2021, hosted), {1: BOSTON})
        self.assertEqual(bases([1], 2022, hosted), {1: LA})
        self.assertEqual(bases([1], 2030, hosted), {})

    def test_edge_defaults_to_the_home_base(self):
        teams = {1: Team(100, 100, 68, 3), 2: Team(100, 100, 68, 3)}
        table = Ratings(teams, 100, 68, 11, None, 0, 2.0, {1: BOSTON, 2: LA})
        far = trip(BOSTON, LA, BOSTON)
        self.assertAlmostEqual(table.edge(1, 2), 3 + 2 * far)
        self.assertAlmostEqual(table.predict(1, 2).margin, 3 + 2 * far)
        self.assertEqual(table.edge(1, 2, True), 0)
        self.assertAlmostEqual(table.edge(1, 2, True, -0.5), -1)
