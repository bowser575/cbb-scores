"""The style correction must stay causal, solve what it claims and leave totals alone."""

from datetime import date, timedelta
from unittest import TestCase

import numpy as np

from . import style
from .ratings import CURRENT, TESTED, Season
from .replay import replay, walk
from .test_ratings import synthetic

YEARS = range(2009, 2015)
LATE = "2013-12-10"


def with_counts(late=None):
    """Synthetic seasons plus box counts, replaced after the late date if given."""
    data, players = synthetic(YEARS, late)
    rng, noise = np.random.default_rng(5), np.random.default_rng(6)
    top = np.array([30, 60, 9, 25, 14, 20, 11, 25, 13, 7, 4, 16, 28, 17])
    for year, record in data.items():
        record["schools"] = {t: (str(t), t % 2) for t in record["schools"]}
        record["games"] = [g._replace(neutral=g.id % 3 == 0) for g in record["games"]]
        record["counts"] = []
        for g in record["games"]:
            pair = rng.poisson(top, (2, 14))
            if late and year == YEARS[-1] and g.day >= late:
                pair = noise.integers(1, 90, (2, 14))
            record["counts"].append(pair.tolist())
        record["trips"] = rng.normal(size=len(record["games"])).round(4).tolist()
    return data, players


class StyleTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data, cls.players = with_counts()
        cls.seasons = {y: (s, f) for y, _, s, f in walk(cls.data, cls.players, CURRENT)}

    def test_later_boxes_cannot_change_forecasts(self):
        data, players = with_counts(LATE)
        changed = {y: (s, f) for y, _, s, f in walk(data, players, CURRENT)}
        for year in YEARS:
            for g, a, b in zip(
                self.seasons[year][0].games, self.seasons[year][1], changed[year][1]
            ):
                if g.day <= LATE:
                    # Matrix solves can differ in the last digit between runs.
                    np.testing.assert_allclose(a, b, rtol=1e-9)
        self.assertNotEqual(self.seasons[2014][1][-1], changed[2014][1][-1])
        # The last season's own results never reach its coefficients.
        np.testing.assert_allclose(
            self.seasons[2014][0].blend, changed[2014][0].blend, atol=2e-6
        )

    def test_coefficients_wait_for_a_finished_season(self):
        self.assertIsNone(self.data[2010]["blend"])
        self.assertEqual(len(self.data[2011]["blend"]), style.TERMS + 2 * style.K + 1)
        plain = {y: f for y, _, _, f in walk(*with_counts(), TESTED)}
        np.testing.assert_allclose(self.seasons[2010][1], plain[2010], rtol=1e-9)
        self.assertNotEqual(self.seasons[2014][1], plain[2014])

    def test_forecast_is_plain_margin_plus_learned_correction(self):
        season = self.seasons[2014][0]
        n = 40
        day = season.games[n].day
        eve = (date.fromisoformat(day) - timedelta(days=1)).isoformat()
        solved = season.solve(eve)
        plain, moved = season.table(solved, corrected=False), season.table(solved)
        rows = season.evidence(solved, slice(n, n + 4))
        for i, (g, row) in enumerate(zip(season.games[n : n + 4], rows), n):
            a = plain.predict(g.home, g.away, g.neutral)
            b = moved.predict(g.home, g.away, g.neutral, season.travel[i])
            self.assertAlmostEqual(b.margin, a.margin + row @ season.blend)
            self.assertAlmostEqual(a.home + a.away, b.home + b.away)

    def test_a_game_cannot_inform_its_own_forecast(self):
        """Change everything recorded about the last day. Its forecasts must hold."""
        season, forecasts = self.seasons[2014]
        record = dict(self.data[2014])
        last = record["games"][-1].day
        record["games"] = [
            g._replace(hs=g.hs + 9, poss=g.poss + 15, hot_home=8.0) if g.day == last else g
            for g in record["games"]
        ]
        again = Season(
            record["games"], record["schools"], record["prior"], record["base"], CURRENT,
            record["updates"], record["counts"], record["blend"], record["trips"],
        )
        np.testing.assert_array_equal(again.travel, record["trips"])
        np.testing.assert_allclose(replay(again)[0], forecasts, rtol=1e-9)

    def test_columns_solve_the_ridge_equations(self):
        rng = np.random.default_rng(1)
        home, away = rng.integers(0, 5, 60), rng.integers(5, 10, 60)
        values, weight = rng.normal(size=(60, 2, style.K)), rng.uniform(0.5, 1, 60)
        found = style.adjusted(values, weight, home, away, np.ones(60, bool), 10)
        w = np.r_[weight, weight]
        scorer, defender = np.r_[home, away], 10 + np.r_[away, home]
        design = np.zeros((120, 20))
        design[np.arange(120), scorer] = 1
        design[np.arange(120), defender] = 1
        y = values.transpose(1, 0, 2).reshape(120, -1)
        y = y - (w @ y) / w.sum()
        expected = np.linalg.solve(
            design.T @ (w[:, None] * design) + style.SHRINKAGE * np.eye(20),
            design.T @ (w[:, None] * y),
        )
        np.testing.assert_allclose(found, np.hstack([expected[:10], expected[10:]]))
        # A missing column counts as average instead of spoiling the others.
        values[0, 0, 3] = np.nan
        again = style.adjusted(values, weight, home, away, np.ones(60, bool), 10)
        self.assertTrue(np.isfinite(again).all())
        np.testing.assert_allclose(again[:, 0], found[:, 0])

    def test_missing_boxes_leave_ratings_uncorrected(self):
        record = self.data[2014]
        bare = Season(record["games"], record["schools"], {}, settings=CURRENT)
        day = record["games"][-1].day
        plain = Season(record["games"], record["schools"], {}, settings=TESTED)
        self.assertEqual(bare.fit(day), plain.fit(day))
        self.assertEqual(replay(bare)[0], replay(plain)[0])
