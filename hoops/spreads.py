"""Matched point-spread comparisons. Internally every forecast is home minus away."""

import argparse
import csv
import hashlib
import json
import math
import runpy
from datetime import UTC, datetime
from statistics import fmean

from .build import DATABASE, HERE

ROOT = DATABASE.parent / "benchmarks"
TORVIK_SCRIPT = HERE.parent / "scripts/refresh-torvik.py"


def torvik_archive(rows, ids, normalize):
    """The results field stores game-time projections separately from revised scores."""
    found = {}
    for row in rows:
        if len(row) < 55 or not isinstance(row[54], list):
            continue
        result = row[54]
        if len(result) < 7 or result[0] != row[0] or result[1] != row[1]:
            continue
        a, b = (ids.get(normalize(row[i])) for i in (8, 14))
        if not a or not b or a == b:
            continue
        try:
            day = datetime.strptime(row[1], "%m/%d/%y").date().isoformat()
            pa, pb, sa, sb = map(float, result[3:7])
        except (TypeError, ValueError):
            continue
        if not (0 < pa < 200 and 0 < pb < 200 and sa > 0 and sb > 0):
            continue
        key = "|".join([day, *sorted((a, b))])
        # An ambiguous team/date match is never resolved with the final score.
        found[key] = {a: [pa, sa], b: [pb, sb]} if key not in found else None
    return {k: v for k, v in found.items() if v}


def sync(years, local=False):
    ROOT.mkdir(parents=True, exist_ok=True)
    script = runpy.run_path(str(TORVIK_SCRIPT))
    ids=script["team_ids"]()
    # Historical D-I members and alternative names missing from the current directory.
    extra={"Saint Francis":"2598","St. Francis NY":"2597","Queens":"2511","Lindenwood":"2815",
           "Southern Indiana":"88","Hartford":"42","Savannah St.":"2542"}
    ids.update({script["normalize"](k):v for k,v in extra.items()})
    for year in years:
        url = f"https://barttorvik.com/{year}_super_sked.json"
        rows = (
            json.loads((ROOT / f"{year}.json").read_text())
            if local
            else script["fetch"](url)
        )
        games = torvik_archive(rows, ids, script["normalize"])
        if not games:
            raise ValueError(f"No archived projections for {year}")
        dest = ROOT / f"torvik-{year}.json"
        data = {
            "url": url,
            "saved": datetime.now(UTC).isoformat(),
            "sha256": hashlib.sha256(json.dumps(rows).encode()).hexdigest(),
            "games": games,
        }
        tmp = dest.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, separators=(",", ":")))
        tmp.replace(dest)
        print(year, len(games), "archived projections")


def kenpom_rows(path):
    if not path.exists():
        return {}
    result = {}
    with path.open(newline="") as f:
        for row in csv.DictReader(f):
            gid = int(row["game_id"])
            if gid in result:
                raise ValueError(f"Duplicate KenPom game {gid}")
            margin = float(row["home_margin"])
            spread = float(row["home_spread"]) if row.get("home_spread") else None
            if not (abs(margin) < 100 and (spread is None or abs(spread) < 100)):
                raise ValueError(f"Invalid line for {gid}")
            result[gid] = (row["day"], row["home"], row["away"], margin, spread)
    return result


def torvik_margin(game, entries):
    home, away = str(game.home), str(game.away)
    key = "|".join([game.day, *sorted([home, away])])
    pair = entries.get(key)
    if not pair or pair[home][1] != game.hs or pair[away][1] != game.av:
        return None
    return pair[home][0] - pair[away][0]


def grade(actual, prediction, market):
    """Positive market margin is a negative listed spread for the home team."""
    if math.isclose(prediction, market, rel_tol=0, abs_tol=1e-9):
        return "pass"
    if actual == market:
        return "push"
    return "win" if (prediction > market) == (actual > market) else "loss"


def ats(rows):
    counts = {"win": 0, "loss": 0, "push": 0, "pass": 0}
    for actual, prediction, market in rows:
        counts[grade(actual, prediction, market)] += 1
    n = counts["win"] + counts["loss"]
    return {**counts, "n": len(rows), "rate": counts["win"] / n if n else None}


def metrics(records):
    # One observation is (actual, HoopsDB, market, Torvik, KenPom, notebook market).
    result = {}
    for name, idx in [("all", None), ("torvik", 3), ("kenpom", 4)]:
        group = [r for r in records if r[idx] is not None] if idx else records
        if idx == 4:
            group = [r for r in group if r[3] is not None]
        if not group:
            continue
        models = {"HoopsDB": 1}
        if idx:
            models["Torvik"] = 3
        if idx == 4:
            models["KenPom"] = 4
        line = 5 if idx == 4 else 2
        matched = [r for r in group if r[line] is not None]
        rates = {}
        for model, i in models.items():
            rates[model] = {
                "mae": fmean(abs(r[0] - r[i]) for r in group),
                "linedMae": fmean(abs(r[0] - r[i]) for r in matched)
                if matched
                else None,
                **ats([(r[0], r[i], r[line]) for r in matched]),
            }
        result[name] = {
            "games": len(group),
            "lined": len(matched),
            "models": rates,
            "marketMae": fmean(abs(r[0] - r[line]) for r in matched)
            if matched
            else None,
        }
    result["bands"] = []
    for lower, upper in [(0, 1), (1, 2), (2, 3), (3, 5), (5, math.inf)]:
        band = [
            (r[0], r[1], r[2])
            for r in records
            if r[2] is not None and lower <= abs(r[1] - r[2]) < upper
        ]
        result["bands"].append(
            {
                "label": f"{lower} to <{upper}" if math.isfinite(upper) else "5+",
                **ats(band),
            }
        )
    return result


def collect(year, record, lines, kp, root=ROOT):
    path = root / f"torvik-{year}.json"
    entries = json.loads(path.read_text())["games"] if path.exists() else {}
    records = []
    for game, (h, a, *_) in zip(record["games"], record["forecasts"], strict=True):
        t = torvik_margin(game, entries)
        k = notebook = None
        if game.id in kp:
            day, home, away, k, spread = kp[game.id]
            if (day, home, away) != (
                game.day,
                record["schools"][game.home][0],
                record["schools"][game.away][0],
            ):
                raise ValueError(f"KenPom teams or date mismatch for {game.id}")
            notebook = -spread if spread is not None else lines.get(game.id)
        records.append((game.hs - game.av, h - a, lines.get(game.id), t, k, notebook))
    return records


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Cache archived Torvik point projections for the next ratings replay."
    )
    parser.add_argument("years", type=int, nargs="+")
    parser.add_argument(
        "--local", action="store_true", help="Read local YEAR.json bulk files"
    )
    args = parser.parse_args()
    sync(args.years, args.local)
