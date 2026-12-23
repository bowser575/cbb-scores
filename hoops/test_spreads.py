"""Point-spread sign, archived fields and common-sample checks."""

from unittest import TestCase

from .ratings import Game
from .spreads import ats, grade, metrics, torvik_archive, torvik_margin


class SpreadTests(TestCase):
    def test_grades(self):
        self.assertEqual(grade(5, 7, 4.5), "win")
        self.assertEqual(grade(5, 3, 4.5), "loss")
        self.assertEqual(grade(-3, -6, -4.5), "loss")
        self.assertEqual(grade(-3, -2, -4.5), "win")
        self.assertEqual(grade(4, 6, 4), "push")
        self.assertEqual(grade(7, 4, 4), "pass")
        self.assertEqual(grade(-5, 1, 0), "loss")
        self.assertEqual(ats([(4, 6, 4), (5, 7, 4.5), (7, 4, 4)])["rate"], 1)
        self.assertIsNone(ats([(4, 6, 4)])["rate"])

    def test_archived_scores_and_order(self):
        row = [None] * 55
        row[0:2] = ["abc", "11/5/25"]
        row[8], row[14] = "Away", "Home"
        row[13], row[19] = 60, 90
        row[54] = ["abc", "11/5/25", "projection", "71.2", "75.7", "78", "70"]
        ids = {"Home": "3", "Away": "2"}
        entries = torvik_archive([row], ids, str)
        game = Game(1, "2025-11-05", 3, 2, True, 70, 78, 72, 40, "plays")
        self.assertAlmostEqual(torvik_margin(game, entries), 4.5)
        self.assertIsNone(torvik_margin(game._replace(hs=71), entries))
        self.assertEqual(torvik_archive([row, row], ids, str), {})

    def test_same_games(self):
        report = metrics(
            [
                (6, 7, 5, 4, 8, 7.5),
                (5, 5, 3, None, None, None),
                (1, 4, None, 6, 2, None),
            ]
        )
        self.assertEqual(report["all"]["lined"], 2)
        self.assertEqual(report["torvik"]["lined"], 1)
        self.assertEqual(report["kenpom"]["games"], 2)
        self.assertEqual(report["kenpom"]["models"]["HoopsDB"]["win"], 1)
        self.assertEqual(report["kenpom"]["models"]["KenPom"]["loss"], 1)
        self.assertEqual(report["torvik"]["models"]["Torvik"]["linedMae"], 2)
        self.assertEqual(sum(b["n"] for b in report["bands"]), 2)
