# HoopsDB

Ask questions about men's college basketball and inspect the games behind the answers. A second dataset supports NFL team rankings. This app runs on your machine and works offline after the initial download.

## Start here

From the repository root on this Mac, run `.venv/bin/python -m ratings serve` and open [the playground](http://127.0.0.1:8787). The existing local archive is ready. Use Control-C to stop the server. Pass `--port 8788` to change ports.

On a fresh checkout, use Python 3.12 or newer with curl on PATH. The full first download is about 1.2 GB. Leave a few GB free for the database, build space and new snapshots.

```sh
python3.14 -m venv .venv
.venv/bin/python -m pip install -r ratings/requirements.txt
.venv/bin/python -m ratings refresh
.venv/bin/python -m ratings serve
```

For a smaller first download, use `refresh --seasons 2026 --no-nfl`. Basketball years denote the season ending in that year. NFL years denote the year the season starts.

## Questions to try

- [How often do teams win after trailing by 10 with 5 minutes left in 2026?](http://127.0.0.1:8787/?q=How+often+do+teams+win+after+trailing+by+10+with+5+minutes+left+in+2026) Select **Show wins** and open a game for its score chart and scoring plays.
- [Biggest comebacks in 2026](http://127.0.0.1:8787/?q=Biggest+comebacks+in+2026)
- [Best lineups for Duke in 2026](http://127.0.0.1:8787/?q=Best+lineups+for+Duke+in+2026)
- [Top 10 players by scoring in 2025](http://127.0.0.1:8787/?q=Top+10+players+by+scoring+in+2025)
- [NFL Elo rankings in 2025](http://127.0.0.1:8787/?q=NFL+Elo+rankings+in+2025)
- [Data coverage by season](http://127.0.0.1:8787/?q=coverage)

The parser uses local question templates. It recognizes a single season, an optional basketball school name, and metrics such as scoring, assists, rebounds, shooting, pace, net rating, upsets and blown leads. Win rates use a minimum margin at any point or with five minutes remaining in regulation. Each team counts once per qualifying game. Inspect the heading, filters and SQL before using a result. Unrecognized words can be ignored. No model credentials or external language service are required. CSV exports contain the displayed results.

## Refresh, verify and back up

```sh
.venv/bin/python -m ratings refresh --seasons 2027
.venv/bin/python -m ratings coverage
.venv/bin/python -m ratings ask "Which teams had the best defense in 2026?"
.venv/bin/python -m unittest ratings.test_hoops
```

- Updates are manual. Restart the server after a refresh so it reads the new database. An unfiltered refresh picks up newly published seasons and revisions to older files.
- `sync` reads release catalogs and downloads missing or changed files. It checks byte counts, source SHA-256 digests when published, and local hashes on repeat runs. Retry after interruption to reuse completed files. A failed file never replaces its last verified snapshot.
- `build` validates the current files and assembles a new DuckDB database offline. It checks team uniqueness, rotation duration, lineup possession counts and score reconciliation before replacing the previous database. `refresh` runs both steps. Season and NFL filters limit downloads only. Builds use every current local snapshot.
- The default root is `hoops-data/`. Set `HOOPS_DATA` to an absolute path for another location. Keep a backup of `raw/` and `current/` together. They hold the original published files, source URLs, update times, hashes and active pointers. Changed versions remain in `raw/`. The local archive is ignored by Git and has no off-machine backup configured. Rebuild after moving it, since raw views use absolute paths.
- These are published season extracts. A saved revision records what the source published when fetched. It cannot establish what was known before an earlier game.

## Coverage and model assumptions

The first full build used all available seasonal Parquet releases for 2002–2027. It included basketball results through December 21, 2026. The schedule includes games against lower-division opponents. Team and player leaderboards use a recorded conference ID as a proxy for Division I membership. Game searches keep the complete schedule. A final requires completed status, positive team IDs and unequal scores.

| First build | Count |
| --- | ---: |
| Basketball finals | 144,319 |
| Finals with team boxes for both sides | 128,062 |
| Finals with player boxes for both sides | 126,865 |
| Finals with play-by-play | 98,752 |
| Published play events across all files | 33,388,191 |
| Games passing possession checks | 83,954 |
| Possessions in those games | 11,483,018 |
| Games with both rotations validated | 8,349 |
| Completed NFL games from 1999 onward | 7,500 |

The oldest seasons are sparse. There were no play files for 2002, 2004 or 2005. No games before 2009 passed possession checks. Substitution data starts partway through 2025. The current season is partial. The coverage report counts a box when rows exist for both teams, without promising that all individual statistics are recorded.

**Possessions.** Consecutive offensive actions are grouped by team and period. Turnovers and made baskets end trips, with same-team free throws attached to a basket. Offensive rebounds extend trips. Separately identified technical free throws are reconciled outside the trip total. Missing zero-value made field goals can recover two or three points from an unambiguous same-team score change. The engine can miss trips with no recorded offensive action, retained-ball exceptions or unusual free-throw sequences. First and last clocks mark recorded actions.

A game needs unique event order, recorded turnovers, plausible possession counts within four trips of each other and matching final scores. Where box data exists, discrepancies above three field goal attempts or turnovers per side disqualify it. Raw rejected rows remain available. Team efficiency divides final points by qualified possessions. Pace is average possessions per side including overtime.

**Rotations.** Start with five listed starters and apply consecutive substitution batches. Reject invalid players, clocks, unpaired events and reconstructed player minutes more than two minutes from the box. Each team is checked independently. Assign each possession to the five at its first offensive action. Lineup efficiency excludes separate technical points. The leaderboard requires 80 trips on each side, or 20 when filtering a school. Small samples can produce extreme ratings.

**Teams.** Pregame Elo starts at 1,500, retains 60% of the preceding season's deviation, and updates in date and game ID order. The basketball home advantage is 70 Elo points and K is 28. NFL uses 48 and 24. Neutral games have no home adjustment. NFL franchise codes follow the source, so a code change may reset history. Upsets use pregame estimates. These are baseline parameters.

**Players.** Rating is box-score Game Score per 40 minutes with 200 minutes of shrinkage toward the season's minutes-weighted average. The leaderboard requires at least 100 recorded minutes. True shooting uses 0.475 times free throw attempts. The model describes box production and does not isolate causal impact or adjust for schedule strength.

## Query the database directly

```sh
.venv/bin/python - <<'PY'
import duckdb
with duckdb.connect("hoops-data/hoops.duckdb", read_only=True) as db:
    db.sql("select status, count(*) games from audits group by status order by games desc").show()
    db.sql("select * from possessions where game_id=401828464 order by possession limit 10").show()
PY
```

Raw views include `schedules`, `team_boxes`, `player_boxes` and `plays` when available. Inspect `provenance` for source metadata. Derived tables include `games`, `team_games`, `players`, `possession_log`, `audits`, `stints`, `rotation_checks`, `lineup_games`, `games_elo`, `football` and `football_elo`. Use the qualified `possessions` view, plus `team_ratings`, `player_ratings`, `lineup_ratings` and `coverage`.

The loopback service exposes read-only GET routes at `/api/summary`, `/api/ask?q=...` and `/api/game?id=...`. It accepts structured questions and numeric game IDs. Keep the server local.

## Sources

Data: [SportsDataverse](https://github.com/sportsdataverse/sportsdataverse-data/releases) (sportsdataverse.org), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Basketball data compiled by SportsDataverse from ESPN. HoopsDB derives its own possessions, rotations and ratings. See [source data use notes](https://github.com/sportsdataverse/sportsdataverse-data/blob/main/DATA-USE.md) for the compilation and upstream provider terms. NFL schedules and results come from [nflverse](https://github.com/nflverse/nflverse-data/releases/tag/schedules).

## Power ratings

[Open the ratings dashboard](http://127.0.0.1:8787/ratings) or see [model design and evaluation](RATINGS.md). These are separate from the original Elo tables used by the question templates. The dashboard replays the adjusted efficiency model and its own D-I-only Elo benchmark.

For an existing installation, update the environment with `.venv/bin/python -m pip install -r ratings/requirements.txt`, run `.venv/bin/python -m ratings ratings` and restart the local server. Future `build` and `refresh` commands also regenerate the ratings archive when eligible games are present.
