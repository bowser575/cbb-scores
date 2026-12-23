"""Test the ratings model's assumptions, jointly and one at a time.

The baseline is PREVIOUS in ratings.py, the live model when this was run.

python -m ratings.assumptions           development seasons only
python -m ratings.assumptions --later   also score the locked candidates on 2023-2027

Protocol, written before any alternative was scored:
- Primary metric: mean absolute error of the pregame home margin, on every game.
  Win probability scores, calibration and spread results are secondary and never select.
- Development covers 2012-2022. Seasons from 2010 on serve only as earlier training.
- Rolling selection: a season's setting is the one with the lowest error over all
  earlier seasons. Its score is the honest value of a tuning procedure. The best cell of
  a grid scored on the same seasons is not.
- Candidates for 2023-2027 are locked in LOCKED after development. That window was
  already used to judge the previous upgrade, so it is a later check, not a clean holdout.
- Adopt a change only if its gain is at least 0.01 points, the 95% interval by game
  date excludes zero in both windows, most seasons improve, and neither the first 45
  days nor the rest of the season gets worse.

ASSUMPTIONS.md has the results, and says where the final choice used judgment.
"""

import argparse
import os
import pickle
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import replace
from itertools import product
from multiprocessing import get_context
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from .lab import Options, batches, prepare, run
from .replay import RESULTS_ONLY
from .spreads import ats

BASE = Options()
TRAINING = 2010
DEVELOPMENT = range(2012, 2023)
LATER = range(2023, 2028)
EARLY = 45
FLAT = 1e6  # A half-life this long weighs every game equally.

HALF_LIVES = (45, 65, 95, 130, 180, 300, FLAT)
WEIGHTS = (3, 4.5, 6, 8, 11)
SHOOTING = (0, 0.15, 0.3, 0.45, 0.6, 0.8)
GRID = [
    Options(half_life=h, offense=w, defense=w, hot=s)
    for h, w, s in product(HALF_LIVES, WEIGHTS, SHOOTING)
]


def vary(**names):
    return [replace(BASE, **{k: v}) for k, values in names.items() for v in values]


ABLATIONS = {
    "no recency weighting": replace(BASE, half_life=FLAT),
    "no three-point adjustment": replace(BASE, hot=0),
    "almost no preseason weight": replace(BASE, offense=1, defense=1),
    "no players in starting level": replace(BASE, start="program"),
    "plain carryover instead": replace(BASE, start="carry"),
    "no lineup correction": replace(BASE, lineup=0),
    "no gym-specific home edge": replace(BASE, home_games=1e9),
    "no home edge at all": replace(BASE, home=0, home_games=1e9),
}
SENSITIVITY = vary(
    box=(0.5, 1),
    cap=(15, 20, 25, 30),
    pace_games=(5, 20),
    pace_keep=(0.3, 0.8),
    league_games=(50, 800),
    home=(2.6, 2.9, 3.5, 3.8),
    home_games=(50, 200),
    home_cap=(1, 5),
    home_keep=(0.5, 1),
    lineup=(0.5, 1.5),
    iterations=(60,),
)
SIDES = [
    replace(BASE, offense=o, defense=d) for o, d in product((4, 6, 8, 11), repeat=2) if o != d
]
SHOTS = [replace(BASE, two=t, free=f) for t, f in product((0, 0.1, 0.2, 0.3), (0, 0.2, 0.4, 0.7))]
# Learned from earlier seasons: a team's own shooting level, then how much to remove.
SKILL = [
    replace(BASE, hot=h, skill=s)
    for h, s in product((0.3, 0.45, 0.6, 0.8), (0, 0.15, 0.3))
    if h != s
]
FADE = [
    replace(BASE, offense=w, defense=w, fade=f)
    for w, f in product((4.5, 6, 8, 11), (45, 90, 180))
]
TRUST = [
    replace(BASE, offense=w, defense=w, trust=t)
    for t, w in product(("stage", "roster", "full"), (4.5, 6, 8, 11))
]
FILTER = [
    replace(BASE, offense=w, defense=w, drift=q)
    for w, q in product((4, 6, 7.5, 9), (0.0, 0.0002, 0.0005, 0.001))
]
# These two were added after the families above were scored on development seasons.
# More shrinkage in the training target hurt, so the search was extended downward.
TARGET = [replace(BASE, target=t) for t in (0.3, 0.7, 1.1, 2.5, 4)]
# Do the small gains add up?
COMBINED = [
    replace(BASE, half_life=h, offense=w, defense=w, hot=s, free=f, trust=t, target=g)
    for h, w, s, f, t, g in product(
        (95, 130), (6, 7), (0.3, 0.4, 0.5), (0, 0.2, 0.4), ("fixed", "roster"), (0.7, 1.5)
    )
]
FAMILIES = {
    "recency, weight and shooting": GRID,
    "separate offense and defense weight": SIDES,
    "two-pointer and free throw luck": SHOTS,
    "empirical Bayes shooting level": SKILL,
    "fading preseason weight": FADE,
    "empirical Bayes roster trust": TRUST,
    "Bayesian drift filter": FILTER,
    "starting level's training target": TARGET,
    "small gains combined": COMBINED,
}
POINTS = np.array([1.0] + [0] * 10)
ROSTER = [
    (f"{k}={v:g}", {k: v})
    for k, values in {
        "PRIOR_MINUTES": (100, 900),
        "HISTORY": (0.4, 1.0),
        "RECENT": (0.6, 0.95),
        "LINEUP": (0.5, 0.85),
        "RIDGE": (3.0, 300.0),
        "SEASON_DECAY": (0.7, 1.0),
        "PROGRAM": (0.3, 0.85),
        "LAST_SEASON": (0.2, 1.0),
        "LINEUP_MINUTES": (30, 300),
    }.items()
    for v in values
] + [
    ("player value from points only", {"VALUE": POINTS}),
    ("target without shooting luck", {"RESULTS_ONLY": replace(RESULTS_ONLY, hot=0.3)}),
    ("target weighs recent games", {"RESULTS_ONLY": replace(RESULTS_ONLY, half_life=95)}),
]
# Filled in after development, before --later was ever run.
PACKAGE = replace(BASE, hot=0.4, free=0.2, trust="roster", target=0.7)
LOCKED = {
    # The main candidate, then the same without its learned trust in rosters.
    "package": PACKAGE,
    "package, fixed trust": replace(PACKAGE, trust="fixed"),
    "shooting share only": replace(BASE, hot=0.45),
    "free throws only": replace(BASE, free=0.4),
    "roster trust only": replace(BASE, trust="roster"),
    "training target only": replace(BASE, target=0.7),
    "preseason weight only": replace(BASE, offense=8, defense=8),
    "half-life only": replace(BASE, half_life=130),
    "drift filter": replace(BASE, offense=9, defense=9, drift=0.0002),
}


# Kept as TESTED in ratings.py. Trust learned from roster makeup did not hold up
# in the later window, so it was left out.
ADOPTED = LOCKED["package, fixed trust"]


def label(o):
    """Only what differs from the baseline."""
    parts = [
        f"{k}={v:g}" if isinstance(v, (int, float)) else f"{k}={v}"
        for k, v in vars(o).items()
        if v != getattr(BASE, k)
    ]
    return ", ".join(parts) or "baseline"


class Lab:
    """Shared prepared inputs, a worker pool and every simulated forecast so far."""

    def __init__(self, folder, last, workers):
        self.folder, self.last = Path(folder), last
        self.paths = {}
        # Spawned workers must not multiply BLAS threads.
        for name in ("VECLIB_MAXIMUM_THREADS", "OPENBLAS_NUM_THREADS"):
            os.environ[name] = "1"
        self.pool = ProcessPoolExecutor(workers, mp_context=get_context("spawn"))
        self.build([BASE])
        with open(self.paths[BASE.target], "rb") as f:
            seasons = {y: s for y, s in pickle.load(f).items() if y >= TRAINING}
        self.years = sorted(seasons)
        join = lambda f: np.concatenate([f(s) for s in seasons.values()])  # noqa: E731
        self.year = np.concatenate([[y] * len(s["ids"]) for y, s in seasons.items()])
        self.actual = join(lambda s: s["score"][:, 0] - s["score"][:, 1])
        self.ids = join(lambda s: s["ids"])
        self.day = join(lambda s: s["days"])
        self.elapsed = join(lambda s: s["days"] - s["days"][0])
        self.neutral = join(lambda s: s["neutral"])
        self.line, self.torvik = join(lambda s: s["line"]), join(lambda s: s["torvik"])
        self.played = join(played)
        self.newcomers = join(newcomers)
        self.found = {}

    def build(self, options):
        """Prepare inputs once per training target. Each briefly needs over 1 GB."""
        for target in {o.target for o in options} - self.paths.keys():
            path = self.folder / f"inputs-{self.last}-{target:g}.pkl"
            if not path.exists():
                change = {"RESULTS_ONLY": replace(RESULTS_ONLY, regression=target)}
                self.pool.submit(prepare, path, self.last, change).result()
            self.paths[target] = path

    def add(self, options, path=None):
        """Simulate anything new. A path selects inputs built with other roster settings."""
        self.build(options)
        todo = [o for o in dict.fromkeys(options) if (path, o) not in self.found]
        jobs = {
            self.pool.submit(run, path or self.paths[group[0].target], group): group
            for group in batches(todo)
        }
        for job in as_completed(jobs):
            result = job.result()
            margin, p = (
                np.concatenate([result[y][i] for y in self.years]) for i in (0, 1)
            )
            for c, o in enumerate(jobs[job]):
                self.found[path, o] = margin[:, c].copy(), p[:, c].copy()

    def errors(self, option, path=None):
        return np.abs(self.actual - self.found[path, option][0])

    def average(self, options, years, best=10):
        """Mean forecast of the settings with the lowest error over earlier seasons."""
        errors = np.stack([self.errors(o) for o in options])
        margin = np.full(len(self.actual), np.nan)
        for y in years:
            top = np.argsort(errors[:, self.year < y].mean(1))[:best]
            now = self.year == y
            margin[now] = np.mean([self.found[None, options[i]][0][now] for i in top], 0)
        return margin

    def rolling(self, options, years):
        """Each season uses whichever option was best over all earlier seasons."""
        errors = np.stack([self.errors(o) for o in options])
        margin, p = np.full(len(self.actual), np.nan), np.full(len(self.actual), np.nan)
        chosen = {}
        for y in years:
            before, now = self.year < y, self.year == y
            o = options[int(errors[:, before].mean(1).argmin())]
            chosen[y] = o
            margin[now], p[now] = (x[now] for x in self.found[None, o])
        return margin, p, chosen


def played(s):
    """Games already played by the less experienced side."""
    seen, result = np.zeros(len(s["teams"]), int), []
    for day in np.unique(s["days"]):
        now = s["days"] == day
        h, a = s["home"][now], s["away"][now]
        result.append(np.minimum(seen[h], seen[a]))
        np.add.at(seen, h, 1)
        np.add.at(seen, a, 1)
    return np.concatenate(result)


def newcomers(s):
    """Larger share of minutes going to players without any D-I history, pregame."""
    index = {t: i for i, t in enumerate(s["teams"])}
    share, result, order = np.full(len(index), np.nan), [], []
    dated = np.flatnonzero(s["keys"][:, 2] > 0)
    order = dated[np.argsort(s["keys"][dated, 1], kind="stable")]
    i = 0
    for day in np.unique(s["days"]):
        while i < len(order) and s["keys"][order[i], 1] < day:
            share[index[s["keys"][order[i], 0]]] = s["makeup"][order[i], 0]
            i += 1
        now = s["days"] == day
        result.append(np.maximum(share[s["home"][now]], share[s["away"][now]]))
    return np.concatenate(result)


def interval(better, day, draws=4000):
    """Resample whole dates because games on one day share a fitted table."""
    _, group = np.unique(day, return_inverse=True)
    total, count = np.bincount(group, better), np.bincount(group)
    pick = np.random.default_rng(0).integers(len(total), size=(draws, len(total)))
    return np.quantile(total[pick].sum(1) / count[pick].sum(1), [0.025, 0.975])


def compare(lab, margin, years, detail=False, base=None):
    """Paired gain over the baseline. Positive means smaller errors."""
    base = lab.found[None, BASE][0] if base is None else base
    better = np.abs(lab.actual - base) - np.abs(lab.actual - margin)
    window = np.isin(lab.year, years)
    low, high = interval(better[window], lab.day[window])
    by_season = [better[lab.year == y].mean() for y in years]
    early = window & (lab.elapsed < EARLY)
    text = (
        f"{better[window].mean():+.4f} [{low:+.4f}, {high:+.4f}]"
        f"  early {better[early].mean():+.4f}  later {better[window & ~early].mean():+.4f}"
        f"  seasons better {sum(b > 0 for b in by_season)}/{len(by_season)}"
    )
    if detail:
        text += "\n      by season " + " ".join(
            f"{y % 100}:{b:+.3f}" for y, b in zip(years, by_season)
        )
    return text


def secondary(lab, margin, p, years):
    """Calibration and spread results on identical games."""
    window = np.isin(lab.year, years)
    y = lab.actual[window] > 0
    safe = np.clip(p[window], 1e-9, 1 - 1e-9)
    m, actual = margin[window], lab.actual[window]
    slope, bias = np.polyfit(m, actual, 1)
    groups = np.minimum((p[window] * 10).astype(int), 9)
    gap = sum(
        abs((y[groups == g] - p[window][groups == g]).sum()) for g in range(10)
    ) / len(y)
    lined = window & np.isfinite(lab.line) & np.isfinite(lab.torvik)
    a = ats(list(zip(lab.actual[lined], margin[lined], lab.line[lined])))
    print(
        f"      RMSE {np.sqrt(np.mean((actual - m) ** 2)):.3f}  Brier {np.mean((y - p[window]) ** 2):.5f}"
        f"  log loss {-np.mean(np.where(y, np.log(safe), np.log1p(-safe))):.5f}"
        f"  calibration gap {gap:.4f}  margin slope {slope:.3f}  bias {np.mean(m - actual):+.2f}\n"
        f"      lined n={lined.sum()} MAE {np.abs(lab.actual - margin)[lined].mean():.4f}"
        f"  ATS {a['win']}-{a['loss']}-{a['push']} ({a['rate']:.2%})"
    )


def groups(lab, window):
    n, new = lab.played, lab.newcomers
    yield from (
        (f"{name} games played", window & (n >= a) & (n <= b))
        for name, a, b in [("0", 0, 0), ("1-2", 1, 2), ("3-5", 3, 5), ("6-10", 6, 10), ("11-20", 11, 20), ("21+", 21, 99)]
    )
    cut = np.nanquantile(new[window], [1 / 3, 2 / 3])
    yield "few newcomers", window & (new <= cut[0])
    yield "many newcomers", window & (new > cut[1])


def show_joint(lab, years):
    window = np.isin(lab.year, years)
    mae = {o: lab.errors(o)[window].mean() for o in GRID}
    current = mae[BASE]
    best = min(mae, key=mae.get)
    print(f"\nJOINT GRID, {len(GRID)} settings. Baseline {current:.4f}, best cell {mae[best]:.4f} ({label(best)})")
    axes = {
        "half_life": [(v, dict(half_life=v)) for v in HALF_LIVES],
        "preseason games": [(v, dict(offense=v, defense=v)) for v in WEIGHTS],
        "shooting share": [(v, dict(hot=v)) for v in SHOOTING],
    }
    for name, values in axes.items():
        print(f"  {name:16} change in MAE alone, then with the other two re-optimized")
        for value, change in values:
            alone = mae[replace(BASE, **change)] - current
            free = min(
                m for o, m in mae.items() if all(getattr(o, k) == v for k, v in change.items())
            )
            print(f"    {value:>9g}  {alone:+.4f}  {free - current:+.4f}")
    close = [o for o, m in mae.items() if m < mae[best] + 0.005]
    print(f"  {len(close)} cells within 0.005 of the best: half-life {sorted({o.half_life for o in close})},"
          f" preseason {sorted({o.offense for o in close})}, shooting {sorted({o.hot for o in close})}")
    print("  Best value alone within groups of games")
    for name, pick in groups(lab, window):
        row = []
        for values in axes.values():
            scores = {v: lab.errors(replace(BASE, **c))[pick].mean() for v, c in values}
            top = min(scores, key=scores.get)
            here = lab.errors(BASE)[pick].mean() - scores[top]
            row.append(f"{top:g} ({here:.3f} better)")
        print(f"    {name:20} n={pick.sum():6}  " + "  |  ".join(row))


def show(title, lab, options, years):
    print(f"\n{title}")
    for name, o in options:
        print(f"  {name:44} {compare(lab, lab.found[None, o][0], years)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--later", action="store_true", help="score LOCKED on 2023-2027")
    parser.add_argument("--roster", action="store_true", help="also rebuild with other roster settings")
    parser.add_argument("--work", help="keep prepared inputs in this folder")
    parser.add_argument("--workers", type=int, default=5)
    args = parser.parse_args()
    with TemporaryDirectory() as temporary:
        folder = args.work or temporary
        if args.later:
            later(Lab(folder, LATER[-1], args.workers))
        else:
            development(Lab(folder, DEVELOPMENT[-1], args.workers), args.roster, folder)


def development(lab, rebuild, folder):
    years = DEVELOPMENT
    lab.add([BASE, *ABLATIONS.values(), *SENSITIVITY, *(o for f in FAMILIES.values() for o in f)])
    window = np.isin(lab.year, years)
    print(f"DEVELOPMENT {years[0]}-{years[-1]}  n={window.sum()}  baseline MAE {lab.errors(BASE)[window].mean():.4f}")
    print("Gains are paired and positive when better than the baseline.")
    show_joint(lab, years)
    show("ABLATIONS", lab, ABLATIONS.items(), years)
    show("OTHER CONSTANTS, one at a time", lab, [(label(o), o) for o in SENSITIVITY], years)
    for name, options in list(FAMILIES.items())[1:]:
        show(name.upper(), lab, [(label(o), o) for o in options], years)
    print("\nROLLING SELECTION, each season chosen on earlier seasons only")
    for name, options in FAMILIES.items():
        options = list(dict.fromkeys([BASE, *options]))
        margin, _, chosen = lab.rolling(options, years)
        print(f"  {name:36} {compare(lab, margin, years, True)}")
        for y, o in chosen.items():
            if y == years[0] or o != chosen[y - 1]:
                print(f"      from {y}: {label(o)}")
    for name in ("recency, weight and shooting", "small gains combined"):
        text = compare(lab, lab.average(FAMILIES[name], years), years)
        print(f"  average of best ten, {name}: {text}")
    print("\nLOCKED FOR THE LATER WINDOW, development scores (chosen on these seasons)")
    lab.add(LOCKED.values())
    for name, o in {"baseline": BASE, **LOCKED}.items():
        print(f"  {name}: {label(o)}")
        if o != BASE:
            print(f"      {compare(lab, lab.found[None, o][0], years, True)}")
        secondary(lab, *lab.found[None, o], years)
    if rebuild:
        show_roster(lab, years, folder)


def show_roster(lab, years, folder):
    print("\nROSTER MODEL CONSTANTS, one at a time with inputs rebuilt")
    # Each rebuild briefly needs over 1 GB, so run three at a time in fresh workers.
    with ProcessPoolExecutor(3, mp_context=get_context("spawn"), max_tasks_per_child=1) as pool:
        jobs = {
            pool.submit(prepare, Path(folder) / f"rebuilt-{i}.pkl", lab.last, change): name
            for i, (name, change) in enumerate(ROSTER)
        }
        found = {}
        for job in as_completed(jobs):
            path = job.result()
            lab.add([BASE], path)
            path.unlink()
            found[jobs[job]] = compare(lab, lab.found[path, BASE][0], years)
    for name, _ in ROSTER:
        print(f"  {name:32} {found[name]}")


def later(lab):
    """Score locked candidates. The grid and ablations are descriptive, not a new search."""
    years = LATER
    lab.add([BASE, *LOCKED.values(), *GRID, *COMBINED, *ABLATIONS.values()])
    window = np.isin(lab.year, years)
    print(f"LATER {years[0]}-{years[-1]}  n={window.sum()}  baseline MAE {lab.errors(BASE)[window].mean():.4f}")
    print("This window already judged the previous upgrade. It is not an untouched holdout.")
    print("\nLOCKED CANDIDATES")
    models = {"baseline": BASE, **LOCKED}
    for name, o in models.items():
        margin, p = lab.found[None, o]
        print(f"  {name}: {label(o)}")
        if o != BASE:
            print(f"      {compare(lab, margin, years, True)}")
        secondary(lab, margin, p, years)
    for name in ("recency, weight and shooting", "small gains combined"):
        margin, p, chosen = lab.rolling(FAMILIES[name], years)
        print(f"  rolling selection, {name}")
        for y, o in chosen.items():
            print(f"      {y}: {label(o)}")
        print(f"      {compare(lab, margin, years, True)}")
        secondary(lab, margin, p, years)
    season(lab, years[-1], models)
    print("\nDescriptive only, never used to choose a setting")
    show_joint(lab, years)
    show("ABLATIONS", lab, ABLATIONS.items(), years)


def season(lab, year, models):
    now = lab.year == year
    lined = now & np.isfinite(lab.line) & np.isfinite(lab.torvik)
    print(f"\nSEASON {year}, spread results on the same {lined.sum()} lined games")
    margins = {name: lab.found[None, o][0] for name, o in models.items()}
    for name, m in {**margins, "Torvik": lab.torvik}.items():
        a = ats(list(zip(lab.actual[lined], m[lined], lab.line[lined])))
        print(f"  {name:28} MAE {np.abs(lab.actual - m)[lined].mean():.4f}  ATS {a['win']}-{a['loss']}-{a['push']} ({a['rate']:.2%})")


if __name__ == "__main__":
    main()
