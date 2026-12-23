"""Work out this season's advanced player stats from public box scores.

Data: SportsDataverse's daily copies of ESPN's box scores, rosters and play-by-play (CC BY 4.0),
https://github.com/sportsdataverse/sportsdataverse-data. Only games between two Division I teams count.
Rate stats use the standard Dean Oliver formulas; box plus/minus follows
https://www.basketball-reference.com/about/bpm2.html, with Torvik's ratings for team strength.
"""
import argparse
from collections import defaultdict
import csv
from datetime import datetime, timezone
import importlib.util
import io
import json
import math
import os
from pathlib import Path
import tempfile
from urllib.request import Request, urlopen

spec = importlib.util.spec_from_file_location('torvik', Path(__file__).with_name('refresh-torvik.py'))
torvik = importlib.util.module_from_spec(spec)
spec.loader.exec_module(torvik)

OUTPUT = torvik.ROOT / 'public/data/players.json'
RATINGS = torvik.ROOT / 'public/data/torvik.json'
DEPLOYED = 'https://cbbscores.app/data/players.json'
RELEASES = 'https://github.com/sportsdataverse/sportsdataverse-data/releases/download/'
PLAYER_BOXES = 'espn_mens_college_basketball_player_boxscores/player_box_{season}.csv'
TEAM_BOXES = 'espn_mens_college_basketball_team_boxscores/team_box_{season}.csv'
ROSTERS = 'espn_mens_college_basketball_rosters/rosters_{season}.csv'
GROUPS = 'mbb_groups/mbb_team_group_seasons_{season}.csv'
PLAYS = 'espn_mens_college_basketball_pbp/play_by_play_{season}.parquet'
# A complete season has 365 teams and about 5,000 players; well short of that means something broke.
MIN_TEAMS, MIN_PLAYERS = 300, 2500

COUNTS = {
    'pts': 'points', 'fgm': 'field_goals_made', 'fga': 'field_goals_attempted', 'tpm': 'three_point_field_goals_made',
    'tpa': 'three_point_field_goals_attempted', 'ftm': 'free_throws_made', 'fta': 'free_throws_attempted',
    'orb': 'offensive_rebounds', 'drb': 'defensive_rebounds', 'ast': 'assists', 'stl': 'steals', 'blk': 'blocks',
    'tov': 'turnovers', 'pf': 'fouls',
}
WHOLE = ['gp', 'ftm', 'fta', 'twoa', 'tpm', 'tpa', 'rimm', 'rima']
TENTHS = ['minPct', 'mpg', 'ppg', 'rpg', 'apg', 'ortg', 'usg', 'efg', 'ts', 'orb', 'drb', 'ast', 'to', 'blk', 'stl', 'bpm', 'obpm', 'dbpm']
COLUMNS = ['id', 'name', 'team', 'conf', 'year', 'height', 'role', *WHOLE, *TENTHS]
YEARS = {'Freshman': 'Fr', 'Sophomore': 'So', 'Junior': 'Jr', 'Senior': 'Sr'}
ROLES = {'PG': 'Guard', 'SG': 'Guard', 'G': 'Guard', 'SF': 'Forward', 'PF': 'Forward', 'F': 'Forward', 'C': 'Center'}
# Listed positions on box plus/minus's scale, 1 (point guard) to 5 (center).
LISTED = {'PG': 1, 'SG': 2, 'G': 1.5, 'SF': 3, 'PF': 4, 'F': 3.5, 'C': 5}
# Share of a possession a free throw attempt uses in college.
FT = .475


def number(value):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return 0.0
    return value if math.isfinite(value) else 0.0


def ident(value):
    return str(value or '').split('.')[0]


def ratio(a, b):
    return a / b if b else 0.0


# ---------- adding up games ----------

def collect(player_rows, team_rows, d1):
    """Season totals by player and by team, from games between two D-I teams with full box scores."""
    boxes, opponents = {}, {}
    for row in team_rows:
        key = ident(row['game_id']), ident(row['team_id'])
        box = {k: number(row[column]) for k, column in COUNTS.items() if k != 'pts'}
        box['tov'] = number(row['total_turnovers']) or box['tov']
        box['pts'] = number(row['team_score'])
        boxes[key], opponents[key] = box, ident(row['opponent_team_id'])

    lines, minutes = {}, defaultdict(float)
    for row in player_rows:
        game, team, player = ident(row['game_id']), ident(row['team_id']), ident(row['athlete_id'])
        mp = number(row['minutes'])
        if mp > 0 and player.isdigit() and int(player) > 0 and (game, team, player) not in lines:
            lines[game, team, player] = row, mp
            minutes[game, team] += mp

    counted = {
        key for key, other in opponents.items()
        if key[1] in d1 and other in d1 and boxes[key]['fga'] and boxes.get((key[0], other), {}).get('fga') and minutes[key] and minutes[key[0], other]
    }
    teams = defaultdict(lambda: defaultdict(float))
    for key in counted:
        total = teams[key[1]]
        total['gp'] += 1
        total['mp'] += minutes[key]
        for k, v in boxes[key].items():
            total[k] += v

    players = {}
    for (game, team, player), (row, mp) in lines.items():
        if (game, team) not in counted:
            continue
        # A player who changes teams midseason has a line for each.
        p = players.setdefault((player, team), {
            'id': player, 'team': team, 'name': row['athlete_display_name'], 'pos': row['athlete_position_abbreviation'],
            'n': defaultdict(float), 'own': defaultdict(float), 'opp': defaultdict(float),
        })
        p['n']['gp'] += 1
        p['n']['mp'] += mp
        p['own']['mp'] += minutes[game, team]
        for k, column in COUNTS.items():
            p['n'][k] += number(row[column])
        for k in COUNTS:
            p['own'][k] += boxes[game, team][k]
            p['opp'][k] += boxes[game, opponents[game, team]][k]
    return players, teams, {game for game, _ in counted}


# ---------- rates ----------

def offensive_rating(n, own, opp):
    """Points produced per 100 possessions used (Dean Oliver, Basketball on Paper)."""
    share = ratio(n['mp'], own['mp'] / 5)
    rest_ast, rest_fgm = own['ast'] * share - n['ast'], own['fgm'] * share - n['fgm']
    assisted = share * 1.14 * ratio(own['ast'] - n['ast'], own['fgm']) + ratio(rest_ast, rest_fgm) * (1 - share)
    ft_pct, team_ft = ratio(n['ftm'], n['fta']), ratio(own['ftm'], own['fta'])
    field_points = n['pts'] - n['ftm']
    own_share = 1 - .5 * ratio(field_points, 2 * n['fga']) * assisted
    mates_fga, mates_fgm = own['fga'] - n['fga'], own['fgm'] - n['fgm']
    ast_part = .5 * ratio(own['pts'] - own['ftm'] - field_points, 2 * mates_fga) * n['ast']
    ft_part = (1 - (1 - ft_pct) ** 2) * FT * n['fta']

    team_scoring = own['fgm'] + (1 - (1 - team_ft) ** 2) * own['fta'] * FT
    team_play = ratio(team_scoring, own['fga'] + own['fta'] * FT + own['tov'])
    orb_pct = ratio(own['orb'], own['orb'] + opp['drb'])
    weight = ratio((1 - orb_pct) * team_play, (1 - orb_pct) * team_play + orb_pct * (1 - team_play))
    orb_part = n['orb'] * weight * team_play
    not_orb = 1 - ratio(own['orb'], team_scoring) * weight * team_play

    scoring = (n['fgm'] * own_share + ast_part + ft_part) * not_orb + orb_part
    missed = (n['fga'] - n['fgm']) * (1 - 1.07 * orb_pct) + (1 - ft_pct) ** 2 * FT * n['fta']
    used = scoring + missed + n['tov']
    mates_value = 2 * ratio(mates_fgm + .5 * (own['tpm'] - n['tpm']), mates_fgm)
    produced = (2 * (n['fgm'] + .5 * n['tpm']) * own_share + mates_value * ast_part + n['ftm']) * not_orb + orb_part * ratio(own['pts'], team_scoring)
    return 100 * produced / used if used > 0 else None


def possessions(box):
    return box['fga'] - box['orb'] + box['tov'] + FT * box['fta']


def rates(p, team):
    n, own, opp = p['n'], p['own'], p['opp']
    on = ratio(n['mp'], own['mp'] / 5)
    pct = lambda a, b: 100 * a / b if b > 0 else None
    used = n['fga'] + FT * n['fta'] + n['tov']
    p['on'], p['poss'] = on, (possessions(own) + possessions(opp)) / 2 * on
    p['stats'] = {
        'gp': n['gp'], 'ftm': n['ftm'], 'fta': n['fta'], 'twoa': n['fga'] - n['tpa'], 'tpm': n['tpm'], 'tpa': n['tpa'],
        'minPct': pct(n['mp'], team['mp'] / 5), 'mpg': n['mp'] / n['gp'], 'ppg': n['pts'] / n['gp'],
        'rpg': (n['orb'] + n['drb']) / n['gp'], 'apg': n['ast'] / n['gp'],
        'ortg': offensive_rating(n, own, opp),
        'usg': pct(used, (own['fga'] + FT * own['fta'] + own['tov']) * on),
        'efg': pct(n['fgm'] + .5 * n['tpm'], n['fga']), 'ts': pct(n['pts'], 2 * (n['fga'] + FT * n['fta'])),
        'orb': pct(n['orb'], (own['orb'] + opp['drb']) * on), 'drb': pct(n['drb'], (own['drb'] + opp['orb']) * on),
        'ast': pct(n['ast'], own['fgm'] * on - n['fgm']), 'to': pct(n['tov'], used),
        'blk': pct(n['blk'], (opp['fga'] - opp['tpa']) * on), 'stl': pct(n['stl'], p['poss']),
    }


# ---------- box plus/minus ----------

# Per 100 possessions, for position (or offensive role, for shots) 1 and 5.
BPM = {
    'pts': (.860, .860), 'tpm': (.389, .389), 'ast': (.580, 1.034), 'tov': (-.964, -.964), 'orb': (.613, .181), 'drb': (.116, .181),
    'stl': (1.369, 1.008), 'blk': (1.327, .703), 'pf': (-.367, -.367), 'fga': (-.560, -.780), 'fta': (-.246, -.343),
}
OBPM = {
    'pts': (.605, .605), 'tpm': (.477, .477), 'ast': (.476, .476), 'tov': (-.579, -.882), 'orb': (.606, .422), 'drb': (-.112, .103),
    'stl': (.177, .294), 'blk': (.725, .097), 'pf': (-.439, -.439), 'fga': (-.330, -.472), 'fta': (-.145, -.208),
}


def clamp(x):
    return min(5.0, max(1.0, x))


def centered(values, minutes):
    """Shift a team's positions or roles to average 3, staying within 1 to 5."""
    shift = 0.0
    for _ in range(20):
        shift += 3 - sum(clamp(v + shift) * m for v, m in zip(values, minutes)) / sum(minutes)
    return [clamp(v + shift) for v in values]


def box_plus_minus(squad, rating, average):
    """Adds bpm, obpm and dbpm to each of one team's players. `average` is the D-I average efficiency."""
    minutes = [p['n']['mp'] for p in squad]
    positions, roles = [], []
    for p in squad:
        n, own, on = p['n'], p['own'], p['on']
        share = lambda *keys: ratio(sum(n[k] for k in keys), sum(own[k] for k in keys) * on)
        position = 2.130 + 8.668 * share('orb', 'drb') - 2.486 * share('stl') + .992 * share('pf') - 3.536 * share('ast') + 1.667 * share('blk')
        positions.append((position * n['mp'] + LISTED.get(p['pos'], 3) * 50) / (n['mp'] + 50))
        shots, team_shots = n['fga'] + .44 * n['fta'], own['fga'] + .44 * own['fta']
        per_shot = ratio(own['pts'], team_shots)
        # Points are judged against teammates' efficiency, at one point per shot.
        p['pts'] = n['pts'] - (per_shot - 1) * shots
        threshold = ratio(n['pts'] - (per_shot - .33) * shots, .33 * team_shots * on)
        roles.append(((6 - 6.642 * share('ast') - 8.544 * threshold) * n['mp'] + 4 * 50) / (n['mp'] + 50))

    raw = []
    for p, position, role in zip(squad, centered(positions, minutes), centered(roles, minutes)):
        def total(weights):
            value = 0.0
            for k, (low, high) in weights.items():
                at = role if k in ('fga', 'fta') else position
                value += (low + (high - low) * (at - 1) / 4) * 100 * ratio(p['pts'] if k == 'pts' else p['n'][k], p['poss'])
            return value
        guard = max(0.0, 3 - position) / 2
        raw.append((total(BPM) - .818 * guard + 1.387 * (role - 3), total(OBPM) - 1.698 * guard + .430 * (role - 3)))

    # Shift everyone equally so the team adds up to its rating.
    on_floor = [m / (sum(minutes) / 5) for m in minutes]
    margin, offense = rating['adjOE'] - rating['adjDE'], rating['adjOE'] - average
    shift = (margin - sum(r[0] * w for r, w in zip(raw, on_floor))) / 5
    offense_shift = (offense - sum(r[1] * w for r, w in zip(raw, on_floor))) / 5
    for p, (total, attack) in zip(squad, raw):
        p['stats'].update(bpm=total + shift, obpm=attack + offense_shift, dbpm=total + shift - attack - offense_shift)


# ---------- publishing ----------

def convert(player_rows, team_rows, roster_rows, conferences, ratings, listed, rim):
    """Published rows, highest minutes first. `rim` maps (game, player) to shots made and tried at the rim, or is None."""
    players, teams, games = collect(player_rows, team_rows, set(conferences))
    rosters = {ident(r['athlete_id']): r for r in roster_rows}
    squads = defaultdict(list)
    for p in players.values():
        rates(p, teams[p['team']])
        squads[p['team']].append(p)
    average = sum(r['adjOE'] for r in ratings.values()) / len(ratings) if ratings else 0
    for team, squad in squads.items():
        if team in ratings:
            box_plus_minus(squad, ratings[team], average)
    at_rim = defaultdict(lambda: [0, 0])
    for (game, player), (made, tried) in (rim or {}).items():
        if game in games:
            at_rim[player][0] += made
            at_rim[player][1] += tried

    # One line per player: a midseason transfer keeps the team with more minutes.
    chosen = {}
    for p in sorted(players.values(), key=lambda p: p['n']['mp']):
        chosen[p['id']] = p
    rows = []
    for p in chosen.values():
        # The site only has pages for the teams it lists.
        if p['team'] not in listed:
            continue
        stats, bio = p['stats'], rosters.get(p['id'], {})
        if rim is not None:
            stats['rimm'], stats['rima'] = at_rim[p['id']]
        tenths = [None if stats.get(k) is None else round(stats[k], 1) for k in TENTHS]
        whole = [None if stats.get(k) is None else int(stats[k]) for k in WHOLE]
        rows.append([
            p['id'], p['name'], p['team'], conferences[p['team']], YEARS.get(bio.get('experience_display_value'), ''),
            (bio.get('height') or '').replace("' ", '-').replace('"', ''), ROLES.get(p['pos'], ''), *whole, *tenths,
        ])
    share = COLUMNS.index('minPct')
    return sorted(rows, key=lambda r: (-r[share], r[0]))


def fetch(path, season):
    request = Request(RELEASES + path.format(season=season), headers={'User-Agent': torvik.USER_AGENT})
    with urlopen(request, timeout=120) as response:
        return response.read()


def fetch_rows(path, season):
    return csv.DictReader(io.StringIO(fetch(path, season).decode('utf-8-sig')))


def rim_shots(season):
    """Layups, dunks and tip-ins made and tried, by (game, player)."""
    import duckdb  # the play-by-play is only practical to read as Parquet
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / 'plays.parquet'
        path.write_bytes(fetch(PLAYS, season))
        found = duckdb.execute(
            """select cast(cast(game_id as bigint) as varchar), cast(cast(athlete_id_1 as bigint) as varchar),
                      count(*) filter (where scoring_play), count(*)
               from read_parquet(?) where type_text in ('LayUpShot', 'DunkShot', 'TipShot') and athlete_id_1 is not null group by 1, 2""",
            [str(path)],
        ).fetchall()
    if not found:
        raise ValueError('No shots at the rim in the play-by-play')
    return {(game, player): (made, tried) for game, player, made, tried in found}


def check(feed, previous):
    """Refuse stats that look incomplete, so they never replace good ones. `previous` is this season's last feed."""
    players = feed['players']
    teams = {p[COLUMNS.index('team')] for p in players}
    if len(teams) < MIN_TEAMS or len(players) < MIN_PLAYERS:
        raise ValueError(f'Only {len(players)} players from {len(teams)} teams; refusing to publish')
    if previous and (len(players) < len(previous['players']) * .9 or feed['through'] < previous['through']):
        raise ValueError(f"{len(players)} players through {feed['through']}, was {len(previous['players'])} through {previous['through']}; refusing to publish")


def refresh(season, now, previous):
    groups = {r['team_id']: r['conference_id'].split(':')[-1] for r in fetch_rows(GROUPS, season) if r['subdivision_id'] == 'mbb:d1'}
    listed = {t['id'] for t in json.loads((torvik.ROOT / 'src/data/teams.json').read_text(encoding='utf-8'))}
    feed = json.loads(RATINGS.read_text(encoding='utf-8'))
    ratings = feed.get('ratings') or {} if feed['season'] == season else {}
    if not ratings:
        print('::warning::No team ratings for this season; box plus/minus is left out')
    try:
        rim = rim_shots(season)
    except Exception as error:  # noqa: BLE001 - everything else is still worth publishing
        print(f'::warning::No play-by-play ({error}); shooting at the rim is left out')
        rim = None
    team_rows = list(fetch_rows(TEAM_BOXES, season))
    players = convert(fetch_rows(PLAYER_BOXES, season), team_rows, fetch_rows(ROSTERS, season), groups, ratings, listed, rim)
    through = max((r['game_date'] for r in team_rows), default='')
    print(f'{len(players)} players for season {season}, through {through}.')
    result = {'season': season, 'updatedAt': now.isoformat(), 'through': through, 'columns': COLUMNS, 'players': players}
    check(result, previous if previous and previous['season'] == season else None)
    return result


def last_feed(history):
    feeds = []
    for load in (
        lambda: json.loads(history.read_text(encoding='utf-8')) if history else None,
        lambda: json.loads(OUTPUT.read_text(encoding='utf-8')),
        lambda: torvik.fetch(DEPLOYED),
    ):
        try:
            feed = load()
            if feed and feed['players'] and feed['season'] and feed['through'] and feed['columns'] == COLUMNS:
                datetime.fromisoformat(feed['updatedAt'])
                feeds.append(feed)
        except Exception:  # noqa: BLE001, S110 - any of these can be missing
            pass
    return max(feeds, key=lambda feed: feed['updatedAt'], default=None)


def main():
    now = datetime.now(timezone.utc)
    parser = argparse.ArgumentParser()
    parser.add_argument('--season', type=int, default=now.year + (now.month >= 7))
    season = parser.parse_args().season
    history = Path(os.environ['PLAYERS_HISTORY']) if os.environ.get('PLAYERS_HISTORY') else None
    feed = last_feed(history)
    try:
        feed = refresh(season, now, feed)
    except Exception as error:
        # Annotations can be read without signing in; the log can't.
        print(f'::error::Player stats: {type(error).__name__}: {error}')
        raise
    finally:
        # Even after a failure, publish the last good stats.
        if feed:
            torvik.write(OUTPUT, feed)
            if history:
                torvik.write(history, feed)


if __name__ == '__main__':
    main()
