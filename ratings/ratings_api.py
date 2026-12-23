"""Read-only daily rankings, game history, projections and fixed-bracket odds."""

import json
from datetime import date, timedelta
from functools import lru_cache
from zipfile import ZipFile

from .ratings import Game, Prior, Season, Settings
from .replay import HERE, INDEX, VERSION


def ranks(table):
    ids = sorted(table.teams, key=lambda t: (-table.teams[t].net, t))
    return {t: i for i, t in enumerate(ids, 1)}


def team_rows(season, table, schools, forecasts, through):
    rank = ranks(table)
    previous = ranks(
        season.fit((date.fromisoformat(through) - timedelta(days=7)).isoformat())
    )
    rows = {}
    for tid, pos in rank.items():
        team = table.teams[tid]
        name, conf = schools[tid]
        rows[tid] = {
            "id": tid,
            "name": name,
            "conf": conf,
            "rank": pos,
            "change": previous[tid] - pos,
            "off": team.offense,
            "def": team.defense,
            "net": team.net,
            "tempo": team.pace,
            "court": team.court,
            "games": 0,
            "wins": 0,
            "expected": 0.0,
            "sos": 0.0,
            "used": 0,
        }
    for g, (_, _, _, p, _) in zip(season.games, forecasts, strict=True):
        if g.day > through:
            break
        for t, o, w, prob in [
            (g.home, g.away, g.hs > g.av, p),
            (g.away, g.home, g.av > g.hs, 1 - p),
        ]:
            row = rows[t]
            row["games"] += 1
            row["wins"] += w
            row["used"] += g.poss is not None
            row["expected"] += prob
            row["sos"] += table.teams[o].net
    for row in rows.values():
        row["luck"] = row["wins"] - row["expected"] if row["games"] else None
        row["sos"] = row["sos"] / row["games"] if row["games"] else None
    return list(rows.values())


def four_factors(games, boxes, tid, through):
    """Pool numerator and denominator totals over the same complete games."""
    totals = [[0.0] * 7 for _ in range(2)]
    trips = 0.0
    n = 0
    for g in games:
        if g.day > through:
            break
        if tid not in (g.home, g.away) or g.poss is None or str(g.id) not in boxes:
            continue
        pair = boxes[str(g.id)]
        if not all(str(i) in pair for i in (g.home, g.away)):
            continue
        for side, i in enumerate((tid, g.away if tid == g.home else g.home)):
            for j, v in enumerate(pair[str(i)]):
                totals[side][j] += v
        trips += g.poss
        n += 1

    def rates(side):
        made, threes, fga, fta, tov, oreb, _ = totals[side]
        dreb = totals[1 - side][6]
        return [
            (made + 0.5 * threes) / fga if fga else None,
            tov / trips if trips else None,
            oreb / (oreb + dreb) if oreb + dreb else None,
            fta / fga if fga else None,
        ]

    return {"n": n, "offense": rates(0), "defense": rates(1)}


class RatingsStore:
    def __init__(self, path=INDEX):
        self.path = path
        with ZipFile(path) as z:
            self.summary = json.loads(z.read("summary.json"))
        if self.summary["version"] != VERSION:
            raise ValueError("Rebuild the ratings archive.")
        self.conf = {
            int(c["id"]): c["short"]
            for c in json.loads((HERE.parent / "src/data/conferences.json").read_text())
        }
        self.latest = max(self.summary["seasons"])

        self.load = lru_cache(maxsize=3)(self.load)
        self.daily = lru_cache(maxsize=5)(self.daily)

    def load(self, year):
        with ZipFile(self.path) as z:
            record = json.loads(z.read(f"{year}.json"))
        schools = {
            int(t): (name, self.conf.get(cid, str(cid)))
            for t, (name, cid) in record["schools"].items()
        }
        prior = {int(t): Prior(*fields) for t, fields in record["prior"].items()}
        season = Season(
            [Game(*g) for g in record["games"]],
            schools,
            prior,
            record["base"],
            Settings(**self.summary["settings"]),
            record["updates"],
            record.get("counts"),
            record.get("blend"),
            record.get("trips"),
            {int(t): p for t, p in record.get("bases", {}).items()},
        )
        return (
            season,
            schools,
            record["forecasts"],
            record["schedule"],
            record.get("boxes", {}),
        )

    def daily(self, year, through):
        season, schools, forecasts, _, _ = self.load(year)
        table = season.fit(through)
        return table, team_rows(season, table, schools, forecasts, through)

    def query(self, action, params):
        def param(key, default=""):
            return params.get(key, [default])[0]

        if action == "summary":
            return self.summary
        year = param("season", self.latest)
        if year not in self.summary["seasons"]:
            raise ValueError("Unknown season.")
        info = self.summary["seasons"][year]
        through = date.fromisoformat(param("through", info["end"])).isoformat()
        if not info["start"] <= through <= info["end"]:
            raise ValueError("Date outside this season's results.")
        season, schools, forecasts, schedule, boxes = self.load(year)
        table, rows = self.daily(year, through)
        if action == "table":
            # Only show the current unplayed slate. Historical tournament pairings
            # would reveal which teams advanced after the selected date.
            upcoming = []
            if year == self.latest and through == info["end"]:
                for gid, day, h, a, neutral, trip in schedule:
                    if (
                        through
                        < day
                        <= (date.fromisoformat(through) + timedelta(days=7)).isoformat()
                    ):
                        upcoming.append(
                            {
                                "day": day,
                                "homeId": h,
                                "awayId": a,
                                "neutral": neutral,
                                **table.predict(h, a, neutral, trip)._asdict(),
                            }
                        )
            return {
                "season": year,
                "through": through,
                "mean": table.mean,
                "pace": table.pace,
                "teams": rows,
                "schedule": upcoming,
            }
        if action == "matchup":
            pick = int(param("home")), int(param("away")), param("neutral") == "1"
            f = table.predict(*pick)
            return {**f._asdict(), "margin": f.margin, "edge": table.edge(*pick)}
        if action == "bracket":
            ids = [int(t) for t in param("seeds").split(",")]
            return table.bracket(ids)
        if action == "team":
            tid = int(param("id"))
            if tid not in schools:
                raise ValueError("Unknown team.")
            history = []
            for g, (h, a, pace, p, _) in zip(season.games, forecasts, strict=True):
                if g.day > through:
                    break
                if tid not in (g.home, g.away):
                    continue
                home = tid == g.home
                history.append(
                    {
                        "id": g.id,
                        "day": g.day,
                        "site": "N" if g.neutral else "H" if home else "A",
                        "opponent": g.away if home else g.home,
                        "points": g.hs if home else g.av,
                        "allowed": g.av if home else g.hs,
                        "probability": p if home else 1 - p,
                        "forecast": (h - a) if home else (a - h),
                        "source": g.source,
                    }
                )
            future = []
            if year == self.latest and through == info["end"]:
                for gid, day, h, a, neutral, trip in schedule:
                    if tid in (h, a) and day > through:
                        f = table.predict(h, a, neutral, trip)
                        future.append(
                            {
                                "day": day,
                                "site": "N" if neutral else "H" if tid == h else "A",
                                "opponent": a if tid == h else h,
                                "probability": f.probability
                                if tid == h
                                else 1 - f.probability,
                                "forecast": f.margin if tid == h else -f.margin,
                            }
                        )
            trend = []
            for day in sorted({g["day"] for g in history} | {through}):
                snapshot = season.fit(day)
                trend.append(
                    {
                        "day": day,
                        "rank": ranks(snapshot)[tid],
                        "net": snapshot.teams[tid].net,
                    }
                )
            return {
                "games": history,
                "upcoming": future,
                "trend": trend,
                "factors": four_factors(season.games, boxes, tid, through),
            }
        raise ValueError("Unknown ratings request.")
