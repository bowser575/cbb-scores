"""One season's ratings, today's picks and a log of picks saved before tipoff.

python -m ratings.daily freeze 2027    save what a season starts from (needs the full archive)
python -m ratings.daily run --out DIR  update, using only that season's files

The run gives the same ratings as a full rebuild. test_daily.py checks that.
"""

import argparse
import json
import runpy
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import duckdb
import numpy as np

from . import travel
from .archive import sync
from .build import DATABASE, HERE, build
from .due import EASTERN, FORMAT
from .ratings import CURRENT, Prior, Season
from .ratings_api import team_rows
from .replay import VERSION, load_games, locate, replay, walk
from .roster import Rosters, load_players
from .spreads import TORVIK_SCRIPT
from .team_stats import team_stats

STATE = HERE / "state"
AHEAD = 3  # Days of games to publish.
FINISHED = 0.9  # Share of yesterday's games that must have results.
PATIENCE = 10  # Eastern hour after which to go ahead without them.


def season_of(day):
    return day.year + (day.month >= 7)


# ---------- starting state ----------


def freeze(year, path=None):
    with duckdb.connect(str(DATABASE), read_only=True) as db:
        db.execute("set threads=4; set enable_progress_bar=false")
        data = {y: r for y, r in load_games(db).items() if y < year}
        players = {y: p for y, p in load_players(db).items() if y < year}
        _, hosted = travel.load_places(db)
    keep = {}
    for _ in walk(data, players, CURRENT, keep):
        pass
    if keep["year"] != year - 1:
        raise ValueError(f"The archive has no results for {year - 1}.")
    teams = sorted({t for r in data.values() for t in r["schools"]})
    homes = travel.bases(teams, year, hosted)
    state = keep["rosters"].freeze(year)
    state |= {
        "version": np.array(VERSION),
        "base": np.array(keep["base"]),
        "blend": np.array(keep["blend"].weights(year, CURRENT.memory)),
        "prior_id": np.array(list(keep["prior"])),
        "prior": np.array([tuple(p) for p in keep["prior"].values()]),
        "home_id": np.array(list(homes)),
        "home": np.array(list(homes.values())),
    }
    path = path or STATE / f"{year}.npz"
    path.parent.mkdir(exist_ok=True)
    np.savez_compressed(path, **state)
    return path


def rate(db, year, path=None):
    """(season, record, forecasts) for one season, from its frozen start."""
    path = path or STATE / f"{year}.npz"
    if not path.exists():
        raise SystemExit(f"No starting state. Run python -m ratings.daily freeze {year}.")
    with np.load(path) as f:
        state = dict(f)
    if state["version"] != VERSION:
        raise SystemExit(f"The model changed. Run python -m ratings.daily freeze {year}.")
    record = load_games(db, year)[year]
    venues, _ = travel.load_places(db)
    homes = dict(zip(state["home_id"].tolist(), state["home"].tolist()))
    locate(record, {t: p for t, p in homes.items() if t in record["schools"]}, venues)
    prior = {
        t: Prior(*v) for t, v in zip(state["prior_id"].tolist(), state["prior"].tolist())
    }
    players = {y: p for y, p in load_players(db).items() if y == year}
    updates = []
    informed = Rosters.thaw(state, players).events(year, record["schools"])
    if informed:
        start, updates = informed
        prior = {
            t: prior.get(t, Prior())._replace(offense=o, defense=d)
            for t, (o, d) in start.items()
        }
    season = Season(
        record["games"], record["schools"], prior, tuple(state["base"].tolist()), CURRENT,
        updates, record["counts"], state["blend"].tolist(), record["trips"], record["bases"],
    )
    return season, record, replay(season)[0] if season.games else []


# ---------- picks and the log ----------


def tipoffs(db, year):
    """{game: (start, whether the time is set)}. Unset times are placeholders."""
    return {
        g: (datetime.fromisoformat(start), bool(valid))
        for g, start, valid in db.execute(
            "select game_id::bigint, start_date, time_valid from schedules where season=?",
            [year],
        ).fetchall()
    }


def not_started(tip, now):
    start, known = tip
    if known:
        return now < start
    # With no announced time, only trust picks saved early that morning.
    local = now.astimezone(EASTERN)
    day = start.astimezone(EASTERN).date()
    return local.date() < day or (local.date() == day and local.hour < 10)


def torvik_feed(year):
    """Torvik's current projections, by day and teams, or nothing if he can't be reached."""
    script = runpy.run_path(str(TORVIK_SCRIPT))
    try:
        rows = script["fetch"](f"https://barttorvik.com/{year}_super_sked.json")
        return script["convert"](rows, script["team_ids"]())[0]
    except (OSError, ValueError) as error:
        print(f"::warning::No Torvik projections ({error})")
        return {}


def torvik_pick(feed, day, home, away):
    """[home score, away score, home chance], or None."""
    key = "|".join([day.replace("-", ""), *sorted((str(home), str(away)))])
    teams = feed.get(key, {}).get("teams", {})
    h, a = teams.get(str(home)), teams.get(str(away))
    # A chance of exactly 0 or 1 is a result, not a projection.
    if not h or not a or not 0 < h["winProbability"] < 1:
        return None
    return [round(h["score"], 2), round(a["score"], 2), round(h["winProbability"], 4)]


def save_picks(log, games, now, through):
    """Add picks for games that have not started. Saved picks are never changed."""
    added = 0
    for g in games:
        if not not_started(g["tip"], now):
            continue
        entry = log.setdefault(
            str(g["id"]), {"home": g["home"], "away": g["away"], "neutral": g["neutral"], "picks": []}
        )
        pick = {"ours": g["ours"], "torvik": g["torvik"], "through": through}
        last = entry["picks"][-1] if entry["picks"] else {}
        if pick != {k: last.get(k) for k in pick}:
            start, known = g["tip"]
            tip = start.isoformat() if known else None
            entry["picks"].append(
                {"saved": now.isoformat(timespec="seconds"), "tip": tip, **pick}
            )
            added += 1
    return added


def projections(fresh, tips, logs, now):
    """{game: [home team, home score, away score, home chance]}. Games under way or
    over keep their last pick from before tip-off, or have none."""
    saved = {
        int(gid): [entry["home"], *entry["picks"][-1]["ours"]]
        for log in logs.values()
        for gid, entry in log.items()
    }
    return saved | {
        gid: row for gid, row in fresh.items() if gid in tips and not_started(tips[gid], now)
    }


def grade(logs, finals):
    """Compare both on each finished game's last pregame picks. finals maps
    (day, game) to the home margin."""
    ours, theirs, right = [], [], [0, 0]
    days = set()
    for day, log in logs.items():
        for gid, entry in log.items():
            margin = finals.get((day, int(gid)))
            both = [p for p in entry["picks"] if p["torvik"]]
            if margin is None or not both:
                continue
            pick = both[-1]
            days.add(day)
            for i, (name, errors) in enumerate((("ours", ours), ("torvik", theirs))):
                h, a, chance = pick[name]
                errors.append(abs(margin - (h - a)))
                right[i] += (chance > 0.5) == (margin > 0)
    n = len(ours)
    if not n:
        return {"games": 0}
    return {
        "games": n,
        "since": min(days),
        "through": max(days),
        "ours": round(sum(ours) / n, 3),
        "torvik": round(sum(theirs) / n, 3),
        "oursRight": right[0],
        "torvikRight": right[1],
        "oursCloser": sum(a < b for a, b in zip(ours, theirs)),
    }


# ---------- the daily run ----------


def results_in(db, day):
    """Whether nearly all of a day's games have results. A day off counts."""
    done, total = db.execute(
        """select count(*) filter(status_type_completed), count(*) from schedules
        where game_date::date=?::date and status_type_name not in
        ('STATUS_POSTPONED','STATUS_CANCELED','STATUS_CANCELLED','STATUS_FORFEIT')""",
        [day],
    ).fetchall()[0]
    return done >= FINISHED * total


def save_stats(db, out, year, rows, summary):
    """Team stats go in their own file, which only team pages load."""
    stats = team_stats(db, year)
    offense, defense = stats["offense"], stats["defense"]
    file = {
        **{k: summary[k] for k in ("season", "updatedAt", "through")},
        "keys": stats["keys"],
        "average": stats["average"],
        # [team, D-I games, average opponent's net rating, offense, defense]
        "teams": [
            [t["id"], t["games"], round(t["sos"], 2), offense[t["id"]], defense[t["id"]]]
            for t in rows if t["id"] in offense and t["sos"] is not None
        ],
    }
    (out / "stats.json").write_text(json.dumps(file, separators=(",", ":")) + "\n")


def publish(db, out, now, feed):
    today = now.astimezone(EASTERN).date()
    year, yesterday = season_of(today), (today - timedelta(days=1)).isoformat()
    season, record, forecasts = rate(db, year)
    # Nothing has been played before opening night.
    through = season.games[-1].day if season.games else yesterday
    table = season.fit(max(through, yesterday))
    tips = tipoffs(db, year)
    schools = record["schools"]
    games, fresh = [], {}
    last = (today + timedelta(days=AHEAD - 1)).isoformat()
    for gid, day, h, a, neutral, trip in record["schedule"]:
        if day < today.isoformat():
            continue
        f = table.predict(h, a, neutral, trip)
        fresh[gid] = [h, f.home, f.away, f.probability]
        if day <= last and gid in tips:
            games.append({
                "id": gid, "day": day, "tip": tips[gid], "home": h, "away": a,
                "neutral": bool(neutral),
                "ours": [round(f.home, 2), round(f.away, 2), round(f.probability, 4)],
                "torvik": torvik_pick(feed, day, h, a),
            })

    folder = out / "forecasts"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{today}.json"
    log = json.loads(path.read_text()) if path.exists() else {}
    slate = [g for g in games if g["day"] == today.isoformat()]
    added = save_picks(log, slate, now, through)
    if log:
        path.write_text(json.dumps(log, indent=1) + "\n")

    logs = {
        p.stem: json.loads(p.read_text())
        for p in sorted(folder.glob("*.json"))
        if season_of(date.fromisoformat(p.stem)) == year
    }
    finals = {(g.day, g.id): g.hs - g.av for g in season.games}
    rows = sorted(team_rows(season, table, schools, forecasts, through), key=lambda t: t["rank"])
    ready = results_in(db, yesterday)
    summary = {
        "format": FORMAT,
        "season": year,
        "updatedAt": now.isoformat(timespec="seconds"),
        "through": through,
        "complete": ready,
        "teams": [
            [t["id"], t["rank"], t["change"], *(round(t[k], 1) for k in ("off", "def", "net", "tempo")),
             t["wins"], t["games"] - t["wins"], t["conf"]]
            for t in rows
        ],
        "columns": ["id", "rank", "change", "off", "def", "net", "tempo", "wins", "losses", "conf"],
        "games": [
            {**g, "tip": g["tip"][0].isoformat() if g["tip"][1] else None} for g in games
        ],
        # Every game left, and past games with a saved pick:
        # [game, home team, home score, away score, home chance].
        "projections": [
            [gid, home, round(h, 1), round(a, 1), round(p, 3)]
            for gid, (home, h, a, p) in sorted(projections(fresh, tips, logs, now).items())
        ],
        "record": grade(logs, finals),
    }
    (out / "ratings.json").write_text(json.dumps(summary, separators=(",", ":")) + "\n")
    # Extra: a problem here must never keep the ratings and picks from being published.
    # The last stats.json stays up until the next good run.
    try:
        save_stats(db, out, year, rows, summary)
    except Exception as error:
        print(f"::warning::No team stats ({error!r})")
    print(
        f"Results through {through}{'' if ready else ', some still missing'}. "
        f"{len(slate)} games today, {added} picks saved. Record: {summary['record']}"
    )
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("freeze").add_argument("season", type=int)
    run = actions.add_parser("run")
    run.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.action == "freeze":
        path = freeze(args.season)
        print(f"Saved {path}, {path.stat().st_size / 1e6:.1f} MB")
        return
    now = datetime.now(UTC)
    local = now.astimezone(EASTERN)
    year = season_of(local.date())
    sync([year], nfl=False)
    build()
    with duckdb.connect(str(DATABASE), read_only=True) as db:
        db.execute("set threads=4; set enable_progress_bar=false")
        yesterday = (local.date() - timedelta(days=1)).isoformat()
        if local.hour < PATIENCE and not results_in(db, yesterday):
            print("Last night's results are not all in. Waiting for the next run.")
            return
        feed = torvik_feed(year)
        # Read the clock again: only games still to come may be logged.
        publish(db, args.out, datetime.now(UTC), feed)


if __name__ == "__main__":
    main()
