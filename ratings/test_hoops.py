"""Offline unit tests, plus archive checks when a local warehouse is available."""

import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch

import duckdb

from . import archive
from .build import DATABASE, HERE, elo, verify
from .lineups import reconstruct
from .questions import EXAMPLES, ask
from .server import game, summary


class ArchiveTests(TestCase):
    def test_cache_repair_and_failed_refresh(self):
        with (
            TemporaryDirectory() as d,
            patch.object(archive, "ROOT", Path(d)),
            patch.object(archive, "download") as download,
        ):
            (Path(d) / "current").mkdir()
            asset = {
                "name": "games.csv",
                "id": 1,
                "updated_at": "2026-01-01",
                "size": 3,
                "browser_download_url": "https://example.org/games.csv",
                "digest": "sha256:" + hashlib.sha256(b"abc").hexdigest(),
            }
            download.side_effect = lambda url, path: path.write_bytes(b"abc")
            self.assertTrue(archive.save(asset))
            self.assertFalse(archive.save(asset))
            self.assertEqual(download.call_count, 1)
            record = archive.sources()["games.csv"]
            raw = Path(d) / record["path"]
            raw.write_bytes(b"bad")
            self.assertTrue(archive.save(asset))
            self.assertEqual(raw.read_bytes(), b"abc")
            download.side_effect = lambda url, path: path.write_bytes(b"bad")
            with self.assertRaises(ValueError):
                archive.save({**asset, "id": 2})
            self.assertEqual(archive.sources()["games.csv"]["id"], 1)
            self.assertEqual(raw.read_bytes(), b"abc")


class BasketballTests(TestCase):
    def test_possession_boundaries(self):
        with duckdb.connect() as db:
            db.execute("""create table events as
                select 7 game_id, n game_play_number, period period_number, 10 clock_minutes,
                    0 clock_seconds,team team_id,1 home_team_id,2 away_team_id,
                    hs home_score,avs away_score,kind='fg' is_field_goal,kind in ('ft','tech') is_free_throw,
                    kind='oreb' is_offensive_rebound,kind='to' is_turnover,kind type_text,kind as text,
                    if(kind='tech','technical','regular') ft_trip_kind, made scoring_play, pts score_value
                from (values
                  (1,1,1,'fg',false,3,0,0),(2,1,1,'oreb',false,0,0,0),
                  (3,1,1,'fg',true,0,2,0),(4,1,1,'ft',true,1,3,0),
                  (5,1,2,'to',false,0,3,0),(6,1,2,'fg',true,2,3,2),
                  (7,1,1,'ft',true,1,4,2),(8,1,2,'tech',true,1,4,3),
                  (9,1,1,'ft',true,1,5,3),(10,2,1,'fg',true,3,8,3),
                  (11,3,1,'fg',true,2,10,3)
                ) data(n,period,team,kind,made,pts,hs,avs)""")
            db.execute(
                (HERE / "possessions.sql").read_text().split("insert into audits")[0]
            )
            trips = db.execute(
                "select team_id,points,fga,fta,second_chance,turnover from trips order by possession"
            ).fetchall()
            self.assertEqual(
                trips,
                [
                    (1, 3, 2, 1, True, False),
                    (2, 0, 0, 0, False, True),
                    (2, 2, 1, 0, False, False),
                    (1, 2, 0, 2, False, False),
                    (1, 3, 1, 0, False, False),
                    (1, 2, 1, 0, False, False),
                ],
            )

    def test_consecutive_batches_and_overtime(self):
        roster = [(i, True, 45) for i in range(1, 5)] + [(5, True, 44), (6, False, 1)]
        changes = [
            (3, 500, 5, None),
            (4, 500, None, 6),
            (5, 560, 6, None),
            (6, 560, None, 5),
        ]
        status, rows = reconstruct(roster, changes, 3)
        self.assertEqual(status, "ok")
        self.assertEqual([r[3] for r in rows], [500, 60, 2140])
        self.assertEqual(rows[1][2], [1, 2, 3, 4, 6])
        self.assertEqual(
            reconstruct(roster, changes[:-1], 3), ("unpaired substitution", [])
        )
        self.assertEqual(reconstruct(roster, changes, 2), ("minutes mismatch", []))
        self.assertEqual(reconstruct(roster, [], 2), ("no substitutions", []))

    def test_elo_uses_pregame_information(self):
        games = [
            (2024, 1, 1, 2, 64, 60, True),
            (2025, 2, 1, 2, 60, 64, True),
            (2027, 3, 1, 2, 70, 80, False),
        ]
        first, second, third = list(elo(games, 70, 28))
        self.assertEqual(first[1], 0.5)
        self.assertAlmostEqual(second[2], 1500 + 0.6 * 14)
        self.assertGreater(second[1], 0.5)
        self.assertEqual(third[2], 1500)
        self.assertGreater(third[1], 0.5)
        for row in (first, second, third):
            self.assertAlmostEqual(row[2] + row[3], row[4] + row[5])


@skipUnless(DATABASE.exists(), "Run refresh for warehouse integration checks")
class WarehouseTests(TestCase):
    def test_warehouse(self):
        with duckdb.connect(str(DATABASE), read_only=True) as db:
            verify(db)
            data = summary(db)
            self.assertGreaterEqual(data["games"], data["qualified"])
            self.assertGreaterEqual(data["qualified"], data["rotations"])
            with self.assertRaises(ValueError):
                ask(db, "drop table games")
            with self.assertRaises(ValueError):
                ask(db, "compare 2026 and 2025")

    def test_playground(self):
        with duckdb.connect(str(DATABASE), read_only=True) as db:
            years = {r[0] for r in db.execute("from coverage").fetchall()}
            if not {2024, 2025, 2026} <= years:
                self.skipTest("Full example suite requires seasons 2024–26")
            for q in EXAMPLES:
                if (
                    "NFL" in q
                    and not db.execute(
                        "select * from duckdb_tables() where table_name='football'"
                    ).fetchall()
                ):
                    continue
                with self.subTest(question=q):
                    self.assertTrue(ask(db, q)["rows"])
            rate = ask(db, EXAMPLES[1])
            matches = ask(db, rate["title"].replace("Win rate", "Show wins"))
            self.assertEqual(min(rate["rows"][0][1], 100), len(matches["rows"]))
            self.assertTrue(all(r[3] > r[4] and r[5] >= 10 for r in matches["rows"]))
            leaders = ask(db, "Top 3 players by scoring for Michigan State in 2025")
            self.assertEqual(len(leaders["rows"]), 3)
            self.assertTrue(all(row[1] == "Michigan State" for row in leaders["rows"]))
            g = game(db, 401828464)
            self.assertEqual(max(a - h for _, _, a, h, _ in g["points"]), 30)
            self.assertEqual(g["points"][-1][2:4], (77, 79))
