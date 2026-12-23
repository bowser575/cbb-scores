"""The quick daily run must equal a full rebuild, and the log must only hold pregame picks."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import numpy as np

from . import daily
from .daily import grade, not_started, projections, save_picks, season_of, torvik_pick
from .due import FORMAT, due
from .roster import Rosters
from .test_ratings import synthetic

NOW = datetime(2026, 12, 23, 14, tzinfo=UTC)  # 9am Eastern
SOON = (NOW + timedelta(hours=1), True)


def game(**changes):
    return {
        "id": 7, "day": "2026-12-23", "tip": SOON, "home": 1, "away": 2, "neutral": False,
        "ours": [80, 70, 0.8], "torvik": [75, 70, 0.7], **changes,
    }


class DailyTests(TestCase):
    def test_frozen_rosters_give_the_same_priors(self):
        data, players = synthetic(range(2009, 2014))
        full = Rosters(players)
        rng = np.random.default_rng(0)
        for year in range(2009, 2013):
            full.events(year, data[year]["schools"])
            full.lineup = full.lineup[0][:0], full.lineup[1][:0]
            season = type("Season", (), {"games": [], "dates": [], "updates": [1]})
            full.learn(year, season, [], {t: rng.normal(size=2) for t in range(1, 9)})
        full.xx, full.xy = np.array([[4.0, 1], [1, 3]]), np.array([0.5, 0.2])
        with TemporaryDirectory() as folder:
            path = Path(folder) / "state.npz"
            np.savez(path, **full.freeze(2013))
            with np.load(path) as f:
                quick = Rosters.thaw(dict(f), {2013: players[2013]})
                before = Rosters.thaw(dict(f), {})
        schools = data[2013]["schools"]
        expected = full.events(2013, schools)
        self.assertTrue(expected[1])
        self.assertEqual(quick.events(2013, schools), expected)
        # Before anyone has played, the starting priors are the same.
        self.assertEqual(before.events(2013, schools), (expected[0], []))

    def test_nothing_is_saved_after_tipoff(self):
        log = {}
        started = game(tip=(NOW - timedelta(minutes=1), True))
        self.assertEqual(save_picks(log, [started], NOW, "2026-12-22"), 0)
        self.assertEqual(log, {})
        # With no announced time, picks count only early on game day.
        unset = (datetime(2026, 12, 24, 4, 59, tzinfo=UTC), False)
        self.assertTrue(not_started(unset, NOW))
        self.assertFalse(not_started(unset, NOW + timedelta(hours=2)))

    def test_saved_picks_are_kept_and_repeats_skipped(self):
        log = {}
        self.assertEqual(save_picks(log, [game()], NOW, "2026-12-22"), 1)
        first = json.dumps(log["7"]["picks"][0])
        self.assertEqual(save_picks(log, [game()], NOW, "2026-12-22"), 0)
        self.assertEqual(save_picks(log, [game(ours=[81, 70, 0.8])], NOW, "2026-12-22"), 1)
        self.assertEqual(json.dumps(log["7"]["picks"][0]), first)

    def test_games_that_started_keep_their_saved_pick(self):
        log = {}
        save_picks(log, [game()], NOW, "2026-12-22")
        fresh = {i: [1, 90, 60, 0.99] for i in (7, 8, 9)}
        later = (NOW + timedelta(days=9), True)
        # Game 8 started without a saved pick, so it gets none.
        shown = projections(fresh, {7: SOON, 8: SOON, 9: later}, {"2026-12-23": log}, NOW + timedelta(hours=2))
        self.assertEqual(shown, {7: [1, 80, 70, 0.8], 9: fresh[9]})
        shown = projections(fresh, {7: SOON}, {"2026-12-23": log}, NOW)
        self.assertEqual(shown, {7: fresh[7]})

    def test_a_team_stats_problem_never_blocks_the_picks(self):
        forecast = SimpleNamespace(home=80, away=70, probability=0.8)
        table = SimpleNamespace(predict=lambda *_: forecast)
        played = SimpleNamespace(day="2026-12-22", id=1, hs=70, av=60)
        season = SimpleNamespace(games=[played], fit=lambda _: table)
        record = {"schools": {}, "schedule": [[7, "2026-12-23", 1, 2, False, 0]]}
        with TemporaryDirectory() as folder, patch.multiple(
            daily,
            rate=lambda *_: (season, record, []),
            tipoffs=lambda *_: {7: SOON},
            team_rows=lambda *_: [],
            results_in=lambda *_: True,
        ), patch.object(daily, "team_stats", side_effect=RuntimeError()) as stats:
            out = Path(folder)
            (out / "stats.json").write_text("yesterday")
            daily.publish(None, out, NOW, {})
            stats.assert_called_once()
            saved = json.loads((out / "forecasts/2026-12-23.json").read_text())
            self.assertEqual(saved["7"]["picks"][0]["ours"], [80, 70, 0.8])
            self.assertEqual(json.loads((out / "ratings.json").read_text())["projections"], [[7, 1, 80, 70, 0.8]])
            self.assertEqual((out / "stats.json").read_text(), "yesterday")

    def test_both_models_are_graded_on_the_same_games(self):
        log = {}
        save_picks(log, [game(), game(id=8, torvik=None), game(id=9)], NOW, "2026-12-22")
        day = "2026-12-23"
        # Game 8 has no Torvik pick and game 9 has no result.
        result = grade({day: log}, {(day, 7): -4, (day, 8): 30})
        self.assertEqual(result["games"], 1)
        self.assertEqual((result["ours"], result["torvik"]), (14, 9))
        self.assertEqual((result["oursRight"], result["oursCloser"]), (0, 0))
        self.assertEqual(grade({day: log}, {("2026-12-24", 7): 3}), {"games": 0})

    def test_torvik_projection_must_be_pregame(self):
        def feed(chance):
            teams = {"1": {"score": 75, "winProbability": chance}, "2": {"score": 70, "winProbability": 1 - chance}}
            return {"20261223|1|2": {"teams": teams}}

        self.assertEqual(torvik_pick(feed(0.7), "2026-12-23", 1, 2), [75, 70, 0.7])
        self.assertIsNone(torvik_pick(feed(1), "2026-12-23", 1, 2))
        self.assertIsNone(torvik_pick({}, "2026-12-23", 1, 2))
        self.assertIsNone(torvik_pick(feed(0.7), "2026-12-24", 1, 2))

    def test_updates_run_once_in_the_morning_and_once_in_the_afternoon(self):
        with TemporaryDirectory() as folder:
            out = Path(folder)
            self.assertTrue(due(out, NOW))
            afternoon = NOW + timedelta(hours=7)  # 4pm Eastern
            for complete, now, age, expected in (
                (True, NOW, 1, False),
                (False, NOW, 1, True),
                (False, NOW, 0.3, False),  # Incomplete results are retried hourly.
                (True, NOW, 20, True),
                (True, NOW + timedelta(hours=4), 5, False),
                (True, afternoon, 7, True),
                (True, afternoon, 1, False),
            ):
                stamp = (now - timedelta(hours=age)).isoformat()
                old = {"format": FORMAT, "complete": complete, "updatedAt": stamp}
                (out / "ratings.json").write_text(json.dumps(old))
                self.assertEqual(due(out, now), expected)
                # A file in an older format is replaced at once.
                (out / "ratings.json").write_text(json.dumps({**old, "format": FORMAT - 1}))
                self.assertTrue(due(out, now))

    def test_season_names_the_year_it_ends(self):
        self.assertEqual(season_of(NOW), 2027)
        self.assertEqual(season_of(datetime(2027, 3, 1)), 2027)
