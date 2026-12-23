"""A fast batched replay for testing the ratings model's assumptions.

It reproduces the production forecasts in replay.py to rounding error, then lets each
assumption vary. Decayed sums are carried from day to day and many settings are solved
together. Research only. The live ratings never import this file.
"""

import math
import pickle
from collections import defaultdict
from dataclasses import dataclass
from datetime import date

import duckdb
import numpy as np

from . import roster, spreads
from .build import DATABASE
from .ratings import Season
from .replay import RESULTS_ONLY, THREE_RATE, load_games
from .roster import FIRST, STAGES, N, Rosters, load_players


@dataclass(frozen=True)
class Options:
    """Defaults equal PREVIOUS in ratings.py plus the constants written into it.

    That was the live model when the assumptions were tested, so gains refer to it.
    """

    half_life: float = 95
    offense: float = 6  # Preseason weight in games, by side.
    defense: float = 6
    hot: float = 0.3  # Share of unusual three-point scoring removed.
    # Share removed from a team's own sustained shooting level. None copies `hot`.
    skill: float | None = None
    two: float = 0  # The same adjustment for two-pointers and free throws.
    free: float = 0
    start: str = "players"  # "players", "program" (no box scores) or "carry"
    carry: float = 0.9
    # How far the preseason weight varies by team. See trust().
    trust: str = "fixed"
    fade: float = math.inf  # Half-life of the preseason weight in days.
    lineup: float = 1
    pace_games: float = 10
    pace_keep: float = 0.55
    league_games: float = 200
    box: float = 0.9
    cap: float = math.inf  # Largest margin that counts in full.
    home: float = 3.2
    home_games: float = 100
    home_cap: float = 1.8
    home_keep: float = 0.75
    sigma_games: float = 2000
    iterations: int = 20
    # Games of shrinkage in the season-long ratings that starting levels learn to
    # predict. This is baked into prepare(), so each value needs its own inputs.
    target: float = RESULTS_ONLY.regression
    # Daily variance of true strength relative to one game's noise. This replaces the
    # half-life with a random walk filtered exactly (Kalman).
    drift: float | None = None

    @property
    def batch(self):
        """Settings that must match for two options to share the same weights."""
        return (
            self.half_life, self.box, self.cap, self.iterations, self.drift, self.target
        )


RATES = np.array([THREE_RATE, 0.49, 0.70])
WORTH = np.array([3, 2, 1])
TRUST = ("fixed", "stage", "roster", "full")


def gamma_fit(z, y, steps=25):
    """Log-linear expected value of squared errors, by ridge-stabilized IRLS."""
    beta = np.zeros(z.shape[1])
    beta[0] = math.log(y.mean())
    penalty = np.eye(len(beta))
    penalty[0, 0] = 0
    for _ in range(steps):
        mu = np.exp(np.clip(z @ beta, -10, 10))
        beta = beta + np.linalg.solve(
            z.T @ z + penalty, z.T @ (y / mu - 1) - penalty @ beta
        )
    return beta


def trust(seasons, year):
    """Preseason weight multipliers learned from how wrong earlier priors proved.

    The Bayes weight of a prior, in games, is one game's noise variance divided by the
    prior's own error variance. "full" uses that ratio directly, relative to six games.
    "stage" lets only games played matter and "roster" adds roster makeup, both scaled
    so the typical weight is unchanged.
    """
    s = seasons[year]
    result = np.ones((len(s["keys"]), len(TRUST)))
    past = [seasons[y] for y in seasons if y < year and seasons[y]["informed"]]
    if len(past) < 2:
        return result

    def describe(q, wide):
        n = q["keys"][:, 2]
        base = np.c_[np.ones(len(n)), n == 0, np.log1p(n)]
        return np.c_[base, q["makeup"]] if wide else base

    rows, errors, noise = [], [], []
    for q in past:
        pick = np.isin(q["keys"][:, 2], STAGES)
        index = [q["teams"].index(t) for t in q["keys"][pick, 0]]
        rows.append((q, pick))
        errors.append(((q["target"][index] - q["predicted"][pick]) ** 2).mean(1))
        noise.append(q["noise"])
    errors, noise = np.concatenate(errors), np.mean(noise)
    # Each target is itself measured from about thirty noisy games.
    floor = noise / 30
    for column, wide in ((1, False), (2, True), (3, True)):
        beta = gamma_fit(np.vstack([describe(q, wide)[p] for q, p in rows]), errors)
        spread = np.maximum(np.exp(describe(s, wide) @ beta) - floor, 2.0)
        typical = max(errors.mean() - floor, 2.0)
        result[:, column] = noise / spread / 6 if column == 3 else typical / spread
    return result


def prepare(path, last=2027, changes=None):
    """Write everything that does not depend on Options. About 25 seconds.

    Changes replace constants in roster.py, or RESULTS_ONLY here, for this process.
    """
    for name, value in (changes or {}).items():
        module = globals() if name in globals() else vars(roster)
        if name not in module:
            raise ValueError(f"Unknown roster setting {name}")
        module[name] = value
    with duckdb.connect(str(DATABASE), read_only=True) as db:
        db.execute("set threads=2; set enable_progress_bar=false")
        data = {y: r for y, r in load_games(db).items() if y <= last}
        players = {y: p for y, p in load_players(db).items() if y <= last}
        lines = dict(
            db.execute("""select game_id,home_team_spread from plays
            where game_play_number=1 and game_spread_available and abs(home_team_spread)<60""").fetchall()
        )
        shots = {
            (g, t): x
            for g, t, *x in db.execute("""
            select game_id,team_id,three_point_field_goals_made,three_point_field_goals_attempted,
                   field_goals_made-three_point_field_goals_made,
                   field_goals_attempted-three_point_field_goals_attempted,
                   free_throws_made,free_throws_attempted
            from team_boxes where season>=2008 and field_goals_attempted>0""").fetchall()
            if None not in x
        }
    seasons = {}
    rosters = Rosters(players)
    for year, record in sorted(data.items()):
        seasons[year] = season_inputs(year, record, rosters, players, shots, lines)
    with open(path, "wb") as f:
        pickle.dump(seasons, f)
    return path


def season_inputs(year, record, rosters, players, shots=None, lines=None):
    """Advance the roster model by one season and keep what a replay needs."""
    games, schools = record["games"], record["schools"]
    informed = rosters.events(year, schools)
    keys, lineup = rosters.lineup
    end = Season(games, schools, {}, settings=RESULTS_ONLY)
    fit = end.fit(games[-1].day)
    target = {
        t: (r.offense - fit.mean, r.defense - fit.mean) for t, r in fit.teams.items()
    }
    # One game's scoring noise around season-long strengths.
    off = np.array([fit.teams[t].offense for t in end.teams])
    dfn = np.array([fit.teams[t].defense for t in end.teams])
    used = end.quality > 0
    miss = np.r_[
        end.h - off[end.home] - dfn[end.away] + fit.mean,
        end.a - off[end.away] - dfn[end.home] + fit.mean,
    ][np.r_[used, used]]
    noise = (miss @ miss) / max(len(miss) - 2 * len(end.teams), 1)
    counts = np.zeros((len(games), 2, 6))
    for i, g in enumerate(games):
        pair = [(shots or {}).get((g.id, t)) for t in (g.home, g.away)]
        if None not in pair:
            counts[i] = pair
    # Replays need forecasts only for spread matching, so pass placeholder values.
    matched = spreads.collect(
        year, {**record, "forecasts": [(0, 0)] * len(games)}, lines or {}, {}
    )
    # Newcomers, returners and proven minutes on the current roster.
    result = {
        "teams": end.teams,
        "ids": np.array([g.id for g in games]),
        "days": end.dates,
        "home": end.home,
        "away": end.away,
        "neutral": np.array([g.neutral for g in games]),
        "source": np.array([g.source for g in games]),
        "score": np.array([[g.hs, g.av] for g in games], dtype=float),
        "trips": np.array([g.poss or 68 for g in games], dtype=float),
        "tempo": end.tempo,
        "threes": np.array([[g.hot_home, g.hot_away] for g in games], dtype=float),
        "shots": counts,
        "informed": informed is not None,
        "boxes": year in players,
        "keys": keys,
        "makeup": rosters.rows[year][1][:, [15 + N, 15 + N + 3, 15 + N + 5]],
        "predicted": rosters.predicted if informed else np.zeros((len(keys), 2)),
        "lineup": lineup,
        "target": np.array([target[t] for t in end.teams]),
        "noise": noise,
        "line": np.array([m[2] if m[2] is not None else np.nan for m in matched]),
        "torvik": np.array([m[3] if m[3] is not None else np.nan for m in matched]),
    }
    rosters.learn(year, _Untrained, None, target)
    return result


class _Untrained:
    # The lineup correction depends on forecasts, so simulate() learns it instead.
    updates = ()


def shooting_priors(seasons, year):
    """Attempts of shrinkage for three-point skill, by side, from earlier seasons."""
    found = []
    for y, s in seasons.items():
        if y >= year:
            continue
        n = len(s["teams"])
        for side in (0, 1):
            made, tried = team_shots(s, slice(None), n)[side]
            ok = tried > 200
            if ok.sum() < 30:
                continue
            p = made[ok] / tried[ok]
            level = made[ok].sum() / tried[ok].sum()
            luck = np.mean(level * (1 - level) / tried[ok])
            true = max(np.mean((p - level) ** 2) - luck, 1e-5)
            found.append((side, level * (1 - level) / true))
    if len({side for side, _ in found}) < 2:
        return 500.0, 1500.0
    return tuple(float(np.median([k for i, k in found if i == j])) for j in (0, 1))


def team_shots(s, pick, n):
    """Three-pointers made and tried by each offense, then against each defense."""
    h, a, x = s["home"][pick], s["away"][pick], s["shots"][pick]
    made = [np.bincount(h, x[:, i, 0], n) + np.bincount(a, x[:, 1 - i, 0], n) for i in (0, 1)]
    tried = [np.bincount(h, x[:, i, 1], n) + np.bincount(a, x[:, 1 - i, 1], n) for i in (0, 1)]
    return list(zip(made, tried))


def simulate(seasons, options):
    """Walk forward through every season. All options must share one batch key.

    Returns {year: (predicted home margin, home win probability)}, each games x options.
    """
    if len({o.batch for o in options}) != 1:
        raise ValueError("Options must share a batch key.")
    first, C = options[0], len(options)
    if first.drift is not None and C > 1:
        raise ValueError("Filtered options run one at a time.")

    def par(name):
        return np.array([getattr(o, name) for o in options], dtype=float)

    reg = np.stack([par("offense"), par("defense")])
    hot = par("hot")
    skill = np.array([o.hot if o.skill is None else o.skill for o in options])
    adaptive = [o.skill is not None for o in options]
    other = np.stack([par("two"), par("free")])
    fade, home_base = par("fade"), par("home")
    level_of = np.array([TRUST.index(o.trust) for o in options])
    # Pace depends on few settings, so solve each distinct combination once.
    pace_keys = [(o.pace_games, o.league_games, o.pace_keep) for o in options]
    distinct = sorted(set(pace_keys))
    pick = np.array([distinct.index(k) for k in pace_keys])
    pace_games, league_games, pace_keep = np.array(distinct).T

    result = {}
    last = None
    for year, s in sorted(seasons.items()):
        n, teams = len(s["teams"]), s["teams"]
        idx = {t: i for i, t in enumerate(teams)}
        if last != year - 1:
            carry = {}
            mean0, sigma = np.full(C, 103.0), np.full(C, 11.0)
            pace0 = np.full(len(distinct), 68.0)
            xx, xy = np.zeros((C, 2, 2)), np.zeros((C, 2))
        blank = (np.zeros((2, C)), np.zeros(len(distinct)), np.zeros(C), np.zeros(C))
        before = [carry.get(t, blank) for t in teams]
        prior = np.array([b[0] for b in before]).transpose(1, 0, 2)  # side, team, option
        speed0 = np.array([b[1] for b in before])
        home_sum = np.array([b[2] for b in before])
        home_count = np.array([b[3] for b in before])
        limit = par("home_cap")
        gym = np.clip(home_sum / (par("home_games") + home_count), -limit, limit)
        court = home_base + gym

        # Dated roster updates. Row order breaks same-day ties as production does.
        keys = s["keys"]
        team_row = np.array([idx[t] for t in keys[:, 0]])
        multiplier = trust(seasons, year)[:, level_of] if s["informed"] else None
        scale = np.ones((n, C))
        uses = np.array([o.start != "carry" for o in options])
        full = np.array([o.start == "players" for o in options])
        slopes = np.zeros((C, 2))
        for c in range(C):
            if xx[c].any():
                d = np.sqrt(np.diag(xx[c]) + 1e-9)
                slopes[c] = (
                    np.linalg.solve(xx[c] / np.outer(d, d) + 1e-3 * np.eye(2), xy[c] / d) / d
                )
        shift = s["lineup"] @ slopes.T  # rows x options
        current = np.zeros((n, C))
        predicted = np.round(s["predicted"], 4)
        dated = np.flatnonzero(keys[:, 2] > 0)
        if s["informed"]:
            for i in np.flatnonzero(keys[:, 2] == 0):
                prior[:, team_row[i]] = np.where(uses, predicted[i][:, None], prior[:, team_row[i]])
                scale[team_row[i]] = np.where(uses, multiplier[i], 1)
            order = np.lexsort(
                (predicted[dated, 1], predicted[dated, 0], keys[dated, 0], keys[dated, 1])
            )
            dated_sorted = dated[order]
        else:
            dated_sorted = dated[:0]
        learn_rows = dated[np.argsort(keys[dated, 1], kind="stable")]
        next_update = next_learn = 0
        facts, used_shift = np.zeros((n, 2)), np.zeros((n, C))

        # One observation per offense: scorer, defender, efficiency, venue sign.
        margin = s["score"][:, 0] - s["score"][:, 1]
        extra = np.sign(margin) * np.maximum(np.abs(margin) - first.cap, 0) / 2
        score = s["score"] - np.c_[extra, -extra]
        per = 100 / s["trips"]
        quality = np.select([s["source"] == "plays", s["source"] == "box"], [1.0, first.box], 0.0)
        luck = np.zeros((len(per), 2, 3))
        luck[..., 0] = s["threes"]
        shots = s["shots"]
        for j in (1, 2):
            luck[..., j] = WORTH[j] * (shots[..., 2 * j] - RATES[j] * shots[..., 2 * j + 1])

        M = np.zeros((n, n))
        points = np.zeros((2, n))  # scored, allowed
        venue = np.zeros((2, n, C))
        lucky = np.zeros((2, n, 3))
        volume = np.zeros((n, n))  # value of threes tried, offense x defense
        shot_sums = np.zeros((2, 2, n))
        tempo = np.zeros(n)
        weight_sum = score_sum = 0.0
        filtered = Filter(n, reg[:, 0], first.drift) if first.drift is not None else None
        if any(adaptive):
            shrink = shooting_priors(seasons, year)

        G = len(margin)
        out_margin, out_probability = np.zeros((G, C)), np.zeros((G, C))
        residual, residual_count = np.zeros((n, C)), np.zeros(n)
        starts = np.flatnonzero(np.r_[True, np.diff(s["days"]) != 0])
        blocks = list(zip(starts, np.r_[starts[1:], G]))
        opening = s["days"][0]
        now = None
        for b in range(len(blocks) + 1):
            # Each table stops the day before its games. The final one closes the season.
            cutoff = s["days"][blocks[b][0]] - 1 if b < len(blocks) else s["days"][-1]
            if b:
                z = 0.5 ** ((cutoff - now) / first.half_life)
                for total in (M, points, venue, lucky, volume, tempo):
                    total *= z
                weight_sum, score_sum = weight_sum * z, score_sum * z
                i, j = blocks[b - 1]
                h, a = s["home"][i:j], s["away"][i:j]
                w = quality[i:j] * 0.5 ** ((cutoff - s["days"][i:j]) / first.half_life)
                away_game = ~s["neutral"][i:j]
                for side, (o, d) in enumerate(((h, a), (a, h))):
                    y = score[i:j, side] * per[i:j]
                    e = (side - 0.5) * court[h] * (away_game * per[i:j])[:, None]
                    f = luck[i:j, side] * per[i:j, None]
                    np.add.at(M, (o, d), w)
                    np.add.at(volume, (o, d), w * 3 * shots[i:j, side, 1] * per[i:j])
                    for k, t in ((0, o), (1, d)):
                        points[k] += np.bincount(t, w * y, n)
                        np.add.at(venue[k], t, w[:, None] * e)
                        np.add.at(lucky[k], t, w[:, None] * f)
                    tempo += np.bincount(o, w * s["tempo"][i:j], n)
                    score_sum += w @ y / 2
                weight_sum += w.sum()
                if filtered:
                    filtered.add(
                        cutoff - now, quality[i:j], h, a, score[i:j] * per[i:j, None],
                        court[h, 0] * away_game * per[i:j], luck[i:j] * per[i:j, None, None],
                    )
                if any(adaptive):
                    for side, pair in enumerate(team_shots(s, slice(i, j), n)):
                        shot_sums[side] += pair
            elif filtered:
                filtered.now = cutoff
            now = cutoff
            league = league_games[pick]
            mean = (league * mean0 + score_sum) / (league + weight_sum)
            pace = (league_games * pace0 + tempo.sum() / 2) / (league_games + weight_sum)
            while next_update < len(dated_sorted) and keys[dated_sorted[next_update], 1] <= now:
                r = dated_sorted[next_update]
                t = team_row[r]
                prior[:, t] = np.where(full, predicted[r][:, None], prior[:, t])
                scale[t] = np.where(full, multiplier[r], scale[t])
                current[t] = np.round(shift[r], 4) * uses
                next_update += 1
            counts = M.sum(1)
            weight = reg[:, None] * scale * 0.5 ** ((now - opening) / fade)
            attack, defense = prior[0], prior[1]
            speed = speed0
            if b:
                removed = lucky[..., 0, None] * hot + lucky[..., 1:] @ other
                if any(adaptive):
                    own, allowed = (
                        (m - THREE_RATE * t) / (t + k)
                        for (m, t), k in zip(shot_sums, shrink)
                    )
                    usual = np.stack([
                        own * volume.sum(1) + volume @ allowed,
                        volume.T @ own + allowed * volume.sum(0),
                    ])
                    removed = removed + usual[..., None] * np.where(adaptive, skill - hot, 0)
                level = removed[0].sum(0) / 2 / max(weight_sum, 1e-9)
                if filtered:
                    attack, defense = filtered.solve(prior[..., 0], level[0] - mean[0], options[0])
                    attack, defense = attack[:, None], defense[:, None]
                else:
                    raw = points[..., None] + venue - removed + (level - mean) * counts[:, None]
                    raw = raw + weight * prior
                    bottom = counts[:, None] + weight
                    for _ in range(first.iterations):
                        attack = (raw[0] - M @ defense) / bottom[0]
                        defense = (raw[1] - M @ attack) / bottom[1]
                pace_raw = tempo[:, None] - counts[:, None] * pace + pace_games * speed0
                for _ in range(first.iterations):
                    speed = (speed + (pace_raw - M @ speed) / (counts[:, None] + pace_games)) / 2
                center = ((attack - defense) * counts[:, None]).sum(0) / (2 * max(counts.sum(), 1))
                attack, defense = attack - center, defense + center
            lift = (current - current.mean(0)) * par("lineup")
            attack, defense = attack + lift / 2, defense - lift / 2
            if b == len(blocks):
                break
            i, j = blocks[b]
            h, a = s["home"][i:j], s["away"][i:j]
            neutral = s["neutral"][i:j]
            trips = (speed[h] + speed[a] + pace)[:, pick]
            net = attack - defense
            guess = (net[h] - net[a]) * trips / 100 + court[h] * ~neutral[:, None]
            out_margin[i:j] = guess
            out_probability[i:j] = normal(guess / (sigma * np.sqrt(trips / pace[pick])))
            miss = margin[i:j, None] - guess
            np.add.at(residual, h[~neutral], (miss + gym[h])[~neutral])
            residual_count += np.bincount(h[~neutral], minlength=n)

            # Learn the lineup correction for next season from this one's errors.
            if s["informed"] and year >= FIRST + 1:
                while next_learn < len(learn_rows) and keys[learn_rows[next_learn], 1] < s["days"][i]:
                    r = learn_rows[next_learn]
                    facts[team_row[r]] = s["lineup"][r]
                    used_shift[team_row[r]] = shift[r]
                    next_learn += 1
                x = (facts[h] - facts[a])[:, None] * trips[..., None] / 100
                error = miss + (used_shift[h] - used_shift[a]) * trips / 100
                xx += np.einsum("gci,gcj->cij", x, x)
                xy += np.einsum("gci,gc->ci", x, error)

        result[year] = out_margin, out_probability
        keep = par("home_keep")
        total = home_sum * keep + residual
        count = home_count * keep + residual_count[:, None]
        end = np.stack([attack, defense]) * par("carry")
        carry = {
            t: (end[:, i], speed[i] * pace_keep, total[i], count[i]) for t, i in idx.items()
        }
        strength = par("sigma_games")
        error = ((margin[:, None] - out_margin) ** 2).sum(0)
        sigma = np.sqrt((error + strength * sigma**2) / (G + strength))
        mean0, pace0, last = mean, pace, year
    return result


def normal(z):
    return 0.5 * (1 + np.vectorize(math.erf, otypes=[float])(z / math.sqrt(2)))


class Filter:
    """Exact Bayes updates when team strengths drift between games.

    Every input is linear, so the filter tracks how the estimate responds to each one:
    the starting levels, raw scoring, venue, league average and shooting luck. New
    roster information can then replace the starting level at any date.
    """

    def __init__(self, n, games, drift):
        self.n, self.drift = n, drift
        self.P = np.diag(np.repeat(1 / np.asarray(games), n))
        self.X = np.hstack([np.eye(2 * n), np.zeros((2 * n, 6))])

    def add(self, elapsed, quality, h, a, y, edge, luck):
        n = self.n
        # Drift through game day, observe, then drift to the forecast date.
        ok = quality > 0
        if ok.any():
            o, d = np.r_[h[ok], a[ok]], n + np.r_[a[ok], h[ok]]
            known = np.zeros((len(o), self.X.shape[1]))
            known[:, -6] = np.r_[y[ok, 0], y[ok, 1]]
            known[:, -5] = np.r_[-edge[ok], edge[ok]] / 2
            known[:, -4] = 1
            known[:, -3:] = np.r_[luck[ok, 0], luck[ok, 1]]
            HP = self.P[o] + self.P[d]
            S = HP[:, o] + HP[:, d] + np.diag(1 / np.r_[quality[ok], quality[ok]])
            K = np.linalg.solve(S, HP)
            self.P -= HP.T @ K
            self.X += K.T @ (known - self.X[o] - self.X[d])
        self.P[np.diag_indices(2 * n)] += self.drift * elapsed

    def solve(self, prior, offset, option):
        x = self.X @ np.r_[
            prior.ravel(), 1, 1, offset, -option.hot, -option.two, -option.free
        ]
        return x[: self.n], x[self.n :]


def run(path, options):
    """Entry point for worker processes."""
    with open(path, "rb") as f:
        seasons = pickle.load(f)
    return {y: (m.astype("f4"), p.astype("f4")) for y, (m, p) in simulate(seasons, options).items()}


def batches(options, size=48):
    groups = defaultdict(list)
    for o in options:
        groups[o.batch].append(o)
    for group in groups.values():
        step = 1 if group[0].drift is not None else size
        for i in range(0, len(group), step):
            yield group[i : i + step]
