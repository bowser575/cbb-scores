"""Fetch Torvik's player stats at most once a day; publish the ones the site shows, keyed by ESPN ids.

Source: https://barttorvik.com/getadvstats.php?year=YYYY&csv=1, with the columns named in the header
file linked from https://adamcwisports.blogspot.com/p/data.html. It has no ESPN ids, so players are
matched by team and name against public box scores. Anyone unmatched is listed without a link; a
player is never given someone else's stats.
"""
import argparse
from collections import defaultdict
import csv
from datetime import datetime, timedelta, timezone
import importlib.util
import io
import json
import math
import os
from pathlib import Path
import re
import unicodedata
from urllib.request import Request, urlopen

spec = importlib.util.spec_from_file_location('torvik', Path(__file__).with_name('refresh-torvik.py'))
torvik = importlib.util.module_from_spec(spec)
spec.loader.exec_module(torvik)

OUTPUT = torvik.ROOT / 'public/data/players.json'
DEPLOYED = 'https://cbbscores.app/data/players.json'
BOXES = ('https://github.com/sportsdataverse/sportsdataverse-data/releases/download/'
         'espn_mens_college_basketball_player_boxscores/player_box_{season}.csv')
# Deploys run several times a day; Torvik is only asked again after this long.
FRESH = timedelta(hours=18)
# A complete file has about 365 teams and 5,000 players; well short of that means something broke.
MIN_TEAMS, MIN_PLAYERS = 300, 2500

# Published name, column in Torvik's file, decimals kept.
NUMBERS = [
    ('gp', 3, 0), ('minPct', 4, 1), ('ortg', 5, 1), ('usg', 6, 1), ('efg', 7, 1), ('ts', 8, 1), ('orb', 9, 1),
    ('drb', 10, 1), ('ast', 11, 1), ('to', 12, 1), ('ftm', 13, 0), ('fta', 14, 0), ('twoa', 17, 0), ('tpm', 19, 0), ('tpa', 20, 0),
    ('blk', 22, 1), ('stl', 23, 1), ('rimm', 36, 0), ('rima', 37, 0), ('bpm', 50, 1), ('obpm', 51, 1),
    ('dbpm', 52, 1), ('mpg', 54, 1), ('rpg', 59, 1), ('apg', 60, 1), ('ppg', 63, 1),
]
COLUMNS = ['pid', 'id', 'name', 'team', 'conf', 'year', 'height', 'role', *(name for name, _, _ in NUMBERS)]
SUFFIXES = {'jr', 'sr', 'ii', 'iii', 'iv', 'v', 'lll'}


def name_parts(name):
    name = unicodedata.normalize('NFKD', name).encode('ascii', 'ignore').decode().lower()
    parts = re.sub(r'[^a-z]+', ' ', re.sub(r"[.'`]", '', name)).split()
    while len(parts) > 2 and parts[-1] in SUFFIXES:
        parts.pop()
    return parts


def rosters(rows):
    """ESPN players by team id, from box score rows."""
    teams = defaultdict(dict)
    for row in rows:
        player = row['athlete_id'].split('.')[0]
        parts = name_parts(row['athlete_display_name'])
        if player.isdigit() and int(player) > 0 and parts:
            teams[row['team_id'].split('.')[0]][player] = (parts, row['athlete_jersey'].split('.')[0])
    return teams


def match(name, jersey, roster):
    """The one ESPN id on a roster with this name, or this last name and jersey number; else None."""
    parts = name_parts(name)
    if not parts:
        return None
    for same in (
        lambda other, number: ''.join(other) == ''.join(parts),
        lambda other, number: other[-1] == parts[-1] and jersey != '' and number == jersey,
    ):
        found = [player for player, (other, number) in roster.items() if same(other, number)]
        if len(found) == 1:
            return found[0]
    return None


def number(value, digits):
    try:
        value = float(value)
    except ValueError:
        return None
    if not math.isfinite(value):
        return None
    return round(value, digits) if digits else int(round(value))


def convert(rows, season, team_ids, teams, known):
    """Published rows, highest minutes first. `known` holds earlier matches by Torvik's player id."""
    players, claimed = [], defaultdict(list)
    for row in rows:
        if len(row) < 66 or row[31] != str(season):
            raise ValueError('Unexpected Torvik player schema')
        team = team_ids.get(torvik.normalize(row[1]))
        if not team:
            continue
        values = [number(row[i], digits) for _, i, digits in NUMBERS]
        if not values[0]:
            continue
        espn = match(row[0], row[27], teams.get(team, {})) or known.get(row[32]) or ''
        if espn:
            claimed[espn].append(len(players))
        players.append([row[32], espn, row[0], team, row[2], row[25], row[26], row[64], *values])
    # Two players matched to one ESPN page means at least one is wrong.
    for indexes in claimed.values():
        if len(indexes) > 1:
            for i in indexes:
                players[i][1] = ''
    return sorted(players, key=lambda p: -(p[COLUMNS.index('minPct')] or 0))


def fetch_csv(url):
    with urlopen(Request(url, headers={'User-Agent': torvik.USER_AGENT}), timeout=90) as response:
        return response.read().decode('utf-8-sig')


def check(players, previous):
    """Refuse stats that look incomplete, so they never replace good ones. `previous` is this season's last feed."""
    team = COLUMNS.index('team')
    teams = {p[team] for p in players}
    linked = sum(bool(p[1]) for p in players)
    if len(teams) < MIN_TEAMS or len(players) < MIN_PLAYERS:
        raise ValueError(f'Only {len(players)} players from {len(teams)} teams; refusing to publish')
    # Players only get added during a season.
    if previous and len(players) < len(previous['players']) * .9:
        raise ValueError(f"{len(players)} players, down from {len(previous['players'])}; refusing to publish")
    if linked < len(players) * .8:
        raise ValueError(f'Only {linked} of {len(players)} players matched; refusing to publish')


def refresh(season, now, previous):
    rows = list(csv.reader(io.StringIO(fetch_csv(f'https://barttorvik.com/getadvstats.php?year={season}&csv=1'))))
    if previous and (previous['season'] != season or previous['columns'][:2] != COLUMNS[:2]):
        previous = None
    known = {}
    if previous:
        known = {p[0]: p[1] for p in previous['players'] if p[1]}
    try:
        teams = rosters(csv.DictReader(io.StringIO(fetch_csv(BOXES.format(season=season)))))
    except Exception as error:  # noqa: BLE001
        if not known:
            raise
        print(f'Box scores unavailable ({error}); using earlier matches.')
        teams = {}
    players = convert(rows, season, torvik.team_ids(), teams, known)
    linked = sum(bool(p[1]) for p in players)
    print(f'{len(players)} players for season {season}, {linked} matched to ESPN.')
    check(players, previous)
    return {'season': season, 'updatedAt': now.isoformat(), 'columns': COLUMNS, 'players': players}


def last_feed(history):
    feeds = []
    for load in (
        lambda: json.loads(history.read_text(encoding='utf-8')) if history else None,
        lambda: json.loads(OUTPUT.read_text(encoding='utf-8')),
        lambda: torvik.fetch(DEPLOYED),
    ):
        try:
            feed = load()
            if feed and feed['players'] and feed['season'] and feed['columns']:
                datetime.fromisoformat(feed['updatedAt'])
                feeds.append(feed)
        except Exception:  # noqa: BLE001, S110 - any of these can be missing
            pass
    return max(feeds, key=lambda feed: feed['updatedAt'], default=None)


def is_fresh(feed, season, now):
    return bool(feed) and feed['season'] == season and feed['columns'] == COLUMNS and now - datetime.fromisoformat(feed['updatedAt']) < FRESH


def recently_asked(path, season, now):
    """Whether Torvik was already asked for this, even if the answer couldn't be used."""
    try:
        asked = json.loads(path.read_text(encoding='utf-8'))
        return asked['season'] == season and asked['columns'] == COLUMNS and now - datetime.fromisoformat(asked['at']) < FRESH
    except Exception:  # noqa: BLE001 - missing or unreadable means no record of asking
        return False


def main():
    now = datetime.now(timezone.utc)
    parser = argparse.ArgumentParser()
    parser.add_argument('--season', type=int, default=now.year + (now.month >= 7))
    season = parser.parse_args().season
    history = Path(os.environ['PLAYERS_HISTORY']) if os.environ.get('PLAYERS_HISTORY') else None
    asked = history.with_name('players-asked.json') if history else None
    feed = last_feed(history)
    try:
        if is_fresh(feed, season, now):
            print(f"Player stats from {feed['updatedAt']} are recent enough; not asking Torvik again.")
        elif asked and recently_asked(asked, season, now):
            print('The last try at new player stats failed; not asking Torvik again yet.')
        else:
            if asked:
                # Recorded first, so a failure further on still counts as today's download.
                torvik.write(asked, {'season': season, 'columns': COLUMNS, 'at': now.isoformat()})
            feed = refresh(season, now, feed)
    finally:
        # Even after a failure, publish the last good stats.
        if feed:
            torvik.write(OUTPUT, feed)
            if history:
                torvik.write(history, feed)


if __name__ == '__main__':
    main()
