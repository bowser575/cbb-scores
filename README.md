# CBB Scores

Men's college basketball scores, rankings, and teams — a responsive React scoreboard with ESPN team logos. The page is black or white and the teams supply the color.

Scores come straight from ESPN's public site API in the browser; there's no backend. Our own ratings and predictions come from a file that a scheduled job publishes, and Bart Torvik's ratings are fetched during deployment and served as a cached static file.

## Features

- **Scores** — one compact table, two lines per game, grouped into live, upcoming and final games, with upcoming ones in order of tip-off time. Any game day of the season via the date strip or calendar; filter by Top 25, any conference or the NCAA Tournament. Live games refresh every 20 seconds.
- **Predictions** — our model's projected score and the favored team's win probability in the scoreboard's Ours and Win columns, separate from sportsbook odds. Finished games keep the pick saved before tip-off; games before December 23, 2026 have none.
- **Game** — score by half and venue/TV, with tabs for the box score per team, team stat comparison, play-by-play (all or scoring only), and a shot chart for each team or player (where ESPN has shot locations). Projected scores from our model (or the betting line) before tip-off; upsets are flagged.
- **Odds** — ESPN's sportsbook line on every game that has one: the favorite's spread on each score row (once it's final, the spread of the team that covered; the scoreboard drops its odds at tip-off, so those lines come from ESPN's score-ticker feed), and on the game page the spread, total and moneyline with their prices, where the line opened, and the winning side of each bet once the game ends.
- **Game flow and win probability** — a game's Flow tab has a score-margin chart from the play-by-play (hover for the score at any moment), with a Win % view. Before and during games, a win probability bar starts from our model's pregame chance (or the betting line when it has none) and updates with the score and time left. Games with neither use ESPN's own live estimate.
- **Players** — tap a name in a box score or roster for a player's bio, season averages, game log for any season, and career averages. This season's card adds advanced stats with each one's percentile among D-I regulars.
- **Player finder** — the Players tab filters everyone by any mix of stats (at least or at most a value), position, class, height, conference and minutes, with a few ready-made starting points such as rim protectors. Tap a column to sort by it. The address holds the filters, so a list can be shared. A player with too few attempts can't pass a limit on that stat.
- **Compare players** — two players side by side in every stat, from the Players tab or any player card. The address holds both, so it can be shared. On phones, the share button makes a picture of it and opens the phone's share menu.
- **Rankings** — opens on our own HoopsDB ratings, sortable and filtered by conference, with each conference's place by average rating. Also has the AP and Coaches polls with movement and others receiving votes, plus a T-Rank view with adjusted offense, defense and tempo, sortable by each, and "Overrated / Underrated by AP" sorts that rank the biggest gaps between the AP poll and T-Rank.
- **Standings** — every conference's standings for any season: conference record, games behind, overall, home/away and streak. Opens on your first starred team's conference.
- **Search** — press ⌘K (Ctrl+K) or `/` anywhere, or tap Search on a phone, to jump to a team, player or page.
- **Shareable views** — the address holds the open day, tab, filter and sort, so a link opens to the same view and Back returns to it.
- **Teams** — searchable list of every D-I team; schedule and roster for any season back to 2002–03. The schedule is one line per game in date order, with the next game marked. Upcoming games show our model's projected score and win chance, and the team header shows our ratings with national ranks and a projected final record (wins so far plus the sum of our win chances in games left). A Stats tab compares what the team does and allows with the D-I average, with national ranks: four factors, shooting, shot selection, scoring mix and play types. Star a team to pin its games to the top of Scores (saved in the browser).

Phones get a bottom tab bar; wide screens get branded top navigation and a two-column scoreboard. The top navigation and column headings stay in view as you scroll, and a loading page holds its shape. Pages slide between each other unless the system asks for reduced motion. Light and dark mode follow the system.

## Disclaimer

Not affiliated with the NCAA, ESPN, or any school or sportsbook. Team names and logos are trademarks of their owners. Data, logos and odds come from ESPN's public site API; odds are shown for information only.

## Develop

```bash
npm install
npm run dev
```

## Build

```bash
npm run build
```

`dist/` is a static site and works from any path (routes use the URL hash).

## Prediction data

Run `python scripts/refresh-torvik.py` to refresh `public/data/torvik.json` before building locally (Python 3.10+; standard library only). `--season 2027` explicitly selects the season ending in 2027. The bundled cache supports local development without a network fetch.

The Pages workflow refreshes and deploys three times daily, at 08:17, 12:47, and 21:17 UTC (3:17am, 7:47am, and 4:17pm Eastern in standard time; an hour later in daylight time), plus pushes and manual runs. The second morning run picks up last night's player stats and covers a failed or skipped early one, and the afternoon run picks up same-day changes before evening games. GitHub schedules can be delayed. Enable scheduled Actions on the default branch for automatic updates. A failed download or invalid feed logs a warning and the build deploys the most recent earlier feed instead, so prediction failures never block site deploys; the displayed fetch timestamp makes cache age visible.

Data comes from `https://barttorvik.com/{season}_super_sked.json` (game predictions) and `{season}_team_results.json` (T-Rank ratings, stored under `ratings` by ESPN team ID; if only the ratings fetch fails, the cached ratings are kept), using the [column reference published by Bart Torvik](https://adamcwisports.blogspot.com/p/data.html). We fetch the bulk file once per deployment. Matchups use the Eastern game date and ESPN team IDs; `scripts/torvik-aliases.json` maps different school names explicitly. Unknown schools and missing predictions are omitted, never guessed. The cache contains one season, so dates outside it have no predictions. Once a game is played, Torvik's feed replaces its win chance with the result (exactly 0 or 1). Those are never shown as predictions; instead each refresh carries over the last real prediction from the previous feed, taken from the workflow's saved copy, the live site, or the committed cache (only if it was fetched within a week of the game). Bart asks developers using the data to get in touch; credit and a source link appear on the scoreboard.

Torvik's firewall blocks data-center IPs, including GitHub's runners, but allows requests whose User-Agent contains `cbbscores.app` (arranged with Bart Torvik), so keep that string in `USER_AGENT`. As a fallback, `scripts/update-torvik.sh` refreshes the cache from a home machine and pushes it (which redeploys); it refuses to run with local changes and pushes nothing if the fetch fails.

Live win probability treats the final margin as normal with an 11-point standard deviation: our pregame chance becomes an expected margin, a shrinking share of it is added to the current lead, and the uncertainty shrinks with the time left. How fast each fades was fitted on 4,759 games from 2025–26 with closing lines. On 218 December 2026 games it was about as accurate as ESPN's estimate (Brier score 0.0956 vs. 0.0950). Verify ingestion, matchup matching and the win probability model with `python scripts/test-torvik.py` and `node scripts/test-torvik.mjs`.

## Player stats

`python scripts/refresh-players.py` writes `public/data/players.json` (not committed) at every deploy. It works the stats out from [SportsDataverse](https://github.com/sportsdataverse/sportsdataverse-data)'s daily copies of ESPN's box scores, rosters and play-by-play (CC BY 4.0), counting only games between two D-I teams. They usually update by about 12:30 UTC. Reading the play-by-play needs `pip install duckdb`; without it, shooting at the rim is left out. If a refresh fails or looks incomplete, the last good copy stays. With no file at all, player cards are hidden, the leaderboard says it's unavailable, and everything else works.

Rates use the standard Dean Oliver formulas, with a free throw attempt worth 0.475 of a possession. Box plus/minus follows Basketball-Reference's [BPM 2.0](https://www.basketball-reference.com/about/bpm2.html), with [Bart Torvik's](https://barttorvik.com) adjusted team ratings for team strength. The page doesn't give its baseline for adjusting points to a team's efficiency, so we use one point per shot, and we leave out its adjustments for playing with a lead and for low minutes. Checked in December 2026 against Torvik's own numbers for about 2,250 regulars: shooting, offensive rating, rebounding, assist, steal and block rates typically match within 0.1, usage within 0.8. Turnover rate runs about 2.3 points lower than his, and box plus/minus typically differs by 1.3, so don't present it as his.

Percentiles are computed in the browser among players with at least 25% of their team's minutes; shooting numbers also need 1.5 attempts per game. Test with `python scripts/test-players.py` and `node scripts/test-players.mjs`.

## Deploy

`.github/workflows/deploy.yml` builds and publishes to GitHub Pages on every push to `main`. In the repo's **Settings → Pages**, set **Source** to **GitHub Actions**. `.github/workflows/check.yml` builds the site and runs the site and ratings tests on each pull request, without publishing. A few ratings tests need a local database and are skipped there. Run the site's tests yourself with `npm test`.

## Site analytics

The Pages build reads the public Umami Cloud website ID from the GitHub Actions repository variable `UMAMI_WEBSITE_ID`. Add `cbbscores.app` in Umami, set the variable to the website ID and deploy. Removing it and redeploying turns off collection. Only production builds on `cbbscores.app` load the script. The dashboard stays private unless you enable sharing in Umami.

Open [Exclude my visits](https://cbbscores.app/#/exclude) once in each browser. Clearing site storage resets the choice. In the installed app, open **Analytics preferences** at the bottom of Scores and choose **Exclude my visits**. The same preferences let you undo the exclusion. Browsers with Do Not Track set to 1 or inaccessible local storage skip analytics.

Umami counts screen views by section or by game, team and player ID. Page titles identify the matchup, team or player. Opening a completed comparison or changing the pair records a **Player comparison** event with the two player names. Search terms, query parameters, filter changes and automatic score updates are excluded. The initial referrer is limited to its origin.

## Layout

```
src/
  lib/espn.ts        ESPN endpoints and parsing (ported from the iOS app)
  lib/hooks.ts       data loading with cache + live polling, persisted settings, favorites
  lib/colors.ts      team colors, with text that reads on each and a version for dark mode
  lib/address.ts     tabs, filters and sorts kept in the address
  lib/taps.ts        keeps quick taps working while a page slides in
  lib/find.ts        search over teams, players and pages
  lib/directory.ts   bundled team/conference lists
  components/        navigation bar, segmented control, lists, menus, sheets, icons
  pages/             Scores, Players, Rankings, Standings, Search, Team, Game
  styles.css         light/dark colors, responsive scoreboard and shared components
```

## HoopsDB ratings and picks

Rankings → HoopsDB shows our own [ratings model](ratings/RATINGS.md) and its picks for the next few days beside Torvik's. The **Update ratings** workflow keeps them current. It publishes `ratings.json`, `stats.json` (team stats, from [ratings/team_stats.py](ratings/team_stats.py)) and one file of picks per day to the `ratings-data` branch, which the site reads directly, so updates need no deploy. `ratings.json` also holds a projection for every game left this season and the last saved pick for games already played. Raise `FORMAT` in [ratings/due.py](ratings/due.py) when either file's shape changes, so a push to main updates it right away.

It updates about twice a day from November to April: once last night's box scores are published, usually by 9am Eastern, and again after 3pm. GitHub starts scheduled jobs one to seven hours late and skips most of them, so it is scheduled often from 3am, also starts after every site deploy, and [ratings/due.py](ratings/due.py) stops the runs that aren't needed. A run that starts before the box scores are out waits for them ([ratings/ready.py](ratings/ready.py)). While last night's results are incomplete, it keeps trying. A manual run updates even if none is due. Each update fetches Torvik's bulk file once.

A pick is saved only if the game hasn't started, and saved picks are never changed. The branch's commit times show when each was made. Both models are scored on the last picks saved before tip-off, on games where both have one.

## HoopsDB research playground

[HoopsDB](ratings/README.md) is a separate local analytics app with an archived basketball dataset, reconstructed possessions, lineups, team and player ratings, and NFL results. Run `.venv/bin/python -m ratings serve` after setup. The public scoreboard doesn't need this service. Downloaded data and the local database stay outside the Pages deployment.

Working on the ratings model? Start with the [experiment log](ratings/docs/EXPERIMENTS.md). The [HoopsDB power ratings](ratings/RATINGS.md) add a date-selectable leaderboard, team profiles, matchup forecasts, tournament odds and a historical backtest. After starting the local server, open [Power ratings](http://127.0.0.1:8787/ratings).
