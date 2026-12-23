"""How teams score and defend, as a correction to their efficiency ratings.

Two teams with the same efficiency are not equally likely to repeat it. Assisted
baskets, rim attempts, shot mix, free throws, rebounds and blocks carry extra signal.
Each is adjusted for opponents like scoring is, then a ridge regression learns from
earlier seasons' forecast errors how far to move each team. docs/EXPERIMENTS.md has the
tests behind it.
"""

import numpy as np

# Box counts kept per team and game. The last two come from play-by-play.
COUNTS = (
    "field_goals_made field_goals_attempted three_point_field_goals_made "
    "three_point_field_goals_attempted free_throws_made free_throws_attempted "
    "offensive_rebounds defensive_rebounds total_turnovers steals blocks assists"
).split()
# Each is measured for the offense and for the defense facing it, per 100 trips.
COLUMNS = (
    "three-point luck, two-point luck, free throw luck, turnovers, rebounds above average, "
    "threes tried, free throws tried, assists above average, rim luck, rim attempts, "
    "shots blocked, steals allowed"
).split(", ")
K = len(COLUMNS)
# Home edge, early home edge, same-conference home edge, margin scale, early scale.
TERMS = 5
SHRINKAGE = 3.0  # Games of shrinkage in each adjusted column.
RIDGE = 10.0
NOISE = 11.0  # Points of forecast error in one game.
CLIP = 16.0  # Larger misses count for less.
FIRST = 2010  # First season whose forecasts start from player-informed levels.
FEWEST = 20  # Games needed before columns are rated.


def load_counts(db):
    """{game: {team: counts}}. Rim shots are None when play-by-play is incomplete."""
    tables = {
        t for (t,) in db.execute("select table_name from information_schema.tables").fetchall()
    }
    if "team_boxes" not in tables:
        return {}
    rim = {}
    if "plays" in tables:
        rim = {
            (g, t): x
            for g, t, *x in db.execute("""
            select game_id::bigint, team_id::bigint,
                   count(*) filter(shot_family in ('layup','dunk','tip')),
                   count(*) filter(shot_family in ('layup','dunk','tip') and is_made_shot),
                   count(*)
            from plays where season>=2008 and team_id is not null and is_field_goal
            group by 1,2""").fetchall()
        }
    result = {}
    for g, t, *x in db.execute(f"""
        select game_id::bigint, team_id::bigint, {",".join(COUNTS)} from team_boxes
        where season>=2008 and field_goals_attempted>0""").fetchall():
        if None in x[:9]:
            continue
        tried, made, shots = rim.get((g, t), (0, 0, 0))
        known = 0.85 < shots / x[1] < 1.15
        x = [int(v or 0) for v in x]
        result.setdefault(g, {})[t] = [*x, *((tried, made) if known else (None, None))]
    return result


def align(games, counts):
    """One [home, away] pair per game, or None unless both boxes are complete."""
    pairs = []
    for g in games:
        box = counts.get(g.id, {})
        pairs.append(
            [box[g.home], box[g.away]] if g.home in box and g.away in box else None
        )
    return pairs


def measure(pairs, trips):
    """Games x sides x columns per 100 trips. Missing values are NaN."""
    result = np.full((len(pairs), 2, K), np.nan)
    known = np.array([p is not None for p in pairs])
    if not known.any():
        return result, known
    x = np.array([p for p in pairs if p is not None], dtype=float)
    fgm, fga, tpm, tpa, ftm, fta, oreb, dreb, tov, stl, blk, ast, rim, made = (
        np.moveaxis(x, 2, 0)
    )
    result[known] = np.stack(
        [
            3 * (tpm - 0.345 * tpa),
            2 * (fgm - tpm - 0.49 * (fga - tpa)),
            ftm - 0.7 * fta,
            tov,
            oreb - 0.29 * (oreb + dreb[:, ::-1]),
            tpa,
            fta,
            ast - 0.52 * fgm,
            2 * (made - 0.6 * rim),
            rim,
            blk[:, ::-1],
            stl[:, ::-1],
        ],
        2,
    ) * (100 / trips[known])[:, None, None]
    return result, known


def adjusted(values, weight, home, away, neutral, n):
    """Opponent-adjusted columns, teams x (offense then defense), by exact ridge."""
    use = weight > 0
    if use.sum() < FEWEST:
        return np.zeros((n, 2 * K))
    y, w, h, a = values[use], weight[use], home[use], away[use]
    known = np.isfinite(y)
    y = np.where(known, y, 0)
    share = w[:, None, None]
    level = (share * y).sum((0, 1)) / np.maximum((share * known).sum((0, 1)), 1)
    y = np.where(known, y - level, 0)
    # Better teams host more games, so only 30% of the raw home gap is venue.
    hosted = ~neutral[use] * 1.0
    gap = (w * hosted) @ (y[:, 0] - y[:, 1]) / max(w @ hosted, 1)
    edge = 0.3 * gap * hosted[:, None] / 2
    left, right = np.zeros((2 * n, 2 * n)), np.zeros((2 * n, K))
    for scorer, defender, side in ((h, a, y[:, 0] - edge), (a, h, y[:, 1] + edge)):
        for i, j in ((scorer, scorer), (n + defender, n + defender),
                     (scorer, n + defender), (n + defender, scorer)):
            np.add.at(left, (i, j), w)
        for i in (scorer, n + defender):
            np.add.at(right, i, w[:, None] * side)
    left[np.diag_indices(2 * n)] += SHRINKAGE
    solved = np.linalg.solve(left, right)
    return np.hstack([solved[:n], solved[n:]])


class Blend:
    """Learn the correction from finished seasons. Call weights(year) before learn(year)."""

    def __init__(self):
        self.seasons = {}

    def learn(self, year, rows, errors):
        if year >= FIRST and len(rows):
            self.seasons[year] = np.asarray(rows, float), np.asarray(errors, float)

    def weights(self, year, memory):
        """[terms, columns, travel if used], or None until one season has been scored."""
        past = [(y, *s) for y, s in self.seasons.items() if y < year]
        if not past:
            return None
        x = np.vstack([r for _, r, _ in past])
        error = np.concatenate([e for _, _, e in past])
        weight = np.concatenate(
            [np.full(len(e), memory ** (year - 1 - y)) for y, _, e in past]
        )
        weight *= np.minimum(1, CLIP / np.maximum(np.abs(error), 1e-6)) / NOISE**2
        spread = np.sqrt(weight @ (x - x.mean(0)) ** 2 / weight.sum()) + 1e-9
        z = x / spread
        solved = np.linalg.solve(
            z.T @ (weight[:, None] * z) + RIDGE * np.eye(z.shape[1]),
            z.T @ (weight * error),
        )
        return [round(float(c), 6) for c in solved / spread]
