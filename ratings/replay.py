"""Walk forward one game date at a time. Persist enough to reproduce any daily table."""

import json
import math
from collections import defaultdict
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from itertools import groupby
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile
from zoneinfo import ZoneInfo

import duckdb
import numpy as np

from . import spreads, style, travel
from .build import DATABASE, HERE
from .ratings import CURRENT, Game, Prior, Season, Settings, probability
from .roster import Rosters, load_players

INDEX = DATABASE.with_name("ratings.zip")
TORVIK = HERE.parent / "public/data/torvik.json"
VERSION = 6
DEFAULTS = CURRENT
# Settings were chosen on earlier seasons. These have since judged four upgrades.
HELD_OUT = 2023
# Typical D-I make rate on threes, fixed so no season's own results set it.
THREE_RATE = 0.345
FREE_RATE = 0.7
# Equal weight for every game and almost no shrinkage.
RESULTS_ONLY = Settings(half_life=1e6, regression=1.5, pace_regression=5)


def load_games(db, starting=None):
    """Every season with results, plus the starting one even if it only has a schedule."""
    seasons = {}
    for (
        year,
        gid,
        day,
        home,
        away,
        neutral,
        hs,
        av,
        poss,
        minutes,
        source,
        hn,
        an,
        hc,
        ac,
        final,
    ) in db.execute((HERE / "ratings.sql").read_text()).fetchall():
        season = seasons.setdefault(year, {"games": [], "schools": {}, "schedule": []})
        season["schools"][home] = (hn, int(hc))
        season["schools"][away] = (an, int(ac))
        if final:
            season["games"].append(
                Game(
                    gid,
                    day.isoformat(),
                    home,
                    away,
                    neutral,
                    hs,
                    av,
                    poss,
                    minutes,
                    source,
                )
            )
        else:
            season["schedule"].append([gid, day.isoformat(), home, away, neutral])
    if db.execute(
        "select 1 from duckdb_views() where view_name='team_boxes'"
    ).fetchall():
        for year, gid, team, *stats in db.execute("""
            select season,game_id,team_id,field_goals_made,three_point_field_goals_made,
                   field_goals_attempted,free_throws_attempted,total_turnovers,
                   offensive_rebounds,defensive_rebounds
            from team_boxes where season>=2008 and field_goals_attempted>0
            order by season,game_id,team_id""").fetchall():
            if year in seasons and None not in stats:
                seasons[year].setdefault("boxes", {}).setdefault(gid, {})[team] = stats
        # Points above an average three-point night on the same attempts.
        hot = {
            (gid, team): 3 * (made - THREE_RATE * tried)
            for gid, team, made, tried in db.execute("""
            select game_id,team_id,three_point_field_goals_made,
                   three_point_field_goals_attempted
            from team_boxes where season>=2008 and field_goals_attempted>0
              and three_point_field_goals_made is not null
              and three_point_field_goals_attempted is not null""").fetchall()
        }
        free = {
            (gid, team): made - FREE_RATE * tried
            for gid, team, made, tried in db.execute("""
            select game_id,team_id,free_throws_made,free_throws_attempted
            from team_boxes where season>=2008 and field_goals_attempted>0
              and free_throws_made is not null
              and free_throws_attempted is not null""").fetchall()
        }
        for season in seasons.values():
            games = season["games"]
            for i, g in enumerate(games):
                home, away = (g.id, g.home), (g.id, g.away)
                if home in hot and away in hot:
                    g = g._replace(
                        hot_home=round(hot[home], 3), hot_away=round(hot[away], 3)
                    )
                if home in free and away in free:
                    g = g._replace(
                        free_home=round(free[home], 3), free_away=round(free[away], 3)
                    )
                games[i] = g
    counts = style.load_counts(db)
    for season in seasons.values():
        season["counts"] = style.align(season["games"], counts)
    venues, hosted = travel.load_places(db)
    for year, season in seasons.items():
        locate(season, travel.bases(season["schools"], year, hosted), venues)
    return {k: v for k, v in seasons.items() if v["games"] or k == starting}


def locate(season, homes, venues):
    """Record each team's base and each game's extra travel."""
    season["bases"] = homes
    season["trips"] = [
        travel.trip(homes.get(g.home), homes.get(g.away), venues.get(g.id))
        for g in season["games"]
    ]
    for row in season["schedule"]:
        row[5:] = [travel.trip(homes.get(row[2]), homes.get(row[3]), venues.get(row[0]))]


def torvik_snapshot(path):
    """Only a strictly earlier dated file can supply pregame comparisons."""
    if not path.exists():
        return {}, None
    feed = json.loads(path.read_text())
    stamp = datetime.fromisoformat(feed["updatedAt"])
    if stamp.tzinfo is None:
        return {}, None
    cutoff = stamp.astimezone(ZoneInfo("America/New_York")).date().strftime("%Y%m%d")
    return {
        k: v["teams"] for k, v in feed["games"].items() if k.split("|")[0] > cutoff
    }, feed["updatedAt"]


def comparison(g, snapshot):
    key = "|".join([g.day.replace("-", ""), *sorted([str(g.home), str(g.away)])])
    if key in snapshot:
        h = snapshot[key].get(str(g.home), {})
        a = snapshot[key].get(str(g.away), {})
        if 0 < h.get("winProbability", 0) < 1 and "score" in h and "score" in a:
            return (h["winProbability"], h["score"] - a["score"])
    return None


def replay(season):
    """Publish all forecasts for a day together, before updating either model."""
    elo = {i: p.elo for i, p in season.prior.items()}
    forecasts, plain, evidence = [], [], []
    residuals = defaultdict(list)
    for day, group in groupby(season.games, lambda g: g.day):
        group = list(group)
        solved = season.solve((date.fromisoformat(day) - timedelta(days=1)).isoformat())
        # Venue, lineup and style lessons all come from the uncorrected ratings, so
        # that one learned correction never trains on another.
        base = season.table(solved, corrected=False)
        table = season.table(solved) if season.blend else base
        if season.settings.style:
            now = slice(len(forecasts), len(forecasts) + len(group))
            evidence.append(season.evidence(solved, now))
        changes = defaultdict(float)
        for i, g in enumerate(group, len(forecasts)):
            f = table.predict(g.home, g.away, g.neutral, season.travel[i])
            ep = 1 / (
                1 + 10 ** ((elo[g.away] - elo[g.home] - (0 if g.neutral else 70)) / 400)
            )
            delta = 28 * ((g.hs > g.av) - ep)
            changes[g.home] += delta
            changes[g.away] -= delta
            forecasts.append((*f, ep))
            b = base.predict(g.home, g.away, g.neutral)
            plain.append(b)
            if not g.neutral:
                # Learn next year's venue effect from home forecast errors
                # with the school-specific correction backed out.
                residuals[g.home].append(
                    g.hs - g.av - b.margin + base.teams[g.home].court - 3.2
                )
        for i, d in changes.items():
            elo[i] += d

    season.plain, season.evidence_rows = plain, evidence
    end = season.table(season.solve(season.games[-1].day), corrected=False)
    prior = {}
    for i, t in end.teams.items():
        prev = season.prior[i]
        prior[i] = Prior(
            (t.offense - end.mean) * season.settings.carry,
            (t.defense - end.mean) * season.settings.carry,
            (t.pace - end.pace) * 0.55,
            prev.home_sum * 0.75 + sum(residuals[i]),
            prev.home_count * 0.75 + len(residuals[i]),
            1500 + 0.6 * (elo[i] - 1500),
        )
    errors = [
        (g.hs - g.av - h + a) ** 2 for g, (h, a, *_) in zip(season.games, forecasts)
    ]
    sigma = math.sqrt((sum(errors) + 2000 * end.sigma**2) / (len(errors) + 2000))
    return forecasts, prior, (end.mean, end.pace, sigma)


def performance(record, shrinkage=RESULTS_ONLY.regression):
    """Whole-season strength from results alone, the target for later priors."""
    settings = replace(RESULTS_ONLY, regression=shrinkage)
    season = Season(record["games"], record["schools"], {}, settings=settings)
    end = season.fit(season.games[-1].day)
    return {
        t: (r.offense - end.mean, r.defense - end.mean) for t, r in end.teams.items()
    }


def walk(data, players=None, settings=DEFAULTS, keep=None):
    """Yield (year, warmup, season, forecasts) in order. Each season is replayed
    before anything about it can reach the roster model. A dict passed as keep ends
    up holding what the next season would start from."""
    last = None
    for year, record in sorted(data.items()):
        warmup = last != year - 1
        if warmup:
            prior, base = {}, (103.0, 68.0, 11.0)
            rosters = Rosters(players) if settings.roster and players else None
            blend = style.Blend()
        updates = []
        if rosters:
            informed = rosters.events(year, record["schools"])
            if informed:
                start, updates = informed
                prior = {
                    t: prior.get(t, Prior())._replace(offense=o, defense=d)
                    for t, (o, d) in start.items()
                }
        season = Season(
            record["games"], record["schools"], prior, base, settings, updates,
            record.get("counts"),
            blend.weights(year, settings.memory) if settings.style else None,
            record.get("trips"), record.get("bases"),
        )
        forecasts, next_prior, next_base = replay(season)
        record.update(
            prior=prior, base=base, forecasts=forecasts, updates=updates, blend=season.blend
        )
        if settings.style and updates:
            errors = [g.hs - g.av - b.margin for g, b in zip(season.games, season.plain)]
            blend.learn(year, np.vstack(season.evidence_rows), errors)
        if rosters:
            rosters.learn(year, season, season.plain, performance(record, settings.target))
        yield year, warmup, season, forecasts
        prior, base, last = next_prior, next_base, year
        if keep is not None:
            keep.update(year=year, prior=prior, base=base, rosters=rosters, blend=blend)


def score(outcomes):
    # Row format: actual margin, home probability, predicted margin if available.
    if not outcomes:
        return None
    actual, p, margin = np.array(outcomes, dtype=float).T
    y = actual > 0
    safe = np.clip(p, 1e-9, 1 - 1e-9)
    errors = actual - margin
    has_margin = np.isfinite(errors).all()
    return {
        "n": len(p),
        "accuracy": float(np.mean(np.where(p == 0.5, 0.5, (p > 0.5) == y))),
        "brier": float(np.mean((y - p) ** 2)),
        "logloss": float(-np.mean(np.where(y, np.log(safe), np.log1p(-safe)))),
        "mae": float(np.mean(np.abs(errors))) if has_margin else None,
        "rmse": float(np.sqrt(np.mean(errors**2))) if has_margin else None,
        "bias": float(np.mean(-errors)) if has_margin else None,
    }


def evaluate(games, forecasts, lines, torvik):
    rows = defaultdict(list)
    buckets = [[] for _ in range(10)]
    for g, (h, a, pace, p, ep) in zip(games, forecasts, strict=True):
        m = g.hs - g.av
        model = (m, p, h - a)
        rows["index"].append(model)
        rows["elo"].append((m, ep, None))
        rows["home"].append((m, 0.5 if g.neutral else 0.63, 0 if g.neutral else 3.2))
        buckets[min(9, int(10 * p))].append((p, int(m > 0)))
        if g.id in lines:
            line = lines[g.id]
            rows["market"].append((m, probability(line, 11), line))
            rows["marketIndex"].append(model)
        candidate = comparison(g, torvik)
        if candidate:
            rows["torvik"].append((m, *candidate))
            rows["torvikIndex"].append(model)
    calibration = [
        {"n": len(b), "p": sum(x for x, _ in b), "wins": sum(y for _, y in b)}
        for b in buckets
    ]
    return {
        "metrics": {k: score(v) for k, v in rows.items()},
        "bins": calibration,
    }, rows


def generate(db, output=INDEX, snapshot_path=TORVIK, settings=DEFAULTS):
    data = load_games(db)
    if not data:
        raise ValueError("Ratings require completed games from 2008 or later.")
    lines = {}
    if db.execute("select 1 from duckdb_views() where view_name='plays'").fetchall():
        lines = dict(
            db.execute("""select game_id,home_team_spread from plays
            where game_play_number=1 and game_spread_available and abs(home_team_spread)<60""").fetchall()
        )
    torvik, stamp = torvik_snapshot(snapshot_path)
    kenpom = spreads.kenpom_rows(spreads.ROOT / "kenpom.csv")
    all_spreads, evaluation_spreads, held_spreads = [], [], []
    reports = {}
    combined = defaultdict(list)
    evaluation_rows = defaultdict(list)
    held_rows = defaultdict(list)
    with TemporaryDirectory(dir=output.parent) as td:
        tmp = Path(td) / output.name
        with ZipFile(tmp, "w", ZIP_DEFLATED, compresslevel=3) as archive:
            for year, warmup, season, predictions in walk(
                data, load_players(db), settings
            ):
                record, games = data[year], season.games
                evaluation, rows = evaluate(games, predictions, lines, torvik)
                matched = spreads.collect(year, record, lines, kenpom)
                evaluation["spreads"] = spreads.metrics(matched)
                if not warmup:
                    all_spreads.extend(matched)
                    if year >= 2019:
                        evaluation_spreads.extend(matched)
                    if year >= HELD_OUT:
                        held_spreads.extend(matched)
                    for key, values in rows.items():
                        combined[key].extend(values)
                        if year >= 2019:
                            evaluation_rows[key].extend(values)
                        if year >= HELD_OUT:
                            held_rows[key].extend(values)
                reports[year] = {
                    "start": games[0].day,
                    "end": games[-1].day,
                    "teams": len(season.teams),
                    "warmup": warmup,
                    "plays": sum(g.source == "plays" for g in games),
                    "box": sum(g.source == "box" for g in games),
                    **evaluation,
                }
                archive.writestr(
                    f"{year}.json",
                    json.dumps(record, separators=(",", ":"), allow_nan=False),
                )
                s = evaluation["metrics"]["index"]
                print(
                    f"{year}   {s['n']:5} games   Brier {s['brier']:.4f}   margin MAE {s['mae']:.2f}",
                    flush=True,
                )
            summary = {
                "version": VERSION,
                "spreads": {
                    "heldout": spreads.metrics(held_spreads),
                    "evaluation": spreads.metrics(evaluation_spreads),
                    "overall": spreads.metrics(all_spreads),
                },
                "heldout": {k: score(v) for k, v in held_rows.items()},
                "evaluation": {k: score(v) for k, v in evaluation_rows.items()},
                "seasons": reports,
                "overall": {k: score(v) for k, v in combined.items()},
                "torvikDate": stamp,
                "settings": vars(settings),
                "built": datetime.now(UTC).isoformat(),
            }
            archive.writestr("summary.json", json.dumps(summary, allow_nan=False))
        tmp.replace(output)
    return summary


def build_ratings():
    with duckdb.connect(str(DATABASE), read_only=True) as db:
        db.execute("set threads=4; set enable_progress_bar=false")
        return generate(db)


if __name__ == "__main__":
    print(json.dumps(build_ratings()["overall"], indent=2))
