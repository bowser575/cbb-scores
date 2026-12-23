"""How much farther the visitor traveled than the home side.

cities.csv holds one point per venue city, from the 2023 Census gazetteer with a few
added by hand. A team's base is where it hosted most often in its latest earlier
season, so nothing from the season being forecast is used. Unknown places count as
no difference.
"""

import csv
from collections import Counter, defaultdict
from math import asin, cos, log1p, radians, sin, sqrt

from .build import HERE

SCALE = 300  # Miles. Each further mile matters less.
YEARS_BACK = 5


def miles(a, b):
    x, y, u, v = map(radians, (*a, *b))
    h = sin((u - x) / 2) ** 2 + cos(x) * cos(u) * sin((v - y) / 2) ** 2
    return 3959 * 2 * asin(min(1, sqrt(h)))


def trip(home, away, venue):
    """Positive when the away team came from farther. Each argument is (lat, lon) or None."""
    if not (home and away and venue):
        return 0.0
    return round(log1p(miles(away, venue) / SCALE) - log1p(miles(home, venue) / SCALE), 4)


def load_places(db):
    """({game: venue point}, {(team, season): Counter of venue points it hosted at})."""
    columns = {
        c
        for (c,) in db.execute(
            "select column_name from information_schema.columns where table_name='schedules'"
        ).fetchall()
    }
    needed = {"venue_address_city", "venue_address_state", "home_id", "neutral_site"}
    if not needed <= columns:
        return {}, {}
    with (HERE / "cities.csv").open(newline="") as f:
        points = {
            (r["state"], r["city"]): (float(r["lat"]), float(r["lon"]))
            for r in csv.DictReader(f)
        }
    venues, hosted = {}, defaultdict(Counter)
    for game, year, team, neutral, city, state in db.execute("""
        select game_id::bigint, season, home_id::bigint, neutral_site,
               venue_address_city, venue_address_state
        from schedules where season>=2003 and venue_address_city is not null
        order by season, game_id""").fetchall():
        point = points.get((state, city))
        if point:
            venues[game] = point
            if not neutral:
                hosted[team, year][point] += 1
    return venues, hosted


def bases(teams, year, hosted):
    found = {}
    for t in teams:
        for back in range(1, YEARS_BACK + 1):
            if hosted.get((t, year - back)):
                found[t] = hosted[t, year - back].most_common(1)[0][0]
                break
    return found
