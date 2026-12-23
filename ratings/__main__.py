import argparse

import duckdb

from .archive import sync
from .build import DATABASE, build
from .questions import ask
from .server import serve


def main():
    parser = argparse.ArgumentParser(prog="python -m ratings")
    commands = parser.add_subparsers(dest="action", required=True)
    for action in ("sync", "refresh"):
        p = commands.add_parser(
            action,
            help="Verify and download files"
            + (" and rebuild" if action == "refresh" else ""),
        )
        p.add_argument(
            "--seasons",
            type=int,
            nargs="+",
            help="Basketball season ending years, default all",
        )
        p.add_argument("--no-nfl", action="store_true")
    commands.add_parser("build", help="Rebuild from local snapshots")
    commands.add_parser("ratings", help="Fit ratings and replay historical predictions")
    commands.add_parser("coverage", help="Measure completeness by season")
    commands.add_parser("ask", help="Ask a supported question").add_argument("question")
    commands.add_parser("serve", help="Open the local playground").add_argument(
        "--port", type=int, default=8787
    )
    args = parser.parse_args()
    if args.action in ("sync", "refresh"):
        sync(args.seasons, not args.no_nfl)
    if args.action in ("build", "refresh"):
        build()
    if args.action in ("build", "refresh", "ratings"):
        if not DATABASE.exists():
            parser.error("Run python -m ratings refresh first.")
        from .replay import build_ratings

        with duckdb.connect(str(DATABASE), read_only=True) as db:
            eligible = db.execute(
                "select count(*) from games where final and season>=2008 and home_conf is not null and away_conf is not null"
            ).fetchall()[0][0]
        if eligible:
            build_ratings()
        elif args.action == "ratings":
            parser.error("No eligible games. Refresh a season from 2008 onward.")
    if args.action in ("serve", "ask", "coverage"):
        if not DATABASE.exists():
            parser.error("Run python -m ratings refresh first.")
        if args.action == "serve":
            serve(args.port)
        else:
            with duckdb.connect(str(DATABASE), read_only=True) as db:
                try:
                    result = ask(
                        db, args.question if args.action == "ask" else "coverage"
                    )
                except ValueError as exc:
                    parser.error(str(exc))
                print(result["title"])
                print(result["note"])
                for row in [result["columns"], *result["rows"]]:
                    print(*row, sep="\t")


if __name__ == "__main__":
    main()
