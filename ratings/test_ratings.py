"""Run with python -m unittest ratings.test_ratings. Synthetic cases require no network."""

import json
from datetime import date
from itertools import pairwise
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

import numpy as np

from .ratings import CURRENT, ORIGINAL, Game, Prior, Ratings, Season, Team
from .ratings_api import RatingsStore, four_factors, team_rows
from .replay import INDEX, evaluate, replay, torvik_snapshot, walk
from .roster import N, Rosters


def game(n, day, home, away, h=80, a=70):
    return Game(n, day, home, away, True, h, a, 70.0, 40, "plays")


GAMES = [
    game(1, "2025-11-01", 1, 2),
    game(2, "2025-11-01", 1, 3),
    game(3, "2025-11-02", 1, 2, 65, 77),
    game(4, "2025-11-05", 3, 2, 84, 72),
]


class ModelTests(TestCase):
    def test_future_games_and_same_day_results_cannot_change_predictions(self):
        a = Season(GAMES, [1, 2, 3], {})
        revised = [
            *GAMES[:2],
            GAMES[2]._replace(hs=120, poss=90),
            GAMES[3]._replace(av=110),
        ]
        b = Season(revised, [1, 2, 3], {})
        self.assertEqual(a.fit("2025-11-01"), b.fit("2025-11-01"))
        first = replay(a)[0]
        second = replay(b)[0]
        self.assertEqual(first[0], first[1])
        self.assertEqual(first[:3], second[:3])
        self.assertNotEqual(first[3], second[3])
        self.assertGreater(first[2][3], 0.5)
        with self.assertRaises(ValueError):
            Season(GAMES[::-1], [1, 2, 3], {})

    def test_strength_adjustment_and_recent_results(self):
        # Identical production against stronger and weaker defenses.
        games = [game(1, "2025-11-01", 1, 2), game(2, "2025-11-01", 3, 4)]
        season = Season(
            games, [1, 2, 3, 4], {2: Prior(defense=-10), 4: Prior(defense=10)}
        )
        rows = season.fit("2025-11-01").teams
        self.assertGreater(rows[1].offense, rows[3].offense)
        self.assertLess(rows[2].defense, rows[4].defense)
        reversal = [games[0], game(3, "2026-03-01", 1, 2, 70, 80)]
        recent = Season(reversal, [1, 2], {}).fit("2026-03-01")
        self.assertLess(recent.teams[1].net, recent.teams[2].net)

    def test_pace_overtime_and_missing(self):
        normal = Season(GAMES[:1], [1, 2], {}).fit("2025-11-01")
        overtime = GAMES[0]._replace(minutes=45, poss=78.75)
        extra = Season([overtime], [1, 2], {}).fit("2025-11-01")
        self.assertAlmostEqual(normal.teams[1].pace, extra.teams[1].pace)
        missing = GAMES[0]._replace(source="missing", poss=None)
        skipped = Season([missing], [1, 2], {}).fit("2025-11-01")
        self.assertEqual(skipped.teams[1].net, 0)

    def test_probability_symmetry_and_home_court(self):
        ratings = Season(GAMES, [1, 2, 3], {1: Prior(home_sum=50, home_count=10)}).fit(
            GAMES[-1].day
        )
        a = ratings.predict(1, 2, True)
        b = ratings.predict(2, 1, True)
        self.assertAlmostEqual(a.probability + b.probability, 1)
        self.assertAlmostEqual(a.margin, -b.margin)
        self.assertAlmostEqual(
            ratings.predict(1, 2).margin - a.margin, ratings.teams[1].court
        )
        self.assertGreater(ratings.teams[1].court, ratings.teams[2].court)
        with self.assertRaises(ValueError):
            ratings.predict(1, 1)

    def test_exact_bracket_conserves_probabilities(self):
        r = Ratings({i: Team(100, 100, 70, 3) for i in range(64)}, 100, 70, 11)
        for size in [4, 8, 16, 32, 64]:
            results = r.bracket(list(range(size)))
            for t in results:
                self.assertAlmostEqual(t["rounds"][-1], 1 / size)
            self.assertAlmostEqual(sum(t["rounds"][-1] for t in results), 1)
        with self.assertRaises(ValueError):
            r.bracket([1, 2, 3, 3])

    def test_ranking_uses_selected_date(self):
        season = Season(GAMES, [1, 2, 3], {})
        day = GAMES[0].day
        rows = team_rows(
            season,
            season.fit(day),
            {i: (str(i), "C") for i in [1, 2, 3]},
            replay(season)[0],
            day,
        )
        self.assertEqual(sum(r["games"] for r in rows), 4)
        self.assertAlmostEqual(sum(r["luck"] for r in rows), 0)
        self.assertEqual(rows[0]["id"], 1)
        self.assertAlmostEqual(rows[0]["sos"], (rows[1]["net"] + rows[2]["net"]) / 2)

    def test_four_factors_require_two_complete_boxes(self):
        pair = {"1": [30, 10, 60, 20, 8, 12, 21], "2": [25, 8, 62, 15, 14, 9, 18]}
        boxes = {"1": pair, "2": {"1": pair["1"]}, "3": pair}
        result = four_factors(GAMES, boxes, 1, GAMES[0].day)
        self.assertEqual(result["n"], 1)
        self.assertEqual(result["offense"], [35 / 60, 8 / 70, 12 / 30, 20 / 60])
        self.assertEqual(result["defense"][2], 9 / 30)

    def test_benchmark_excludes_stale_results_and_matches_rows(self):
        pair = {
            "teams": {
                "1": {"score": 80, "winProbability": 0.6},
                "2": {"score": 70, "winProbability": 0.4},
            }
        }
        with TemporaryDirectory() as td:
            p = Path(td) / "feed.json"
            p.write_text(
                json.dumps(
                    {
                        "updatedAt": "2025-11-01T12:00:00Z",
                        "games": {"20251101|1|2": pair, "20251102|1|2": pair},
                    }
                )
            )
            snapshot, _ = torvik_snapshot(p)
        self.assertNotIn("20251101|1|2", snapshot)
        pred = replay(Season(GAMES, [1, 2, 3], {}))[0]
        report, _ = evaluate(GAMES, pred, {1: 8.5, 2: 3}, snapshot)
        scores = report["metrics"]
        self.assertEqual(scores["torvik"]["n"], 1)
        self.assertEqual(scores["torvikIndex"]["n"], 1)
        self.assertEqual(scores["market"]["n"], 2)
        self.assertEqual(scores["marketIndex"]["n"], 2)
        self.assertEqual(sum(b["n"] for b in report["bins"]), 4)


def synthetic(years, late=None):
    """Seasons in which a strong set of players changes schools every year. After
    the late date in the last season, replace every result and box score."""
    rng = np.random.default_rng(4)
    noise = np.random.default_rng(99)
    data, players = {}, {}
    gid = 0
    for year in years:
        games, box = [], []
        for d in range(1, 21):
            order = rng.permutation(8) + 1
            for h, a in zip(order[:4], order[4:]):
                gid += 1
                day = f"{year - 1}-12-{d:02}"
                good = 1 + year % 8  # The star roster's current school.
                m = (
                    int(rng.normal(12 * (int(h) == good) - 12 * (int(a) == good), 5))
                    or 1
                )
                changed = late and year == years[-1] and day >= late
                if changed:
                    m = int(noise.integers(20, 60))
                games.append(
                    Game(gid, day, int(h), int(a), True, 70 + m, 70, 70.0, 40, "plays")
                )
                for t in (int(h), int(a)):
                    crew = 900 if t == good else 10 * t + 1000 * year
                    for p in range(5):
                        stats = np.full(N, 4.0) + 8 * (t == good) * (np.arange(N) == 0)
                        if changed:
                            stats = noise.uniform(0, 30, N)
                            crew = int(noise.integers(1e6, 2e6))
                        box.append((t, day, gid, crew + p, 40.0, stats))
        box.sort(key=lambda r: r[:4])
        team, day, game_id, player, minutes, stats = zip(*box)
        data[year] = {"games": games, "schools": {t: (str(t), 1) for t in range(1, 9)}}
        players[year] = {
            "team": np.array(team),
            "day": np.array([date.fromisoformat(d).toordinal() for d in day]),
            "game": np.array(game_id),
            "player": np.array(player),
            "minutes": np.array(minutes),
            "stats": np.array(stats),
            "d1": np.ones(len(team), dtype=bool),
        }
    return data, players


class RosterTests(TestCase):
    years = range(2009, 2015)

    def forecasts(self, late=None):
        data, players = synthetic(self.years, late)
        seasons = {y: (s, f) for y, _, s, f in walk(data, players, CURRENT)}
        return seasons, data

    def test_later_results_and_boxes_cannot_change_forecasts(self):
        late = "2013-12-10"
        first, _ = self.forecasts()
        second, _ = self.forecasts(late)
        for year in self.years:
            for g, a, b in zip(first[year][0].games, first[year][1], second[year][1]):
                # Includes the changed date itself, since a day never sees its games.
                if g.day <= late:
                    self.assertEqual(a, b)
        self.assertNotEqual(first[2014][1][-1], second[2014][1][-1])

    def test_priors_follow_players_after_their_first_box_score(self):
        seasons, data = self.forecasts()
        season = seasons[2014][0]
        good = 1 + 2014 % 8
        debut = min(g.day for g in season.games if good in (g.home, g.away))
        now = date.fromisoformat(debut).toordinal()
        before, _ = season.known_rosters(now - 1)
        after, _ = season.known_rosters(now)
        i = season.teams.index(good)
        self.assertGreater(after[i, 0] - after[i, 1], before[i, 0] - before[i, 1] + 3)
        self.assertTrue(data[2014]["updates"])
        self.assertEqual(data[2009]["updates"], [])

    def test_first_season_and_missing_boxes_use_plain_carryover(self):
        data, _ = synthetic(range(2009, 2012))
        rows = list(walk(data, {}, CURRENT))
        self.assertEqual([r[1] for r in rows], [True, False, False])
        self.assertTrue(all(data[y]["updates"] == [] for y in data))
        with self.assertRaises(ValueError):
            rosters = Rosters({})
            rosters.year = 2010
            rosters.events(2013, {})

    def test_original_settings_ignore_new_inputs(self):
        lucky = [
            g._replace(hot_home=9.0, hot_away=-9.0, free_home=5.0, free_away=-5.0)
            for g in GAMES
        ]
        day = GAMES[-1].day
        self.assertEqual(
            Season(GAMES, [1, 2, 3], {}, settings=ORIGINAL).fit(day),
            Season(lucky, [1, 2, 3], {}, settings=ORIGINAL).fit(day),
        )
        plain = Season(GAMES, [1, 2, 3], {}, settings=CURRENT).fit(day)
        hot = [GAMES[0]._replace(hot_home=9.0), *GAMES[1:]]
        cooled = Season(hot, [1, 2, 3], {}, settings=CURRENT).fit(day)
        self.assertLess(cooled.teams[1].offense, plain.teams[1].offense)
        self.assertAlmostEqual(cooled.mean, plain.mean)
        free = [GAMES[0]._replace(free_home=9.0), *GAMES[1:]]
        trimmed = Season(free, [1, 2, 3], {}, settings=CURRENT).fit(day)
        self.assertLess(trimmed.teams[1].offense, plain.teams[1].offense)
        # Free throws count for less than threes here.
        self.assertGreater(trimmed.teams[1].offense, cooled.teams[1].offense)


@skipUnless(INDEX.exists(), "Build ratings for live archive checks")
class RealDataTests(TestCase):
    def test_whole_archive(self):
        store = RatingsStore()
        total = 0
        for year, info in store.summary["seasons"].items():
            with self.subTest(year=year):
                table = store.query("table", {"season": [year]})
                schools = table["teams"]
                self.assertEqual(len(schools), info["teams"])
                self.assertAlmostEqual(sum(t["luck"] or 0 for t in schools), 0)
                self.assertEqual(
                    sum(t["games"] for t in schools), 2 * info["metrics"]["index"]["n"]
                )
                self.assertGreater(min(t["tempo"] for t in schools), 35)
                # The live engine must rebuild the archived pregame forecast.
                season, _, forecasts, _, _ = store.load(year)
                for i in {len(season.games) // 3, len(season.games) - 1}:
                    g = season.games[i]
                    eve = date.fromordinal(int(season.dates[i]) - 1).isoformat()
                    live = season.fit(eve).predict(
                        g.home, g.away, g.neutral, season.travel[i]
                    )
                    for x, y in zip(live, forecasts[i]):
                        self.assertAlmostEqual(x, y, places=9)
                self.assertTrue(all(t["net"] >= u["net"] for t, u in pairwise(schools)))
                if not info["warmup"] and int(year) >= 2019:
                    total += info["metrics"]["index"]["n"]
                if info["start"] < info["end"]:
                    early = {"season": [year], "through": [info["start"]]}
                    start = store.query("table", early)
                    self.assertEqual(start["schedule"], [])
                    team = store.query(
                        "team", {**early, "id": [str(start["teams"][0]["id"])]}
                    )
                    self.assertFalse(team["upcoming"])
                    self.assertTrue(
                        all(g["day"] <= info["start"] for g in team["games"])
                    )
        if total:
            self.assertEqual(store.summary["evaluation"]["index"]["n"], total)
