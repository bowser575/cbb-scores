"""Read-only local web playground. The client never submits SQL."""

import json
import re
import traceback
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from socketserver import TCPServer
from urllib.parse import parse_qs, urlsplit

import duckdb

from .build import DATABASE
from .questions import EXAMPLES, ask


def summary(db):
    totals = db.execute("""
        select min(season), max(season), sum(finals), sum(qualified), sum(rotations),
               (select count(*) from possessions), (select sum(plays) from audits),
               (select max(game_date) from games where final)
        from coverage
    """).fetchall()[0]
    seasons = {row[0] for row in db.execute("select season from coverage").fetchall()}
    has_nfl = bool(
        db.execute(
            "select 1 from duckdb_tables() where table_name='football'"
        ).fetchall()
    )
    examples = []
    for question in EXAMPLES:
        year = re.search(r"20[0-9]{2}", question)
        if "NFL" in question and not has_nfl:
            continue
        if "NFL" in question or not year or int(year[0]) in seasons:
            examples.append(question)
    if len(examples) <= 2 and seasons:
        examples.insert(0, f"Team Elo rankings in {max(seasons)}")
    return dict(
        zip(
            (
                "first",
                "last",
                "games",
                "qualified",
                "rotations",
                "possessions",
                "plays",
                "through",
            ),
            totals,
        ),
        examples=examples,
    )


def game(db, gid):
    details = db.execute(
        """
        select season,game_date,home,away,home_score,away_score,status
        from games left join audits using(game_id) where game_id=? and final
    """,
        [gid],
    ).fetchall()
    if not details:
        raise ValueError("Game not found.")
    season, date, home, away, hs, av, status = details[0]
    points = []
    if status:
        points = db.execute(
            """
            select period_number::int,clock_display_value,away_score::int,home_score::int,text
            from plays where season=? and game_id=? and scoring_play order by game_play_number
        """,
            [season, gid],
        ).fetchall()
    return {
        "title": f"{away} {av}  ·  {home} {hs}",
        "date": date,
        "home": home,
        "away": away,
        "status": status or "no play-by-play",
        "points": points,
    }


class LocalServer(TCPServer):
    allow_reuse_address = True


class Handler(BaseHTTPRequestHandler):
    timeout = 10

    def do_GET(self):
        url = urlsplit(self.path)
        query = parse_qs(url.query)
        try:
            if url.path in ("/ratings", "/ratings/"):
                return self.send_body(
                    (Path(__file__).parent / "ratings.html").read_bytes(), "text/html"
                )
            if url.path.startswith("/api/ratings/"):
                if self.server.ratings is None:
                    raise ValueError(
                        "Run python -m ratings ratings, then restart the local server."
                    )
                return self.send_json(
                    self.server.ratings.query(url.path.split("/")[-1], query)
                )
            if url.path == "/":
                return self.send_body(
                    (Path(__file__).parent / "index.html").read_bytes(), "text/html"
                )
            if url.path == "/api/summary":
                result = self.server.summary
            elif url.path == "/api/ask":
                result = ask(self.server.db, query.get("q", [""])[0])
            elif url.path == "/api/game":
                raw = query.get("id", [""])[0]
                if not raw.isdigit() or len(raw) > 12:
                    raise ValueError("Enter a numeric game ID.")
                result = game(self.server.db, int(raw))
            else:
                return self.send_error(404)
            self.send_json(result)
        except ValueError as exc:
            self.send_json({"error": str(exc)}, 400)
        except (duckdb.Error, OSError):
            traceback.print_exc()
            self.send_json({"error": "Query failed. See the local server log."}, 500)

    def send_json(self, data, status=200):
        self.send_body(
            json.dumps(data, default=str, allow_nan=False).encode(),
            "application/json",
            status,
        )

    def send_body(self, data, mime, status=200):
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)


def serve(port):
    with (
        duckdb.connect(str(DATABASE), read_only=True) as db,
        LocalServer(("127.0.0.1", port), Handler) as server,
    ):
        db.execute("set threads=4; set memory_limit='2GB'")
        from .ratings_api import INDEX, RatingsStore

        server.ratings = RatingsStore() if INDEX.exists() else None
        server.db = db
        server.summary = summary(db)
        print(f"HoopsDB at http://127.0.0.1:{server.server_address[1]}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
