"""Opponent-adjusted offense, defense, pace and forecasts. No external ratings inputs."""

from dataclasses import dataclass, replace
from datetime import date
from math import erf, sqrt
from typing import NamedTuple

import numpy as np

from . import style
from .travel import trip


class Game(NamedTuple):
    id: int
    day: str
    home: int
    away: int
    neutral: bool
    hs: int
    av: int
    poss: float | None
    minutes: int
    source: str
    # Points from threes above an average make rate on the same attempts.
    hot_home: float = 0
    hot_away: float = 0
    # The same for free throws.
    free_home: float = 0
    free_away: float = 0


class Prior(NamedTuple):
    offense: float = 0
    defense: float = 0
    pace: float = 0
    home_sum: float = 0
    home_count: float = 0
    elo: float = 1500

    @property
    def court(self):
        # A noisy gym-specific deviation needs substantial shrinkage.
        return 3.2 + max(-1.8, min(1.8, self.home_sum / (100 + self.home_count)))


class Team(NamedTuple):
    offense: float
    defense: float
    pace: float
    court: float

    @property
    def net(self):
        return self.offense - self.defense


class Forecast(NamedTuple):
    home: float
    away: float
    pace: float
    probability: float

    @property
    def margin(self):
        return self.home - self.away


def probability(margin, sigma):
    return 0.5 * (1 + erf(margin / (sigma * sqrt(2))))


@dataclass
class Ratings:
    teams: dict[int, Team]
    mean: float
    pace: float
    sigma: float
    # Extra home points when both teams share a conference.
    leagues: dict | None = None
    league_edge: float = 0
    # Points per unit of extra travel, and where each team is based.
    travel_edge: float = 0
    bases: dict | None = None

    def edge(self, home, away, neutral=False, travel=None):
        """Venue points for the home side. Without a known trip, assume the visitor
        comes to the home team's base and that neutral sites favor nobody."""
        if travel is None:
            travel = 0
            if self.travel_edge and self.bases and not neutral:
                base = self.bases.get(home)
                travel = trip(base, self.bases.get(away), base)
        points = self.travel_edge * travel
        if neutral:
            return points
        shared = self.leagues and self.leagues[home] == self.leagues[away]
        return points + self.teams[home].court + (self.league_edge if shared else 0)

    def predict(self, home, away, neutral=False, travel=None):
        if home == away or home not in self.teams or away not in self.teams:
            raise ValueError("Choose two different teams in this season.")
        h, a = self.teams[home], self.teams[away]
        pace = h.pace + a.pace - self.pace
        edge = self.edge(home, away, neutral, travel)
        hs = (h.offense + a.defense - self.mean) * pace / 100 + edge / 2
        av = (a.offense + h.defense - self.mean) * pace / 100 - edge / 2
        return Forecast(
            hs, av, pace, probability(hs - av, self.sigma * sqrt(pace / self.pace))
        )

    def bracket(self, seeds):
        """Exact neutral-court advancement probabilities in a fixed seeded bracket."""
        size = len(seeds)
        if (
            size not in (4, 8, 16, 32, 64)
            or len(set(seeds)) != size
            or not set(seeds) <= self.teams.keys()
        ):
            raise ValueError("Choose 4, 8, 16, 32 or 64 distinct ranked teams.")
        order = [1, 2]
        while len(order) < size:
            order = [s for j in order for s in (j, 2 * len(order) + 1 - j)]
        groups = [[seeds[i - 1]] for i in order]
        chance = {i: [1.0] for i in seeds}
        while len(groups) > 1:
            for left, right in zip(groups[::2], groups[1::2]):
                win = {i: 0.0 for i in left + right}
                for i in left:
                    for j in right:
                        meet = chance[i][-1] * chance[j][-1]
                        p = self.predict(i, j, True).probability
                        win[i] += meet * p
                        win[j] += meet * (1 - p)
                for i, p in win.items():
                    chance[i].append(p)
            groups = [a + b for a, b in zip(groups[::2], groups[1::2])]
        return [
            {"id": i, "seed": n, "rounds": chance[i][1:]}
            for n, i in enumerate(seeds, 1)
        ]


@dataclass(frozen=True)
class Settings:
    half_life: float = 95
    regression: float = 4
    carry: float = 0.9
    pace_regression: float = 10
    # The defaults above and below reproduce the original score-only model.
    hot: float = 0  # Share of three-point variance removed from scoring.
    free: float = 0  # The same for free throws.
    roster: bool = False  # Player-informed priors replace the plain carryover.
    target: float = 1.5  # Shrinkage, in games, of the ratings those priors predict.
    style: bool = False  # Learned correction for how teams score and defend.
    travel: bool = False  # That correction also learns from distance traveled.
    early: float = 2.0  # Games over which its early terms fade.
    memory: float = 0.8  # Weight of each earlier season's lessons against the next.


ORIGINAL = Settings()
# The first player-informed model, before its assumptions were tested jointly.
PREVIOUS = Settings(regression=6, hot=0.3, roster=True)
# See ASSUMPTIONS.md for how each of these was chosen and how much it matters.
TESTED = Settings(regression=6, hot=0.4, free=0.2, roster=True, target=0.7)
# The first model with the style correction.
STYLED = replace(TESTED, style=True)
# The live model. docs/EXPERIMENTS.md lists what else was tried.
CURRENT = replace(STYLED, travel=True, early=1.0, memory=0.9)


class Season:
    """Prepare immutable game arrays once. Every fit gets an explicit prefix cutoff."""

    def __init__(
        self,
        games,
        teams,
        prior,
        base=(103.0, 68.0, 11.0),
        settings=ORIGINAL,
        updates=(),
        counts=None,
        blend=None,
        travel=None,
        bases=None,
    ):
        self.games = games
        self.teams = sorted(teams)
        self.base = base
        self.settings = settings
        self.prior = {t: prior.get(t, Prior()) for t in self.teams}
        self.court = np.array([p.court for p in self.prior.values()])
        self.start = np.array([p[:3] for p in self.prior.values()], dtype=float)
        idx = {t: i for i, t in enumerate(self.teams)}
        # Each update is [day ordinal, team, offense prior, defense prior, lineup]
        # and only uses box scores through that day.
        self.updates = [u for u in updates if u[1] in idx]
        self.update_days = np.array([u[0] for u in self.updates], dtype=int)
        self.update_team = np.array([idx[u[1]] for u in self.updates], dtype=int)
        self.update_values = np.array([u[2:] for u in self.updates]).reshape(-1, 3)
        if np.any(np.diff(self.update_days) < 0):
            raise ValueError("Roster updates must be in date order")
        self.dates = np.array([date.fromisoformat(g.day).toordinal() for g in games])
        if np.any(np.diff(self.dates) < 0):
            raise ValueError("Games must be in date order")
        self.home = np.array([idx[g.home] for g in games], dtype=int)
        self.away = np.array([idx[g.away] for g in games], dtype=int)
        self.quality = np.array(
            [{"plays": 1.0, "box": 0.9, "missing": 0.0}[g.source] for g in games]
        )
        trips = np.array([g.poss or 68 for g in games])
        self.tempo = trips * 40 / np.array([g.minutes for g in games])
        edge = np.where([g.neutral for g in games], 0, self.court[self.home])
        self.h = (np.array([g.hs for g in games]) - edge / 2) * 100 / trips
        self.a = (np.array([g.av for g in games]) + edge / 2) * 100 / trips
        threes = np.array([[g.hot_home, g.hot_away] for g in games]).reshape(-1, 2)
        frees = np.array([[g.free_home, g.free_away] for g in games]).reshape(-1, 2)
        self.hot = (settings.hot * threes + settings.free * frees).T * 100 / trips
        self.neutral = np.array([g.neutral for g in games], dtype=bool)
        self.leagues = (
            {t: v[1] for t, v in teams.items()} if isinstance(teams, dict) else None
        )
        self.blend = blend
        self.styles = None
        self.bases = bases
        self.travel = np.zeros(len(games)) if travel is None else np.asarray(travel, float)
        if settings.style:
            self.styles, boxed = style.measure(counts or [None] * len(games), trips)
            self.boxed = self.quality * boxed

    def known_rosters(self, now):
        """Priors and lineup corrections from box scores through one date."""
        start, lineup = self.start, np.zeros(len(self.teams))
        n = self.update_days.searchsorted(now, side="right")
        if n:
            start = start.copy()
            # Later rows overwrite earlier ones for the same team.
            start[self.update_team[:n], :2] = self.update_values[:n, :2]
            lineup[self.update_team[:n]] = self.update_values[:n, 2]
            lineup -= lineup.mean()
        return start, lineup

    def solve(self, through):
        """Efficiency ratings before any style correction, as arrays by team."""
        now = date.fromisoformat(through).toordinal()
        n = self.dates.searchsorted(now, side="right")
        cfg = self.settings
        # Exponential time decay and lighter weight for estimated trips.
        weight = self.quality[:n] * np.exp2((self.dates[:n] - now) / cfg.half_life)
        home, away = self.home[:n], self.away[:n]
        h, a, tempo = self.h[:n], self.a[:n], self.tempo[:n]
        mean0, pace0, _ = self.base
        # League intercepts get a 200-game baseline from the preceding season.
        mean = (200 * mean0 + np.sum(weight * (h + a) / 2)) / (200 + weight.sum())
        pace = (200 * pace0 + np.sum(weight * tempo)) / (200 + weight.sum())
        start, lineup = self.known_rosters(now)
        off0, def0, pace_prior = start.T
        attack, defense, speed = off0, def0, pace_prior
        if n:
            # Hot or cold shooting from three or the line says less about the next
            # game. Remove part of that noise without moving the league scoring level.
            hot_h, hot_a = self.hot[:, :n]
            level = np.sum(weight * (hot_h + hot_a) / 2) / max(weight.sum(), 1e-9)
            h, a = h - hot_h + level, a - hot_a + level

            # Alternating ridge updates. Fit scoring against opponent defense,
            # points allowed against opponent offense and pace against both teams.
            def combine(x, y):
                return np.bincount(
                    home, weight * x, minlength=len(self.teams)
                ) + np.bincount(away, weight * y, minlength=len(self.teams))

            counts = combine(1, 1)
            reg = cfg.regression
            preg = cfg.pace_regression
            off_raw = combine(h - mean, a - mean) + reg * off0
            def_raw = combine(a - mean, h - mean) + reg * def0
            pace_raw = combine(tempo - pace, tempo - pace) + preg * pace_prior

            def opponents(x):
                return combine(x[away], x[home])

            for _ in range(20):
                attack = (off_raw - opponents(defense)) / (counts + reg)
                defense = (def_raw - opponents(attack)) / (counts + reg)
                # Damp the symmetric pace update to avoid oscillation.
                speed = (speed + (pace_raw - opponents(speed)) / (counts + preg)) / 2
            # The two scoring effects can trade a common offset. Center equally.
            shift = np.sum((attack - defense) * counts) / (2 * max(counts.sum(), 1))
            attack = attack - shift
            defense = defense + shift
        attack, defense = attack + lineup / 2, defense - lineup / 2
        played = np.bincount(np.r_[home, away], minlength=len(self.teams))
        columns = None
        if self.styles is not None:
            columns = style.adjusted(
                self.styles[:n], weight * (self.boxed[:n] > 0), home, away,
                self.neutral[:n], len(self.teams),
            )
        return attack, defense, speed, float(mean), float(pace), played, columns

    def table(self, solved, corrected=True):
        """Named ratings, moved by the learned style correction unless told not to."""
        attack, defense, speed, mean, pace, played, columns = solved
        court, league, travel = self.court, 0.0, 0.0
        if corrected and self.blend and columns is not None:
            home, early_home, league, scale, early_scale = self.blend[: style.TERMS]
            if self.settings.travel:
                travel = self.blend[-1]
            early = np.exp(-played / self.settings.early)
            shift = (attack - defense) * (scale + early_scale * early)
            shift = shift + columns @ self.blend[style.TERMS : style.TERMS + 2 * style.K]
            # Split evenly so that projected totals do not move.
            shift = (shift - shift.mean()) / 2
            attack, defense = attack + shift, defense - shift
            court = court + home + early_home * early
        teams = {
            t: Team(
                float(mean + attack[i]),
                float(mean + defense[i]),
                float(pace + speed[i]),
                float(court[i]),
            )
            for i, t in enumerate(self.teams)
        }
        return Ratings(
            teams, mean, pace, self.base[2], self.leagues, float(league),
            float(travel), self.bases,
        )

    def fit(self, through):
        return self.table(self.solve(through))

    def evidence(self, solved, games):
        """What the correction could have used to forecast these games, one row each."""
        attack, defense, speed, _, pace, played, columns = solved
        h, a = self.home[games], self.away[games]
        trips = (speed[h] + speed[a] + pace) / 100
        net, early = attack - defense, np.exp(-played / self.settings.early)
        host = ~self.neutral[games] * 1.0
        same = [
            bool(self.leagues) and self.leagues[self.teams[i]] == self.leagues[self.teams[j]]
            for i, j in zip(h, a)
        ]
        rows = np.c_[
            host, host * early[h], host * same,
            (net[h] - net[a]) * trips,
            (net[h] * early[h] - net[a] * early[a]) * trips,
            (columns[h] - columns[a]) * trips[:, None],
        ]
        return np.c_[rows, self.travel[games]] if self.settings.travel else rows
