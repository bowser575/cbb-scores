from datetime import datetime, timedelta, timezone
import importlib.util
import json
import os
import tempfile
import unittest
from unittest import mock
from pathlib import Path

spec = importlib.util.spec_from_file_location('players', Path(__file__).with_name('refresh-players.py'))
players = importlib.util.module_from_spec(spec)
spec.loader.exec_module(players)


def box(player, name, jersey, team='127'):
    return {'athlete_id': player, 'athlete_display_name': name, 'athlete_jersey': jersey, 'team_id': team}


def row(name, jersey='6', pid='1', team='Michigan St.', season='2027'):
    value = ['1'] * 78
    value[0], value[1], value[27], value[31], value[32] = name, team, jersey, season, pid
    return value


ROSTERS = players.rosters([
    box('10', 'Jordan Scott', '6'), box('10', 'Jordan Scott', '6'), box('11', 'Jeremy Fears Jr.', '1'),
    box('12', 'José Peña', '4'), box('13', 'Cam Ward', '3'), box('-5', 'Walk On', '9'), box('20', 'Sam Scott', '6', '150'),
])
IDS = {players.torvik.normalize('Michigan St.'): '127'}


class PlayersTest(unittest.TestCase):
    def match(self, name, jersey=''):
        return players.match(name, jersey, ROSTERS['127'])

    def test_names_match_through_suffixes_accents_and_spacing(self):
        self.assertEqual(self.match('Jordan Scott'), '10')
        self.assertEqual(self.match('Jeremy Fears'), '11')
        self.assertEqual(self.match('Jose Pena'), '12')

    def test_nicknames_need_the_jersey_number(self):
        self.assertEqual(self.match('Cameron Ward', '3'), '13')
        self.assertIsNone(self.match('Cameron Ward', '8'))
        self.assertIsNone(self.match('Cameron Ward'))

    def test_unknown_players_and_other_teams_do_not_match(self):
        self.assertIsNone(self.match('Sam Scott'))
        self.assertIsNone(self.match('Walk On', '9'))

    def convert(self, *rows, known=None):
        return [(p[2], p[1]) for p in players.convert(rows, 2027, IDS, ROSTERS, known or {})]

    def test_convert_keeps_unmatched_players_without_an_id(self):
        self.assertEqual(self.convert(row('Jordan Scott'), row('New Guy', '50', '2')), [('Jordan Scott', '10'), ('New Guy', '')])
        self.assertEqual(self.convert(row('New Guy', '50', '2'), known={'2': '99'}), [('New Guy', '99')])
        self.assertEqual(self.convert(row('Jordan Scott', team='Nowhere')), [])

    def test_two_players_never_share_a_page(self):
        self.assertEqual(self.convert(row('Jordan Scott'), row('Jay Scott', '6', '2')), [('Jordan Scott', ''), ('Jay Scott', '')])

    def test_wrong_season_or_shape_fails(self):
        for bad in (row('Jordan Scott', season='2026'), ['Jordan Scott']):
            with self.assertRaises(ValueError):
                self.convert(bad)

    def test_torvik_is_asked_once_a_day(self):
        now = datetime(2026, 12, 23, 21, tzinfo=timezone.utc)
        feed = lambda hours, season=2027: {'season': season, 'columns': players.COLUMNS, 'updatedAt': (now - timedelta(hours=hours)).isoformat()}
        self.assertTrue(players.is_fresh(feed(13), 2027, now))
        self.assertFalse(players.is_fresh(feed(24), 2027, now))
        self.assertFalse(players.is_fresh(feed(1, 2026), 2027, now))
        self.assertFalse(players.is_fresh(None, 2027, now))

    def published(self, count, teams=350, linked=True):
        rows = []
        for i in range(count):
            p = [None] * len(players.COLUMNS)
            p[0], p[1], p[players.COLUMNS.index('team')] = str(i), str(i) if linked else '', str(i % teams)
            rows.append(p)
        return rows

    def test_incomplete_stats_are_refused(self):
        full = self.published(5000)
        players.check(full, None)
        players.check(full, {'players': self.published(5100)})
        for bad, previous in (
            ([], None), (self.published(1000), None), (self.published(5000, teams=40), None),
            (self.published(5000, linked=False), None), (self.published(4000), {'players': full}),
        ):
            with self.assertRaises(ValueError):
                players.check(bad, previous)

    def test_a_failed_refresh_still_counts_as_asking_and_keeps_the_last_stats(self):
        old = {'season': 2027, 'columns': players.COLUMNS, 'updatedAt': '2026-12-01T00:00:00+00:00', 'players': [['1', '10']]}
        with tempfile.TemporaryDirectory() as folder:
            history, output = Path(folder) / 'cache/players.json', Path(folder) / 'out/players.json'
            for start in (None, old):
                for path in Path(folder).rglob('*.json'):
                    path.unlink()
                if start:
                    players.torvik.write(history, start)
                with mock.patch.object(players, 'OUTPUT', output), mock.patch.object(players.torvik, 'fetch', side_effect=OSError), \
                        mock.patch.object(players, 'fetch_csv', return_value='') as download, mock.patch('builtins.print'), \
                        mock.patch.dict(os.environ, PLAYERS_HISTORY=str(history)), mock.patch('sys.argv', ['refresh', '--season', '2027']):
                    with self.assertRaises(ValueError):
                        players.main()
                    asked = download.call_count
                    self.assertGreater(asked, 0)
                    players.main()
                    self.assertEqual(download.call_count, asked)
                self.assertEqual(json.loads(output.read_text()) if output.exists() else None, start)


if __name__ == '__main__':
    unittest.main()
