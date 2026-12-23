"""Player-informed team priors. Every value is stamped with the last game date it uses.

A season's starting point comes from the program's own past ratings and from last
year's players. After each box score, the players who have actually appeared replace
that guess, and their earlier production follows them between schools. Regression
weights for a season are learned only from seasons that ended before it began.
"""

from collections import defaultdict
from datetime import date

import numpy as np

STATS = "points fga threes fta oreb dreb assists steals blocks turnovers fouls".split()
# One box-score value per player, in the spirit of Game Score.
VALUE = np.array([1, -0.7, 0.2, -0.35, 0.7, 0.3, 0.7, 1, 0.7, -1, -0.3])
N = len(STATS)
STAGES = (0, 1, 2, 3, 4, 5, 6, 8, 10, 13, 17, 22, 30)
PRIOR_MINUTES = 300  # Shrinks a player's earlier rates toward average.
HISTORY = 0.7  # Weight kept by a player's older seasons each year.
RECENT = 0.8  # Per-game decay of playing time in the roster estimate.
LINEUP = 0.7  # Faster decay used to detect players entering or leaving.
PROGRAM = 0.6  # Weight a program's older seasons keep each year.
LAST_SEASON = 0.6  # Weight of last season in current player production.
LINEUP_MINUTES = 100  # Shrinks current player production toward average.
RIDGE = 30.0
SEASON_DECAY = 0.85
KEEP = 7  # Seasons of players saved by freeze().
FIRST = 2009  # First season with a rated predecessor to learn from.


def load_players(db):
    """Player lines by season. Includes non-D-I games, which reveal rosters."""
    if not db.execute(
        "select 1 from duckdb_tables() where table_name='players'"
    ).fetchall():
        return {}
    data = db.execute(f"""
        select p.season, p.game_id, g.game_date::varchar as played, p.team_id, p.athlete_id,
               p.minutes, {",".join(f"coalesce(p.{s},0)::double as {s}" for s in STATS)},
               (g.home_conf is not null and g.away_conf is not null)::int as d1
        from players p join games g using(game_id)
        where g.final and p.athlete_id is not null and p.minutes>0
        order by p.season, p.team_id, g.game_date, p.game_id, p.athlete_id""").fetchnumpy()
    result = {}
    seasons = np.asarray(data["season"])
    stats = np.stack([np.asarray(data[s], dtype=float) for s in STATS], 1)
    for year in np.unique(seasons):
        pick = seasons == year
        result[int(year)] = {
            "game": np.asarray(data["game_id"])[pick].astype(np.int64),
            "day": np.array(
                [date.fromisoformat(d).toordinal() for d in data["played"][pick]]
            ),
            "team": np.asarray(data["team_id"])[pick].astype(np.int64),
            "player": np.asarray(data["athlete_id"])[pick].astype(np.int64),
            "minutes": np.asarray(data["minutes"], dtype=float)[pick],
            "stats": stats[pick],
            "d1": np.asarray(data["d1"])[pick].astype(bool),
        }
    return result


def fit_ridge(x, y, weight):
    center = weight @ x / weight.sum()
    spread = np.sqrt(weight @ (x - center) ** 2 / weight.sum()) + 1e-6
    z = (x - center) / spread
    mean = weight @ y / weight.sum()
    coef = np.linalg.solve(
        z.T @ (weight[:, None] * z) + RIDGE * np.eye(z.shape[1]),
        z.T @ (weight[:, None] * (y - mean)),
    )
    return center, spread, coef, mean


def apply_ridge(model, q):
    center, spread, coef, mean = model
    return (q - center) / spread @ coef + mean


class Rosters:
    """Advance one season at a time: events(year) before learn(year)."""

    def __init__(self, players):
        self.players = players
        self.history = {}  # player -> decayed minutes, stats, team ratings, tenure
        self.program = {}  # team -> decayed offense, defense and weight
        self.last = {}  # team -> (players, minutes) from the previous season
        self.season = {}  # player -> previous season's minutes and value
        self.average = np.zeros(N)
        self.targets = {}
        self.rows = {}
        self.year = None
        self.models = {}  # season -> frozen stage models, see freeze()
        # Accumulated normal equations for the current-lineup correction.
        self.xx, self.xy = np.zeros((2, 2)), np.zeros(2)

    def program_features(self, year, schools):
        """Known before a team's first game."""
        previous = self.targets.get(year - 1, {})
        base = {
            t: self.program[t][:2] / (self.program[t][2] + 0.3)
            for t in schools
            if t in self.program
        }
        members = defaultdict(list)
        for t, (_, conf) in schools.items():
            if t in base:
                members[conf].append(base[t])
        nothing = np.zeros(2)
        result = {}
        for t, (_, conf) in schools.items():
            league = np.mean(members[conf], 0) if members[conf] else nothing
            classes = np.zeros(8)
            if t in self.last:
                ids, minutes = self.last[t]
                for p, share in zip(ids, minutes / minutes.sum()):
                    h = self.history[p]
                    # Seasons on record proxy for remaining eligibility.
                    group = min(int(h[N + 3]), 4) - 1
                    classes[group] += share
                    classes[4 + group] += share * (self.rates(h) @ VALUE)
            result[t] = np.r_[
                previous.get(t, nothing),
                base.get(t, nothing),
                league,
                float(t in previous),
                classes,
            ]
        return result

    def rates(self, h):
        return (h[1 : N + 1] - self.average * h[0]) / (h[0] + PRIOR_MINUTES) * 40

    def describe(self, player, team):
        """Fixed preseason facts about one player."""
        x = np.zeros(N + 7)
        h = self.history.get(player)
        if h is None:
            x[N] = 1
            return x
        known = h[0] / (h[0] + PRIOR_MINUTES)
        x[:N] = self.rates(h)
        x[N + 1 : N + 3] = known * h[N + 1 : N + 3] / h[0]
        x[N + 3] = h[N + 4] == team
        x[N + 4] = h[N + 4] != team
        x[N + 5] = known
        x[N + 6] = min(h[N + 3], 4)
        return x

    def features(self, year, schools):
        """Rows of (team, day, games seen), prior features and lineup features."""
        program = self.program_features(year, schools)
        keys = [(t, 0, 0) for t in schools]
        rows = [np.r_[program[t], np.zeros(N + 12)] for t in schools]
        lineup = [np.zeros((len(schools), 2))]
        box = self.players.get(year)
        if box is None:
            return np.array(keys), np.array(rows), lineup[0]
        edges = np.r_[0, np.flatnonzero(np.diff(box["team"])) + 1, len(box["team"])]
        value = box["stats"] @ VALUE
        average = self.average @ VALUE
        for a, b in zip(edges[:-1], edges[1:]):
            team = int(box["team"][a])
            if team not in schools:
                continue
            who, column = np.unique(box["player"][a:b], return_inverse=True)
            start = np.r_[True, np.diff(box["game"][a:b]) != 0]
            game = np.cumsum(start) - 1
            days = box["day"][a:b][start]
            shape = (len(days), len(who))
            minutes, produced = np.zeros(shape), np.zeros(shape)
            np.add.at(minutes, (game, column), box["minutes"][a:b])
            np.add.at(produced, (game, column), value[a:b])

            def shares(keep):
                total = np.zeros(shape)
                run = np.zeros(shape[1])
                for i, played in enumerate(minutes):
                    run = run * keep + played
                    total[i] = run
                return total / total.sum(1, keepdims=True)

            facts = np.array([self.describe(int(p), team) for p in who])
            mix = shares(RECENT) @ facts
            own = program[team]
            new, stayed = mix[:, N, None], mix[:, N + 3, None]
            x = np.c_[
                np.repeat(own[None], len(days), 0),
                mix,
                new * own[2:4],
                stayed * own[:2],
                new * own[4:5],
            ]
            keys.extend((team, int(d), i) for i, d in enumerate(days, 1))
            rows.extend(x)

            # Current production, shrunk toward last season and the average.
            total = np.cumsum(minutes, 0)
            past = np.array([self.season.get(int(p), (0.0, 0.0)) for p in who])
            rate = (
                np.cumsum(produced, 0)
                - average * total
                + LAST_SEASON * (past[:, 1] - average * past[:, 0])
            ) / (total + LAST_SEASON * past[:, 0] + LINEUP_MINUTES)
            usual = total / total.sum(1, keepdims=True)
            lineup.append(
                np.stack(
                    [
                        200 * (usual * rate).sum(1),
                        200 * ((shares(LINEUP) - usual) * rate).sum(1),
                    ],
                    1,
                )
            )
        return np.array(keys), np.array(rows), np.vstack(lineup)

    def events(self, year, schools):
        """(starting priors, dated updates), or None without two earlier seasons."""
        if self.year is None:
            # Box scores begin before the first season with usable ratings.
            first = year
            while first - 1 in self.players:
                first -= 1
            for earlier in range(first, year):
                self.absorb(earlier, {})
        elif self.year != year - 1:
            raise ValueError("Start a new Rosters after a missing season.")
        keys, rows, lineup = self.features(year, schools)
        self.rows[year] = keys, rows
        self.lineup = keys, lineup
        models = self.models.get(year) or self.stage_models(year)
        # Before opening night a thawed season has no box scores, but its starting priors are known.
        if not models or (year not in self.players and year not in self.models):
            return None
        predicted = np.zeros((len(keys), 2))
        stages = np.searchsorted(STAGES, keys[:, 2], side="right") - 1
        for s in np.unique(stages):
            if s in models:
                used = slice(None) if s else slice(0, 15)
                predicted[stages == s] = apply_ridge(
                    models[s], rows[stages == s][:, used]
                )
        self.predicted = predicted
        shift = lineup @ self.coefficients()
        start, updates = {}, []
        for (team, day, n), prior, extra in zip(keys, predicted, shift):
            entry = [round(float(v), 4) for v in (*prior, extra)]
            if n:
                updates.append([int(day), int(team), *entry])
            else:
                start[int(team)] = entry[:2]
        return start, sorted(updates)

    def stage_models(self, year):
        """{stage: how to turn features into a prior}, from earlier seasons only."""
        past = [y for y in self.rows if FIRST <= y < year and y in self.targets]
        models = {}
        for s in range(len(STAGES)) if past else ():
            x, y, w = [], [], []
            for z in past:
                k, r = self.rows[z]
                pick = k[:, 2] == STAGES[s]
                x.append(r[pick])
                y.extend(self.targets[z].get(int(t), np.zeros(2)) for t in k[pick, 0])
                w.extend([SEASON_DECAY ** (year - 1 - z)] * pick.sum())
            used = slice(None) if s else slice(0, 15)
            if w:
                models[s] = fit_ridge(np.vstack(x)[:, used], np.array(y), np.array(w))
        return models

    def freeze(self, year):
        """Everything needed to rate one coming season, as arrays. Players absent for
        KEEP seasons are dropped and would count as newcomers."""
        if self.year != year - 1:
            raise ValueError("Absorb every season before this one first.")
        recent = [self.players[y]["player"] for y in range(year - KEEP, year) if y in self.players]
        who = sorted(set(np.concatenate(recent).tolist()) & self.history.keys())
        frozen = {
            "year": np.array(year),
            "average": self.average,
            "xx": self.xx,
            "xy": self.xy,
            "history_id": np.array(who),
            "history": np.array([self.history[p] for p in who]),
            "season_id": np.array(list(self.season)),
            "season": np.array(list(self.season.values())),
            "program_id": np.array(list(self.program)),
            "program": np.array(list(self.program.values())),
            "target_id": np.array(list(self.targets[year - 1])),
            "target": np.array(list(self.targets[year - 1].values())),
            "last": np.array(
                [(t, p, m) for t, (ps, ms) in self.last.items() for p, m in zip(ps, ms)]
            ),
        }
        for s, model in self.stage_models(year).items():
            for name, value in zip(("center", "spread", "coef", "mean"), model):
                frozen[f"model{s}_{name}"] = value
        return frozen

    @classmethod
    def thaw(cls, frozen, players):
        """Resume from freeze() with only the coming season's box scores."""
        new, year = cls(players), int(frozen["year"])
        new.year = year - 1
        new.average, new.xx, new.xy = (frozen[k] for k in ("average", "xx", "xy"))
        for name in ("history", "season", "program"):
            rows = zip(frozen[name + "_id"].tolist(), frozen[name])
            setattr(new, name, {i: v for i, v in rows})
        new.targets[year - 1] = dict(zip(frozen["target_id"].tolist(), frozen["target"]))
        rosters = defaultdict(lambda: ([], []))
        for t, p, m in frozen["last"]:
            rosters[int(t)][0].append(int(p))
            rosters[int(t)][1].append(m)
        new.last = {t: (p, np.array(m)) for t, (p, m) in rosters.items()}
        new.models[year] = {
            s: tuple(frozen[f"model{s}_{k}"] for k in ("center", "spread", "coef", "mean"))
            for s in range(len(STAGES))
            if f"model{s}_coef" in frozen
        }
        return new

    def coefficients(self):
        if not self.xx.any():
            return np.zeros(2)
        scale = np.sqrt(np.diag(self.xx) + 1e-9)
        return (
            np.linalg.solve(
                self.xx / np.outer(scale, scale) + 1e-3 * np.eye(2), self.xy / scale
            )
            / scale
        )

    def learn(self, year, season, forecasts, target):
        """Absorb a finished season. Later seasons see it, the current one cannot."""
        keys, lineup = self.lineup
        if year >= FIRST + 1 and season.updates:
            self.learn_lineup(season, forecasts, keys, lineup)
        self.targets[year] = target
        for t, (o, d) in target.items():
            p = self.program.setdefault(t, np.zeros(3))
            self.program[t] = p * PROGRAM + (o, d, 1)
        self.absorb(year, target)

    def learn_lineup(self, season, forecasts, keys, lineup):
        pick = keys[:, 2] > 0
        order = np.argsort(keys[pick, 1], kind="stable")
        dated = list(zip(keys[pick][order], lineup[pick][order]))
        now, used, i = defaultdict(lambda: np.zeros(2)), defaultdict(float), 0
        shift = self.coefficients()
        for g, day, (h, a, pace, *_) in zip(season.games, season.dates, forecasts):
            while i < len(dated) and dated[i][0][1] < day:
                (team, _, _), x = dated[i]
                now[int(team)] = x
                used[int(team)] = x @ shift
                i += 1
            x = (now[g.home] - now[g.away]) * pace / 100
            # Margin error with the correction itself backed out.
            error = g.hs - g.av - h + a + (used[g.home] - used[g.away]) * pace / 100
            self.xx += np.outer(x, x)
            self.xy += x * error

    def absorb(self, year, target):
        """Fold one season of D-I box scores into player histories."""
        self.year = year
        for h in self.history.values():
            h[: N + 3] *= HISTORY
        self.last, self.season = {}, {}
        box = self.players.get(year)
        if box is None or not box["d1"].any():
            return
        d1 = box["d1"]
        stats, minutes = box["stats"][d1], box["minutes"][d1]
        self.average = stats.sum(0) / minutes.sum()
        pairs, index = np.unique(
            np.stack([box["player"][d1], box["team"][d1]], 1),
            axis=0,
            return_inverse=True,
        )
        index = index.ravel()
        played = np.bincount(index, minutes)
        totals = np.stack([np.bincount(index, stats[:, j]) for j in range(N)], 1)
        rosters = defaultdict(lambda: ([], []))
        seen = set()
        for (player, team), m, x in zip(pairs.tolist(), played, totals):
            h = self.history.setdefault(player, np.zeros(N + 5))
            h[0] += m
            h[1 : N + 1] += x
            h[N + 1 : N + 3] += m * np.asarray(target.get(team, (0, 0)))
            h[N + 3] += player not in seen
            h[N + 4] = team
            seen.add(player)
            old = self.season.get(player, (0.0, 0.0))
            self.season[player] = (old[0] + m, old[1] + x @ VALUE)
            rosters[team][0].append(player)
            rosters[team][1].append(m)
        self.last = {t: (p, np.array(m)) for t, (p, m) in rosters.items()}
