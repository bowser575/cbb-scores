"""Build a replaceable local DuckDB warehouse from verified season snapshots."""

from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb

from .archive import ROOT, digest, sources
from .lineups import build_lineups

HERE = Path(__file__).parent
DATABASE = ROOT / "hoops.duckdb"


def elo(games, advantage, k):
    """Pregame forecasts and postgame ratings. Regress returning teams each season."""
    previous = {}
    current = {}
    year = None
    for season, gid, home, away, hs, av, neutral in games:
        if year != season:
            previous, current = (current if year == season - 1 else {}), {}
            year = season
        h, a = [
            current.get(t, 1500 + 0.6 * (previous.get(t, 1500) - 1500))
            for t in (home, away)
        ]
        prob = 1 / (1 + 10 ** ((a - h - (0 if neutral else advantage)) / 400))
        delta = k * ((1 if hs > av else 0.5 if hs == av else 0) - prob)
        current[home], current[away] = h + delta, a - delta
        yield gid, prob, h, a, current[home], current[away]


def ratings(db, table, advantage, k):
    games = db.execute(f"""
        select season, game_id, home_id, away_id, home_score, away_score, neutral
        from {table} where final order by season, game_date, game_id
    """).fetchall()
    rows = list(elo(games, advantage, k))
    # Use a single columnar insert instead of a transaction per game.
    db.execute(
        f"""create table {table}_elo as select unnest(?) game_id,
        unnest(?) home_probability, unnest(?) home_before, unnest(?) away_before,
        unnest(?) home_after, unnest(?) away_after""",
        list(zip(*rows)) if rows else [[]] * 6,
    )


def verify(db):
    """Fail a build before replacing a working database if derived totals drift."""
    checks = {
        "team-game uniqueness": """select game_id from team_games group by game_id
            having count(*)<>2 or count(distinct team_id)<>2""",
        "rotation duration": """select game_id,team_id from stints join audits using(game_id)
            group by 1,2 having sum(seconds)<>2400+(max(periods)-2)*300""",
        "lineup possessions": """select game_id,team_id from rotation_checks r
            join audits using(game_id) left join lineup_games using(game_id,team_id)
            where r.status='ok' group by 1,2
            having coalesce(sum(poss+def_poss),0)<>max(home_poss+away_poss)""",
        "possession points": """select game_id from possessions p join games g using(game_id)
            join audits using(game_id) group by game_id
            having sum(points) filter(p.team_id=g.home_id)<>max(home_score-home_tech)
                or sum(points) filter(p.team_id=g.away_id)<>max(away_score-away_tech)""",
    }
    for name, sql in checks.items():
        failures = db.execute(sql + " limit 5").fetchall()
        if failures:
            raise ValueError(f"{name} check failed: {failures}")


def build():
    records = sources()
    if not any(name.startswith("mbb_schedule_") for name in records):
        raise ValueError("No basketball schedules. Run sync first.")
    with TemporaryDirectory(dir=ROOT) as td:
        dbfile = Path(td) / DATABASE.name
        with duckdb.connect(str(dbfile)) as db:
            db.execute(
                "set enable_progress_bar=false; set threads=4; set memory_limit='3GB'; set timezone='America/New_York'"
            )
            for name, record in records.items():
                if digest(ROOT / record["path"]) != record["sha256"]:
                    raise ValueError(f"Damaged archive: {name}. Run sync to repair.")
            db.execute(
                "create table provenance as from read_json_auto(?)",
                [str(ROOT / "current" / "*.json")],
            )
            for prefix, table in [
                ("mbb_schedule", "schedules"),
                ("team_box", "team_boxes"),
                ("player_box", "player_boxes"),
                ("play_by_play", "plays"),
            ]:
                paths = [
                    str(ROOT / r["path"])
                    for n, r in records.items()
                    if n.startswith(prefix + "_")
                ]
                if paths:
                    db.read_parquet(paths, union_by_name=True).create_view(table)
            db.execute("""create table games as
                select season::int season, game_id::bigint game_id, game_date::date game_date,
                       home_id::bigint home_id, away_id::bigint away_id,
                       home_location home, away_location away, home_score::int home_score, away_score::int away_score,
                       neutral_site neutral, home_conference_id home_conf, away_conference_id away_conf,
                       status_type_completed and home_score::int<>away_score::int
                           and home_id::bigint>0 and away_id::bigint>0 as final
                from schedules order by season,game_date,game_id;
                create unique index game_key on games(game_id);
                create table margins(game_id bigint, home_peak int, away_peak int, home_5 int, away_5 int);
                create table audits(game_id bigint, plays int, subs int, periods int, home_poss int,
                    away_poss int, home_tech int, away_tech int, status varchar);
                create table possession_log(game_id bigint, possession int, team_id bigint, period int,
                    first_play int,last_play int,first_clock int,last_clock int,points int,
                    fga int,fta int,turnover boolean,second_chance boolean);
                create table rotation_checks(game_id bigint, team_id bigint, status varchar);
                create table stints(game_id bigint, team_id bigint, first_play int, last_play int,
                    p1 bigint,p2 bigint,p3 bigint,p4 bigint,p5 bigint,seconds int);
            """)
            if any(n.startswith("player_box_") for n in records):
                db.execute("""create table players as select season::int season,game_id::bigint game_id,
                    team_id::bigint team_id,athlete_id::bigint athlete_id,athlete_display_name player,
                    team_location team,starter,minutes,points,field_goals_made fgm,field_goals_attempted fga,
                    three_point_field_goals_made threes,free_throws_made ftm,free_throws_attempted fta,
                    offensive_rebounds oreb,defensive_rebounds dreb,assists,steals,blocks,turnovers,fouls
                    from player_boxes order by season,game_id""")
            else:
                db.execute("""create table players(season int,game_id bigint,team_id bigint,athlete_id bigint,
                    player varchar,team varchar,starter boolean,minutes double,points int,fgm int,fga int,
                    threes int,ftm int,fta int,oreb int,dreb int,assists int,steals int,blocks int,turnovers int,fouls int)""")
            if any(n.startswith("team_box_") for n in records):
                db.execute("""create table boxes as select game_id::bigint game_id,team_id::bigint team_id,
                    field_goals_made fgm,field_goals_attempted fga,three_point_field_goals_made threes,
                    free_throws_attempted fta,offensive_rebounds oreb,total_turnovers turnovers from team_boxes""")
            else:
                db.execute(
                    "create table boxes(game_id bigint,team_id bigint,fgm int,fga int,threes int,fta int,oreb int,turnovers int)"
                )
            for n, r in sorted(records.items(), reverse=True):
                if not n.startswith("play_by_play_"):
                    continue
                season = int(Path(n).stem.split("_")[-1])
                print(f"Reconstructing {season}", flush=True)
                db.read_parquet(str(ROOT / r["path"])).create_view(
                    "events", replace=True
                )
                db.execute((HERE / "possessions.sql").read_text())
                build_lineups(db, season, ROOT)
            db.execute("drop view if exists events")
            ratings(db, "games", 70, 28)
            if "games.csv" in records:
                db.execute(
                    """create table football as select season, game_id,gameday game_date,
                    home_team home_id,away_team away_id,home_score,away_score,location='Neutral' neutral,
                    home_score is not null and away_score is not null as final
                    from read_csv_auto(?)""",
                    [str(ROOT / records["games.csv"]["path"])],
                )
                ratings(db, "football", 48, 24)
            db.execute((HERE / "analytics.sql").read_text())
            verify(db)
            print(
                "Finals, qualified games, complete rotations:",
                db.execute(
                    "select sum(finals),sum(qualified),sum(rotations) from coverage"
                ).fetchall()[0],
            )
        dbfile.replace(DATABASE)
