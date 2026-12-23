"""The research replay must match production, stay causal and solve what it claims."""

from dataclasses import replace
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import numpy as np

from . import lab
from .assumptions import ADOPTED, interval
from .lab import Filter, Options, season_inputs, simulate, trust
from .ratings import PREVIOUS, TESTED
from .replay import walk
from .roster import Rosters
from .test_ratings import synthetic

YEARS = range(2009, 2016)


def inputs(late=None, target=PREVIOUS.target):
    """Synthetic seasons with venues and shooting, as production and lab inputs."""
    data, players = synthetic(YEARS, late)
    rng = np.random.default_rng(7)
    shots = {}
    for record in data.values():
        games = []
        for g in record["games"]:
            tried = rng.integers(10, 30, 2)
            made = rng.binomial(tried, 0.35)
            for t, m, n in zip((g.home, g.away), made, tried):
                shots[g.id, t] = [int(m), int(n), 20, 40, int(rng.integers(5, 15)), 15]
            hot = [round(3 * (m - 0.345 * n), 3) for m, n in zip(made, tried)]
            free = [shots[g.id, t][4] - 0.7 * 15 for t in (g.home, g.away)]
            games.append(
                g._replace(
                    neutral=bool(g.id % 3 == 0), hot_home=hot[0], hot_away=hot[1],
                    free_home=free[0], free_away=free[1],
                    source=("plays", "box")[g.id % 2],
                )
            )
        record["games"] = games
    rosters = Rosters(players)
    with patch.object(lab, "RESULTS_ONLY", replace(lab.RESULTS_ONLY, regression=target)):
        seasons = {
            y: season_inputs(y, {**r}, rosters, players, shots)
            for y, r in sorted(data.items())
        }
    return data, players, seasons


class LabTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data, cls.players, cls.seasons = inputs()

    def test_lab_matches_production(self):
        self.match(self.seasons, Options(), PREVIOUS)
        self.match(inputs(target=ADOPTED.target)[2], ADOPTED, TESTED)

    def match(self, seasons, option, settings):
        result = simulate(seasons, [replace(option, hot=0.9), option])
        for year, _, _, forecasts in walk(self.data, self.players, settings):
            margin, p = (x[:, 1] for x in result[year])
            np.testing.assert_allclose(margin, [f[0] - f[1] for f in forecasts], atol=1e-9)
            np.testing.assert_allclose(p, [f[3] for f in forecasts], atol=1e-9)

    def test_every_alternative_is_blind_to_later_results(self):
        late = f"{YEARS[-1] - 1}-12-10"
        changed = inputs(late)[2]
        options = [
            Options(trust="full"), Options(trust="roster", fade=60),
            Options(hot=0.6, skill=0.0), Options(two=0.2, free=0.4),
            Options(drift=0.001), Options(cap=15),
        ]
        cutoff = np.datetime64(late).astype("datetime64[D]").astype(int) + 719163
        for option in options:
            a, b = (simulate(s, [option]) for s in (self.seasons, changed))
            for year in YEARS:
                known = self.seasons[year]["days"] <= cutoff
                # Some processors round the last digit differently between the two runs.
                np.testing.assert_allclose(a[year][0][known], b[year][0][known], rtol=0, atol=1e-9)
            self.assertGreater(np.abs(a[YEARS[-1]][0] - b[YEARS[-1]][0]).max(), 1e-3)

    def test_adaptive_shooting_reduces_to_the_fixed_share(self):
        a = simulate(self.seasons, [Options(), replace(Options(), skill=0.3)])
        for margin, _ in a.values():
            np.testing.assert_allclose(margin[:, 0], margin[:, 1], atol=1e-9)

    def test_filter_without_drift_is_the_ridge_solution(self):
        same = dict(half_life=1e9, box=1.0)
        ridge = simulate(self.seasons, [Options(**same, iterations=3000)])
        filtered = simulate(self.seasons, [Options(**same, iterations=3000, drift=0.0)])
        for year in YEARS:
            np.testing.assert_allclose(ridge[year][0], filtered[year][0], atol=1e-4)

    def test_filter_matches_the_joint_normal_posterior(self):
        n, games, drift, rng = 4, (5.0, 7.0), 0.01, np.random.default_rng(1)
        h, a = np.array([0, 2, 1]), np.array([1, 3, 2])
        days, y = np.array([1, 4, 9]), rng.normal(size=(3, 2))
        f = Filter(n, games, drift)
        zero = np.zeros((1, 2, 3))
        for i, elapsed in enumerate((3, 5, 2)):
            pick = slice(i, i + 1)
            f.add(elapsed, np.ones(1), h[pick], a[pick], y[pick], np.zeros(1), zero)
        prior = rng.normal(size=(2, n))
        option = SimpleNamespace(hot=0, two=0, free=0)
        got = np.concatenate(f.solve(prior, 0, option))
        # The same posterior from the joint covariance of all six observations.
        H = np.zeros((6, 2 * n))
        for i in range(3):
            H[i, [h[i], n + a[i]]] = H[i + 3, [a[i], n + h[i]]] = 1
        when, start = np.r_[days, days], days[0]
        first = np.repeat(1 / np.array(games), n)
        drifted = drift * (np.minimum.outer(when, when) - start)
        S = (H * first) @ H.T + (H @ H.T) * drifted + np.eye(6)
        cross = H * (first + drift * (when - start)[:, None])
        m = prior.ravel()
        want = m + cross.T @ np.linalg.solve(S, np.r_[y[:, 0], y[:, 1]] - H @ m)
        np.testing.assert_allclose(got, want, atol=1e-9)

    def test_trust_favors_priors_that_proved_accurate(self):
        rng = np.random.default_rng(3)
        teams = list(range(60))
        keys = np.array([(t, d, n) for t in teams for d, n in ((0, 0), (1, 1), (5, 5))])
        seasons = {}
        for year in (2010, 2011, 2012):
            new = np.repeat(rng.uniform(0, 1, 60), 3) * (keys[:, 2] > 0)
            target = rng.normal(0, 5, (60, 2))
            seasons[year] = dict(
                teams=teams, keys=keys, informed=True, noise=170.0, target=target,
                makeup=np.c_[new, 1 - new, 1 - new],
                predicted=np.repeat(target, 3, 0)
                + rng.normal(size=(180, 2)) * (2 + 8 * new[:, None]),
            )
        weight = trust(seasons, 2012)
        new, seen = seasons[2012]["makeup"][:, 0], keys[:, 2] > 0
        np.testing.assert_array_equal(weight[:, 0], 1)
        for column in (2, 3):
            steady = weight[seen & (new < 0.3), column].mean()
            self.assertGreater(steady, 1.5 * weight[seen & (new > 0.7), column].mean())
        # The first two informed seasons have too little history to learn from.
        np.testing.assert_array_equal(trust(seasons, 2011), 1)

    def test_interval_covers_a_constant_gain(self):
        low, high = interval(np.full(50, 0.2), np.repeat(range(10), 5))
        self.assertAlmostEqual(low, 0.2)
        self.assertAlmostEqual(high, 0.2)
