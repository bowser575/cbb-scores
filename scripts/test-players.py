import contextlib
import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

spec = importlib.util.spec_from_file_location('players', Path(__file__).with_name('refresh-players.py'))
players = importlib.util.module_from_spec(spec)
spec.loader.exec_module(players)

LINE = dict(points=20, field_goals_made=8, field_goals_attempted=15, three_point_field_goals_made=2, three_point_field_goals_attempted=5, free_throws_made=2,
            free_throws_attempted=4, offensive_rebounds=2, defensive_rebounds=6, assists=4, steals=2, blocks=1, turnovers=3, fouls=2)
RATING = {'adjOE': 115, 'adjDE': 95}


def player_row(player, team, game='1', minutes='40', position='G', **line):
    return {'game_id': game, 'team_id': team, 'athlete_id': player, 'minutes': minutes, 'athlete_display_name': f'Player {player}',
            'athlete_position_abbreviation': position, **{**LINE, **line}}


def team_row(team, opponent, rows, game='1'):
    mine = [r for r in rows if r['team_id'] == team and r['game_id'] == game]
    total = {k: sum(r[k] for r in mine) for k in LINE}
    return {'game_id': game, 'team_id': team, 'opponent_team_id': opponent, 'team_score': total['points'], 'total_turnovers': '', 'game_date': '2026-12-21', **total}


def season(changes=None, games=(('1', '10', '20'),)):
    """Five even players a side playing every minute, unless `changes` says otherwise."""
    rows = [player_row(f'{team}{i}', team, game, **(changes or {}).get(f'{team}{i}', {})) for game, *sides in games for team in sides for i in range(5)]
    return rows, [team_row(a, b, rows, game) for game, *sides in games for a, b in (sides, sides[::-1])]


def convert(rows, teams, ratings=None, d1=('10', '20'), listed=('10', '20'), rosters=(), rim=None):
    found = players.convert(rows, teams, rosters, {t: 'acc' for t in d1}, ratings or {}, set(listed), rim)
    return {p[0]: dict(zip(players.COLUMNS, p)) for p in found}


class PlayersTest(unittest.TestCase):
    def test_rates_match_hand_calculations(self):
        p = convert(*season())['100']
        self.assertEqual((p['gp'], p['minPct'], p['ppg'], p['rpg'], p['twoa']), (1, 100, 20, 8, 10))
        self.assertEqual(p['efg'], 60.0)  # (8 + 0.5 * 2) / 15
        self.assertEqual(p['ts'], 59.2)  # 20 / (2 * (15 + 0.475 * 4))
        self.assertEqual(p['usg'], 20.0)  # one of five equal players
        self.assertEqual(p['to'], 15.1)  # 3 / (15 + 1.9 + 3)
        self.assertEqual(p['orb'], 5.0)  # 2 / (10 + 30)
        self.assertEqual(p['drb'], 15.0)  # 6 / (30 + 10)
        self.assertEqual(p['ast'], 12.5)  # 4 / (40 - 8)
        self.assertEqual(p['blk'], 2.0)  # 1 / (75 - 25)
        self.assertEqual(p['stl'], 2.2)  # 2 / (75 - 10 + 15 + 9.5)

    def test_equal_teammates_share_the_team_offensive_rating(self):
        rating = convert(*season())['100']['ortg']
        self.assertAlmostEqual(rating, 100 * 100 / 89.5, delta=3)

    def test_box_plus_minus_adds_up_to_the_team_rating(self):
        found = convert(*season({'100': {'points': 30, 'field_goals_made': 13}}), {'10': RATING, '20': {'adjOE': 95, 'adjDE': 115}})
        mine = [p for p in found.values() if p['team'] == '10']
        self.assertAlmostEqual(sum(p['bpm'] for p in mine), 20, delta=.3)
        self.assertAlmostEqual(sum(p['obpm'] for p in mine), 10, delta=.3)
        self.assertEqual(max(mine, key=lambda p: p['bpm'])['id'], '100')
        self.assertIsNone(convert(*season())['100']['bpm'], 'No ratings, no box plus/minus')

    def test_only_games_between_division_one_teams_count(self):
        rows, teams = season(games=(('1', '10', '20'), ('2', '10', '99')))
        found = convert(rows, teams)
        self.assertEqual(found['100']['gp'], 1)
        self.assertNotIn('990', found)

    def test_games_without_a_full_box_score_are_skipped(self):
        rows, teams = season(games=(('1', '10', '20'), ('2', '10', '20')))
        teams[-1]['field_goals_attempted'] = ''
        self.assertEqual(convert(rows, teams)['100']['gp'], 1)

    def test_players_with_no_shots_or_minutes(self):
        idle = {k: 0 for k in LINE}
        found = convert(*season({'100': idle, '101': {**idle, 'minutes': '0'}}), {'10': RATING})
        self.assertIsNone(found['100']['efg'])
        self.assertIsNone(found['100']['ortg'])
        self.assertEqual(found['100']['usg'], 0)
        self.assertNotIn('101', found)

    def test_transfers_appear_once_for_their_main_team(self):
        rows, _ = season(games=(('1', '10', '20'), ('2', '10', '20')))
        rows.append(player_row('100', '20', '2', minutes='5'))
        rows = [r for r in rows if not (r['athlete_id'] == '100' and r['game_id'] == '2' and r['team_id'] == '10')]
        teams = [team_row(a, b, rows, g) for g in '12' for a, b in (('10', '20'), ('20', '10'))]
        self.assertEqual(convert(rows, teams)['100']['team'], '10')

    def test_bios_rim_shots_and_unlisted_teams(self):
        roster = [{'athlete_id': '100', 'experience_display_value': 'Sophomore', 'height': '6\' 8"'}]
        p = convert(*season(), rosters=roster, rim={('1', '100'): (3, 4), ('9', '100'): (5, 5)})['100']
        self.assertEqual((p['year'], p['height'], p['role'], p['rimm'], p['rima']), ('So', '6-8', 'Guard', 3, 4))
        found = convert(*season(), listed=('20',))
        self.assertEqual({p['team'] for p in found.values()}, {'20'})
        self.assertIsNone(found['200']['rima'], 'No play-by-play is unknown, not zero')

    def feed(self, count, teams=350, through='2026-12-21'):
        rows = [[str(i), '', str(i % teams)] + [None] * (len(players.COLUMNS) - 3) for i in range(count)]
        return {'season': 2027, 'columns': players.COLUMNS, 'updatedAt': '2026-12-22T00:00:00+00:00', 'through': through, 'players': rows}

    def test_incomplete_or_older_stats_are_refused(self):
        full = self.feed(5000)
        players.check(full, None)
        players.check(full, self.feed(5100, through='2026-12-20'))
        for bad, previous in ((self.feed(0), None), (self.feed(1000), None), (self.feed(5000, teams=40), None),
                              (self.feed(4000), full), (self.feed(5000, through='2026-12-20'), full)):
            with self.assertRaises(ValueError):
                players.check(bad, previous)

    def test_a_failed_refresh_keeps_the_last_stats(self):
        for start in (None, self.feed(3)):
            with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(None):
                history, output = Path(folder) / 'cache/players.json', Path(folder) / 'out/players.json'
                if start:
                    players.torvik.write(history, start)
                with mock.patch.object(players, 'OUTPUT', output), mock.patch.object(players.torvik, 'fetch', side_effect=OSError), \
                        mock.patch.object(players, 'fetch', side_effect=OSError('down')), \
                        mock.patch.dict(os.environ, PLAYERS_HISTORY=str(history)), mock.patch('sys.argv', ['refresh', '--season', '2027']):
                    with self.assertRaises(OSError):
                        players.main()
                self.assertEqual(json.loads(output.read_text()) if output.exists() else None, start)


if __name__ == '__main__':
    unittest.main()
