"""Fetch Torvik's bulk schedule and team ratings once per build; publish a small same-origin feed.

Column reference: https://adamcwisports.blogspot.com/p/data.html
Unknown teams are skipped rather than matched fuzzily to the wrong school.

Once a game ends Torvik's feed replaces its win chance with the result (exactly 0 or 1), so the last
real prediction is carried over from the previous feed: a copy the deploy workflow keeps
(TORVIK_HISTORY), the live site's, or the committed one.
"""
import argparse
from datetime import datetime, timedelta, timezone
import json
import math
import os
from pathlib import Path
import re
import unicodedata
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
# Torvik's WAF allows "cbbscores.app" in the User-Agent for .json files (agreed with Bart Torvik).
USER_AGENT = 'cbbscores.app/1.0 (+https://cbbscores.app)'
DEPLOYED = 'https://cbbscores.app/data/torvik.json'
# An old feed's prediction for a game further ahead than this is too stale to call the pregame one.
MAX_AGE = timedelta(days=7)


def normalize(name):
    name = unicodedata.normalize('NFKD', name).encode('ascii', 'ignore').decode().lower()
    name = re.sub(r'\b(state|saint)\b', 'st', name)
    return re.sub(r'[^a-z0-9]', '', name)


def team_ids():
    teams = json.loads((ROOT / 'src/data/teams.json').read_text(encoding='utf-8'))
    ids = {normalize(t['name']): t['id'] for t in teams}
    aliases = json.loads((ROOT / 'scripts/torvik-aliases.json').read_text(encoding='utf-8'))
    for name, target in aliases.items():
        ids[normalize(name)] = ids[normalize(target)]
    return ids


def convert(rows, ids):
    games, missing = {}, set()
    for row in rows:
        if not isinstance(row, list) or len(row) < 20:
            raise ValueError('Unexpected Torvik schedule schema')
        first, second = ids.get(normalize(row[8])), ids.get(normalize(row[14]))
        if not first or not second:
            missing.update(n for n in (row[8], row[14]) if normalize(n) not in ids)
            continue
        try:
            day = datetime.strptime(row[1], '%m/%d/%y').strftime('%Y%m%d')
            # Never coerce blanks to zero, or substitute actual results for projections.
            p1, s1, p2, s2 = (float(row[i]) for i in (12, 13, 18, 19))
            if not all(math.isfinite(v) for v in (p1, s1, p2, s2)):
                continue
            # Exactly 0 or 1 is a finished game's result, not a prediction.
            if not (0 < p1 < 1 and 0 < p2 < 1 and abs(p1 + p2 - 1) < .01 and 0 < s1 < 200 and 0 < s2 < 200):
                continue
        except (ValueError, TypeError):
            continue
        key = '|'.join((day, *sorted((first, second))))
        if key in games:
            raise ValueError(f'Ambiguous duplicate matchup: {key}')
        games[key] = {'teams': {first: {'score': s1, 'winProbability': p1}, second: {'score': s2, 'winProbability': p2}}}
    return games, sorted(missing)


def carry_over(games, previous, season, today):
    """Add the last real predictions for games already played, from earlier feeds, newest first."""
    kept = dict(games)
    for feed in previous:
        if feed.get('season') != season:
            continue
        fetched = datetime.fromisoformat(feed['updatedAt']).replace(tzinfo=None)
        for key, game in feed.get('games', {}).items():
            day = datetime.strptime(key.split('|')[0], '%Y%m%d')
            if key in kept or day > today or day - fetched > MAX_AGE:
                continue
            if all(0 < team['winProbability'] < 1 for team in game['teams'].values()):
                kept[key] = game
    return kept


def previous_feeds(output, history):
    feeds = []
    for name, load in (
        ('saved history', lambda: json.loads(history.read_text(encoding='utf-8')) if history else None),
        ('live site', lambda: fetch(DEPLOYED)),
        ('committed cache', lambda: json.loads(output.read_text(encoding='utf-8'))),
    ):
        try:
            feed = load()
            if feed:
                datetime.fromisoformat(feed['updatedAt'])
                feeds.append(feed)
        except Exception as error:  # noqa: BLE001
            print(f'No previous predictions from the {name} ({error}).')
    return sorted(feeds, key=lambda feed: feed['updatedAt'], reverse=True)


def write(path, feed):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(feed, separators=(',', ':')) + '\n', encoding='utf-8')
    temporary.replace(path)


def convert_ratings(rows, ids):
    """team_results.json rows: [0] T-Rank, [1] team, [4] AdjO, [5] AdjO rank, [6] AdjD, [7] AdjD rank, [8] Barthag, [44] AdjT."""
    ratings = {}
    for row in rows:
        if not isinstance(row, list) or len(row) < 45:
            raise ValueError('Unexpected Torvik ratings schema')
        team = ids.get(normalize(row[1])) if isinstance(row[1], str) else None
        if not team:
            continue
        try:
            rank, oe_rank, de_rank = (int(row[i]) for i in (0, 5, 7))
            oe, de, barthag, tempo = (float(row[i]) for i in (4, 6, 8, 44))
        except (ValueError, TypeError):
            continue
        if not all(math.isfinite(v) for v in (oe, de, barthag, tempo)) or not 0 <= barthag <= 1 or rank < 1:
            continue
        ratings[team] = {'rank': rank, 'adjOE': oe, 'adjOERank': oe_rank, 'adjDE': de, 'adjDERank': de_rank,
                         'barthag': barthag, 'tempo': tempo}
    return ratings


def fetch(url):
    with urlopen(Request(url, headers={'User-Agent': USER_AGENT, 'Accept': 'application/json'}), timeout=45) as response:
        return json.load(response)


def main():
    now = datetime.now(timezone.utc)
    parser = argparse.ArgumentParser()
    parser.add_argument('--season', type=int, default=now.year + (now.month >= 7))
    args = parser.parse_args()
    output = ROOT / 'public/data/torvik.json'
    history = Path(os.environ['TORVIK_HISTORY']) if os.environ.get('TORVIK_HISTORY') else None
    previous = previous_feeds(output, history)
    try:
        payload = refresh(args.season, now, previous)
    except Exception:
        # Publish the newest feed there is, so a failed fetch can't roll the site back to the committed one.
        if previous:
            write(output, previous[0])
        raise
    write(output, payload)
    if history:
        write(history, payload)


def refresh(season, now, previous):
    url = f'https://barttorvik.com/{season}_super_sked.json'
    rows = fetch(url)
    if not isinstance(rows, list) or not rows:
        raise ValueError('Empty or invalid Torvik feed')
    ids = team_ids()
    games, missing = convert(rows, ids)
    if not games:
        raise ValueError('No usable predictions; refusing to replace the cache')
    predicted = len(games)
    today = (now - timedelta(hours=5)).replace(tzinfo=None)  # US game dates
    games = carry_over(games, previous, season, today)
    # Ratings are a bonus: a failed ratings fetch keeps the cached ratings rather than dropping predictions.
    try:
        ratings = convert_ratings(fetch(f'https://barttorvik.com/{season}_team_results.json'), ids)
        if not ratings:
            raise ValueError('No usable ratings')
    except Exception as error:  # noqa: BLE001
        print(f'Ratings refresh failed ({error}); keeping cached ratings.')
        ratings = next((f['ratings'] for f in previous if f.get('season') == season and f.get('ratings')), {})
    payload = {'season': season, 'updatedAt': now.isoformat(), 'source': url, 'games': games, 'ratings': ratings}
    print(f'{predicted} current predictions, {len(games) - predicted} kept from before tip-off, '
          f'and {len(ratings)} team ratings for season {season}.')
    if missing:
        print('Unmatched D-I names: ' + ', '.join(n for n in missing if '(' not in n))
    return payload


if __name__ == '__main__':
    main()
