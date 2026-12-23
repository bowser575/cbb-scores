from datetime import datetime
import importlib.util
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location('torvik', Path(__file__).with_name('refresh-torvik.py'))
torvik = importlib.util.module_from_spec(spec)
spec.loader.exec_module(torvik)


def row():
    value = [''] * 20
    for index, field in {1: '11/2/26', 8: 'Connecticut', 12: .6, 13: 81.7,
                         14: 'Miami FL', 18: .4, 19: 78.8}.items():
        value[index] = field
    return value


class PredictionsTest(unittest.TestCase):
    def test_aliases_and_scores_preserve_team_identity(self):
        games, missing = torvik.convert([row()], torvik.team_ids())
        self.assertEqual(missing, [])
        self.assertEqual(games['20261102|2390|41']['teams']['41']['score'], 81.7)
        self.assertEqual(games['20261102|2390|41']['teams']['2390']['winProbability'], .4)

    def test_blank_nonfinite_and_invalid_probabilities_are_not_predictions(self):
        for value in ('', None, float('nan'), -1, 2, 0, 1):
            fixture = row()
            fixture[12] = value
            self.assertEqual(torvik.convert([fixture], torvik.team_ids())[0], {})

    def test_unknown_team_is_not_fuzzily_matched(self):
        fixture = row()
        fixture[8] = 'mass-Lowell'
        games, missing = torvik.convert([fixture], torvik.team_ids())
        self.assertEqual(games, {})
        self.assertEqual(missing, ['mass-Lowell'])

    def test_ambiguous_matchups_fail(self):
        with self.assertRaises(ValueError):
            torvik.convert([row(), row()], torvik.team_ids())


def feed(updated, chance, day='20261219', season=2027):
    teams = {'127': {'score': 76, 'winProbability': chance}, '2250': {'score': 75, 'winProbability': 1 - chance}}
    return {'season': season, 'updatedAt': updated + 'T21:00:00+00:00', 'games': {f'{day}|127|2250': {'teams': teams}}}


class CarryOverTest(unittest.TestCase):
    today = datetime(2026, 12, 22)

    def chance(self, *previous, games=None):
        kept = torvik.carry_over(games or {}, previous, 2027, self.today)
        return next((g['teams']['127']['winProbability'] for g in kept.values()), None)

    def test_finished_games_keep_their_last_prediction(self):
        self.assertEqual(self.chance(feed('2026-12-19', .52)), .52)
        self.assertEqual(self.chance(feed('2026-12-19', .52), feed('2026-12-18', .4)), .52)
        self.assertEqual(self.chance(feed('2026-12-20', 1), feed('2026-12-19', .52)), .52)

    def test_current_predictions_win(self):
        self.assertEqual(self.chance(feed('2026-12-19', .52), games=feed('2026-12-19', .6)['games']), .6)

    def test_results_stale_and_other_predictions_are_not_kept(self):
        self.assertIsNone(self.chance(feed('2026-12-20', 1)))
        self.assertIsNone(self.chance(feed('2026-10-30', .47)))
        self.assertIsNone(self.chance(feed('2026-12-19', .52, season=2026)))
        self.assertIsNone(self.chance(feed('2026-12-22', .52, day='20261225')))


def rating_row(name='Connecticut', barthag=.95):
    value = [0] * 45
    value[:9] = [4, name, 'BE', '0-0', 118.2, 7, 92.4, 3, barthag]
    value[44] = 66.1
    return value


class RatingsTest(unittest.TestCase):
    def test_ratings_map_to_espn_ids(self):
        ratings = torvik.convert_ratings([rating_row()], torvik.team_ids())
        self.assertEqual(ratings['41'], {'rank': 4, 'adjOE': 118.2, 'adjOERank': 7, 'adjDE': 92.4, 'adjDERank': 3,
                                         'barthag': .95, 'tempo': 66.1})

    def test_unknown_and_invalid_ratings_are_skipped(self):
        rows = [rating_row('mass-Lowell'), rating_row(barthag=float('nan')), rating_row(barthag=2)]
        self.assertEqual(torvik.convert_ratings(rows, torvik.team_ids()), {})

    def test_short_rows_fail(self):
        with self.assertRaises(ValueError):
            torvik.convert_ratings([[1, 'Duke']], torvik.team_ids())


if __name__ == '__main__':
    unittest.main()
