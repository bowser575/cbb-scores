"""Build stints from starters and substitution batches. Reject ambiguous team-games."""

import csv
import tempfile
from collections import defaultdict
from itertools import groupby
from pathlib import Path


def reconstruct(roster, changes, periods):
    """Return (status, [(first event, last event, sorted five, seconds)])."""
    if not changes:
        return "no substitutions", []
    five = {pid for pid, starter, minutes in roster if starter and pid is not None}
    expected = {pid: minutes for pid, starter, minutes in roster if pid is not None}
    if len(five) != 5:
        return "invalid starters", []
    played = defaultdict(int)
    stints = []
    start, elapsed = 1, 0
    duration = 2400 + 300 * (periods - 2)

    def close(end, now):
        if start <= end:
            stints.append((start, end, sorted(five), now - elapsed))
        for pid in five:
            played[pid] += now - elapsed

    # Group only consecutive substitution records. A free throw may split two
    # different rotations at exactly the same displayed time.
    for (_, now), batch in groupby(
        enumerate(changes), lambda pair: (pair[1][0] - pair[0], pair[1][1])
    ):
        rows = [row for i, row in batch]
        outs = [out for n, sec, out, inc in rows if out is not None]
        ins = [inc for n, sec, out, inc in rows if inc is not None]
        if now is None or not elapsed <= now <= duration:
            return "invalid clock", []
        if len(outs) + len(ins) != len(rows) or len(outs) != len(ins):
            return "unpaired substitution", []
        if (
            not set(outs) <= five
            or not set(ins) <= expected.keys()
            or len(set(outs)) != len(outs)
            or len(set(ins)) != len(ins)
        ):
            return "invalid player", []
        # Close on the first substitution itself. The clock can run
        # between adjacent batches even when no action is recorded.
        close(rows[0][0], now)
        five = (five - set(outs)) | set(ins)
        if len(five) != 5:
            return "invalid five", []
        start, elapsed = rows[-1][0] + 1, now
    close(2147483647, duration)
    if any(
        expected[p] is None or abs(played[p] / 60 - expected[p]) > 2
        for p in expected
        if p in played or expected[p]
    ):
        return "minutes mismatch", []
    return "ok", stints


def build_lineups(db, season, directory):
    if not db.execute("select count(*) from events where is_substitution").fetchall()[
        0
    ][0]:
        return
    rosters = defaultdict(list)
    for game, team, pid, starter, minutes in db.execute(
        """
        select game_id,team_id,athlete_id,starter,minutes from players where season=?
    """,
        [season],
    ).fetchall():
        rosters[game, team].append((pid, starter, minutes))
    changes = db.execute("""
        select game_id::bigint, team_id::bigint, game_play_number::int,
               (case when period_number<=2 then period_number*1200
                     else 2400+(period_number-2)*300 end - clock_minutes*60-clock_seconds)::int,
               sub_out_player_id::bigint, sub_in_player_id::bigint, periods
        from events join audits using(game_id)
        where is_substitution and team_id is not null and status='ok'
        order by 1,2,3
    """)

    def stream():
        while rows := changes.fetchmany(10000):
            yield from rows

    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        stints, checks = Path(tmp) / "stints.csv", Path(tmp) / "checks.csv"
        with stints.open("w") as f, checks.open("w") as g:
            write, audit = csv.writer(f), csv.writer(g)
            for key, batch in groupby(stream(), lambda r: r[:2]):
                rows = list(batch)
                status, result = reconstruct(
                    rosters[key], [r[2:6] for r in rows], rows[0][6]
                )
                audit.writerow([*key, status])
                for first, last, five, seconds in result:
                    write.writerow([*key, first, last, *five, seconds])
        for table, path in [("stints", stints), ("rotation_checks", checks)]:
            if path.stat().st_size:
                db.execute(f"copy {table} from ? (format csv)", [str(path)])
