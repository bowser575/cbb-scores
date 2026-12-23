"""Team stats from two hand-checked games, plus ones that must not count."""

from unittest import TestCase

import duckdb

from .team_stats import KEYS, team_stats

BOX = "m a m3 a3 ftm fta orb drb tov ast blk stl pts".split()
COLUMNS = (
    "field_goals_made field_goals_attempted three_point_field_goals_made three_point_field_goals_attempted "
    "free_throws_made free_throws_attempted offensive_rebounds defensive_rebounds total_turnovers assists "
    "blocks steals team_score"
).split()


class TeamStatsTests(TestCase):
    def setUp(self):
        self.db = duckdb.connect()
        self.db.execute("create table games(season int, game_id int, home_id int, away_id int, final bool, home_conf int, away_conf int)")
        # Game 2 is against a non-D-I team, 3 is from another season and 4 is unfinished.
        self.db.execute("insert into games values (2027,1,1,2,true,8,7),(2027,2,1,9,true,8,null),(2026,3,1,2,true,8,7),(2027,4,1,2,false,8,7)")
        self.db.execute(f"create table team_boxes(season int, game_id int, team_id int, {','.join(c + ' int' for c in COLUMNS)})")
        one = [4, 10, 2, 4, 3, 4, 2, 6, 3, 2, 1, 2, 13]
        two = [3, 10, 1, 5, 1, 2, 4, 3, 1, 3, 2, 1, 8]
        for season, game, teams in ((2027, 1, (1, 2)), (2027, 2, (1, 9)), (2026, 3, (2, 1)), (2027, 4, (2, 1))):
            for team, box in zip(teams, (one, two)):
                self.db.execute(f"insert into team_boxes values ({','.join(map(str, [season, game, team, *box]))})")
        self.db.execute("""create table plays(season int, game_id int, team_id int, is_field_goal bool, is_made_shot bool,
            points_attempted int, shot_family varchar, possession_start_type varchar, seconds_into_possession int,
            is_second_chance_play bool, text varchar)""")

    def shots(self, team, rows):
        for made, points, family, start, seconds, second in rows:
            self.db.execute("insert into plays values (2027,1,?,true,?,?,?,?,?,?,?)",
                            [team, made, points, family, start, seconds, second, f"{'Three' if points == 3 else 'Two'} Point Shot"])

    def both(self):
        plain = (False, 2, "jump_shot", "after_made_fg", 15, False)
        self.shots(1, [
            (True, 3, "jump_shot", "after_def_rebound", 6, False),  # Fast break.
            (False, 2, "layup", "after_live_ball_turnover", 3, False),  # Fast break off a turnover.
            (True, 2, "dunk", "after_def_rebound", 5, True),  # A putback is not a fast break.
            (True, 2, "layup", "after_def_rebound", 7, False),
            *[plain] * 6,
        ])
        self.shots(2, [plain] * 10)

    def test_box_rates_and_opponents(self):
        self.both()
        stats = team_stats(self.db, 2027)
        self.assertEqual(set(stats["offense"]), {1, 2})
        one = dict(zip(KEYS, stats["offense"][1]))
        self.assertEqual((one["efg"], one["three"], one["two"], one["ft"]), (50, 50, 33.333, 75))
        self.assertEqual((one["orb"], one["blk"], one["threeRate"], one["ast"]), (40, 33.333, 40, 50))
        self.assertEqual(one["ftr"], 40)
        # 10-2+3+1.9 and 10-4+1+0.95 trips, averaged.
        self.assertEqual((one["to"], one["stl"]), (round(300 / 10.425, 3), round(100 / 10.425, 3)))
        self.assertAlmostEqual(one["pts3"] + one["pts2"] + one["ptsFt"], 100, 1)
        self.assertEqual(stats["defense"][2], stats["offense"][1])
        self.assertEqual(stats["defense"][1], stats["offense"][2])
        self.assertEqual(stats["average"][KEYS.index("efg")], 42.5)

    def test_play_types(self):
        self.both()
        one = dict(zip(KEYS, team_stats(self.db, 2027)["offense"][1]))
        self.assertEqual((one["rim"], one["rimRate"], one["mid"], one["midRate"]), (66.667, 30, 0, 60))
        self.assertEqual((one["fast"], one["fastRate"], one["half"]), (75, 20, 25))
        self.assertEqual((one["second"], one["offTo"]), (100, 0))

    def test_incomplete_play_by_play_is_left_out(self):
        self.shots(1, [(True, 2, "layup", "after_made_fg", 9, False)] * 10)
        self.shots(2, [(True, 2, "layup", "after_made_fg", 9, False)] * 4)
        one = dict(zip(KEYS, team_stats(self.db, 2027)["offense"][1]))
        self.assertIsNone(one["rim"])
        self.assertEqual(one["efg"], 50)

    def test_both_teams_need_complete_play_by_play(self):
        shot = (True, 2, "layup", "after_made_fg", 9, False)
        # 8 of 10 shots is too few, for either team.
        for counts, known in (((10, 9), True), ((10, 8), False), ((8, 10), False), ((10, 12), False)):
            self.db.execute("delete from plays")
            for team, n in zip((1, 2), counts):
                self.shots(team, [shot] * n)
            for side in ("offense", "defense"):
                rim = team_stats(self.db, 2027)[side][1][KEYS.index("rim")]
                self.assertEqual(rim, 100 if known else None, counts)

    def test_shots_off_turnovers(self):
        plain = (False, 2, "jump_shot", "after_made_fg", 15, False)
        self.shots(1, [
            (True, 3, "jump_shot", "after_live_ball_turnover", 20, False),
            (False, 2, "layup", "after_dead_ball_turnover", 9, False),
            (True, 2, "layup", "after_live_ball_turnover", 9, True),  # Its own second chance.
            *[plain] * 7,
        ])
        self.shots(2, [plain] * 10)
        self.assertEqual(dict(zip(KEYS, team_stats(self.db, 2027)["offense"][1]))["offTo"], 75)

    def test_shots_without_a_point_value_use_the_description(self):
        self.both()
        expected = team_stats(self.db, 2027)
        self.db.execute("update plays set points_attempted=0")
        self.assertEqual(team_stats(self.db, 2027), expected)
