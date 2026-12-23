"""Replay each version of the model on identical games. Changes nothing on disk.

python -m ratings.experiment            development seasons only
python -m ratings.experiment --held-out also score 2023 onward, which has judged four upgrades
"""

import argparse
from concurrent.futures import ProcessPoolExecutor

import duckdb
import numpy as np

from . import spreads
from .build import DATABASE
from .ratings import CURRENT, ORIGINAL, PREVIOUS, STYLED, TESTED
from .replay import load_games, score, walk
from .roster import load_players

DEVELOPMENT = range(2012, 2023)
HELD_OUT = range(2023, 2028)
VARIANTS = {
    "original": ORIGINAL,
    "+ rosters": ORIGINAL.__class__(regression=6, roster=True),
    "first with players": PREVIOUS,
    "tested assumptions": TESTED,
    "previous": STYLED,
    "current": CURRENT,
}


def run(name, years):
    """Rows of season, day of season, actual, margin, probability, market, Torvik."""
    with duckdb.connect(str(DATABASE), read_only=True) as db:
        db.execute("set threads=2; set enable_progress_bar=false")
        data = {y: r for y, r in load_games(db).items() if y <= years[-1]}
        players = {y: p for y, p in load_players(db).items() if y <= years[-1]}
        lines = dict(
            db.execute("""select game_id,home_team_spread from plays
            where game_play_number=1 and game_spread_available and abs(home_team_spread)<60""").fetchall()
        )
    rows = []
    for year, _, season, forecasts in walk(data, players, VARIANTS[name]):
        if year not in years:
            continue
        collected = spreads.collect(year, data[year], lines, {})
        for g, day, f, c in zip(season.games, season.dates, forecasts, collected):
            rows.append(
                (g.id, year, day - season.dates[0], c[0], c[1], f[3], c[2], c[3])
            )
    return np.array(rows, dtype=float)


def report(title, base, new, old="previous"):
    if not len(base):
        return
    if not np.array_equal(base[:, 0], new[:, 0]):
        raise ValueError("Models must be compared on identical games.")
    actual = base[:, 3]
    print(f"\n{title}  n={len(base)}")
    better = np.abs(actual - base[:, 4]) - np.abs(actual - new[:, 4])
    # Resample whole dates because games on one day share a fitted table.
    _, day = np.unique(base[:, 1] * 1000 + base[:, 2], return_inverse=True)
    total, count = np.bincount(day, better), np.bincount(day)
    pick = np.random.default_rng(0).integers(len(total), size=(4000, len(total)))
    low, high = np.quantile(total[pick].sum(1) / count[pick].sum(1), [0.025, 0.975])
    models = {old: base, "current": new}
    for name, r in models.items():
        s = score(np.c_[actual, r[:, 5], r[:, 4]].tolist())
        print(
            f"  {name:9} MAE {s['mae']:.4f}  RMSE {s['rmse']:.3f}  bias {s['bias']:+.2f}"
            f"  winners {s['accuracy']:.2%}  Brier {s['brier']:.4f}  log loss {s['logloss']:.4f}"
        )
    print(f"  MAE gain {better.mean():.4f}, 95% by date [{low:.4f}, {high:.4f}]")
    margins = {**{k: r[:, 4] for k, r in models.items()}, "Torvik": base[:, 7]}
    shared = np.isfinite(base[:, 7])
    if shared.any():
        print(
            f"  Torvik games n={shared.sum()}: "
            + "  ".join(
                f"{k} {np.abs(actual - m)[shared].mean():.4f}"
                for k, m in margins.items()
            )
        )
    lined = shared & np.isfinite(base[:, 6])
    if lined.any():
        market = base[lined, 6]
        print(
            f"  Lined n={lined.sum()}: market MAE {np.abs(actual[lined] - market).mean():.4f}"
        )
        for k, m in margins.items():
            a = spreads.ats(list(zip(actual[lined], m[lined], market)))
            print(
                f"    {k:9} MAE {np.abs(actual - m)[lined].mean():.4f}"
                f"  ATS {a['win']}-{a['loss']}-{a['push']} ({a['rate']:.2%})"
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--held-out", action="store_true")
    args = parser.parse_args()
    years = range(DEVELOPMENT[0], (HELD_OUT if args.held_out else DEVELOPMENT)[-1] + 1)
    with ProcessPoolExecutor(3) as pool:
        results = dict(zip(VARIANTS, pool.map(run, VARIANTS, [years] * len(VARIANTS))))
    base, new = results["previous"], results["current"]
    windows = {"DEVELOPMENT": DEVELOPMENT}
    if args.held_out:
        windows["LATER"] = HELD_OUT
    for label, window in windows.items():
        inside = np.isin(base[:, 1], window)
        print(f"\n{label} {window[0]}-{window[-1]}")
        for name, r in results.items():
            print(f"  {name:16} MAE {np.abs(r[inside, 3] - r[inside, 4]).mean():.4f}")
        report("All games", results["original"][inside], new[inside], "original")
        report("All games", base[inside], new[inside])
        early = inside & (base[:, 2] < 45)
        report("First 45 days", base[early], new[early])
        report("Later games", base[inside & ~early], new[inside & ~early])
        for y in window:
            one = base[:, 1] == y
            report(f"Season {y}", base[one], new[one])


if __name__ == "__main__":
    main()
