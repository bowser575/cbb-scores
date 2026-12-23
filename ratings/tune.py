"""Reproduce the original score-only model's parameter search. See experiment.py for
the comparison that selected the current model."""

import duckdb

from .build import DATABASE
from .ratings import Season, Settings
from .replay import load_games, replay, score

CANDIDATES = (
    (65, 6, 0.64),
    (65, 3, 0.80),
    (95, 4, 0.90),
    (90, 6, 0.90),
    (90, 6, 1.00),
    (125, 4, 0.80),
    (60, 2, 0.90),
    (45, 4, 0.90),
    (75, 8, 0.97),
)


def development_score(data, settings):
    prior, base = {}, (103.0, 68.0, 11.0)
    rows = []
    for year in range(2008, 2019):
        if year not in data:
            raise ValueError("Tuning requires each season from 2008 through 2018.")
        record = data[year]
        season = Season(record["games"], record["schools"], prior, base, settings)
        forecasts, prior, base = replay(season)
        if year > 2008:
            rows.extend(
                (g.hs - g.av, p, h - a)
                for g, (h, a, _, p, _) in zip(season.games, forecasts, strict=True)
            )
    return score(rows)


def main():
    with duckdb.connect(str(DATABASE), read_only=True) as db:
        data = load_games(db)
    results = []
    print("Half-life  Prior games  Carryover  Log loss    Brier     MAE")
    for candidate in CANDIDATES:
        metrics = development_score(data, Settings(*candidate))
        results.append((metrics["logloss"], candidate))
        print(
            f"{candidate[0]:>9}  {candidate[1]:>11}  {candidate[2]:>9.0%}  {metrics['logloss']:.6f}  {metrics['brier']:.6f}  {metrics['mae']:.3f}",
            flush=True,
        )
    print("Lowest log loss", min(results)[1])


if __name__ == "__main__":
    main()
