# HoopsDB power ratings

[Rankings](http://127.0.0.1:8787/ratings) · [Matchups](http://127.0.0.1:8787/ratings?tab=matchup) · [Tournament](http://127.0.0.1:8787/ratings?tab=bracket) · [Backtest](http://127.0.0.1:8787/ratings?tab=backtest)

This independent model estimates how men's college teams would perform against an average opponent on a neutral court. Its inputs are scores, possessions, game length, location, shooting and player box scores from the [local archive](README.md). Neither KenPom ratings nor market prices nor third-party predictions enter the fit.

## Run locally

With HoopsDB already built, run these commands from the repository root.

```sh
.venv/bin/python -m pip install -r ratings/requirements.txt
.venv/bin/python -m ratings ratings
.venv/bin/python -m ratings serve
```

The ratings command reads the existing database offline. A full build covers 2008–2027 and takes about 16 MB in `hoops-data/ratings.zip`. Each season stores starting priors, dated roster updates, games, pregame forecasts, box statistics and scheduled matchups. It also keeps the box counts and learned weights behind the style correction. The dashboard computes historical ratings at the selected cutoff. The original DuckDB tables remain intact.

To get newer results, stop the server, run `.venv/bin/python -m ratings refresh --seasons 2027` and restart it. Updates are manual. A fresh install can use [the HoopsDB setup instructions](README.md#start-here). Include consecutive prior seasons to reproduce the same priors and comparisons.

## Explore

- Choose an ending year and a results date. The leaderboard includes games played on that date. Select a column to sort, filter by school or conference, or export the visible rows. Team profiles include rank after each game date, Four Factors, actual scores and historical pregame predictions.
- Pick two schools and swap the venue. For the latest available date, the app also projects the next seven days of scheduled games. A team's projected record sums probabilities for its remaining scheduled opponents. Both use fixed ratings. Future opponents are hidden for historical dates to avoid revealing later tournament outcomes.
- Choose a 4, 8, 16, 32 or 64-team bracket and edit the seeds. Choosing an existing entrant swaps its seed. The default takes the highest-ranked teams. No automatic bids, regional placement, play-ins or selection committee decisions are inferred.
- The backtest uses its own period selector. The calibration plot always covers the selected full season, including the current partial season. Hover over a point for forecast, observed win rate and sample size.

## Inputs and equations

A game requires two distinct positive school IDs with recorded conference IDs. Conference membership is a proxy for D-I eligibility. Current conference labels can differ from historical names. The oldest usable season starts in 2007–08 because earlier seasons lack neutral-site flags in this archive. Completed games with a zero score are excluded to avoid administrative forfeits.

1. **Possessions.** Use the mean of both teams’ reconstructed trips for qualified games. Otherwise average each side's box estimate of FGA + 0.475 × FTA − offensive rebounds + turnovers. Require 40–105 estimated trips per 40 minutes and give estimates weight 0.9. Games with neither source count in records, Elo, home-court history and forecast scoring, but contribute no efficiency or pace observations.
2. **Recency.** Multiply each quality weight by 2 raised to the power −age in days / 95. League scoring per 100 trips and pace per 40 minutes use weighted averages with 200 games of prior-season baseline. The first season starts at 103 points per 100 and 68 trips per 40.
3. **Opponent adjustment.** Subtract half the home edge from the home score and add half to the visitor's score before converting to points per 100. For each side, model scoring efficiency as league average + its offensive effect + opponent defensive effect. Remove 40% of each team's three-point scoring above or below a 34.5% make rate on its attempts, and 20% of its free throw scoring above or below 70%. The league scoring level is left unchanged. Estimate pace as league pace + both tempo effects. Alternate 20 weighted ridge updates, shrinking offense and defense toward six games of the expected starting level below and pace toward ten games of prior pace. Damp symmetric pace updates by half. Carry over 55% of tempo deviations. Gaps reset all priors.
   - **Starting level.** Before a team's first game, a ridge regression predicts its season-long offense and defense (rated with only 0.7 games of shrinkage) from past program ratings, its conference and last year's players grouped by seasons on record. After each box score the inputs also include the players who have appeared, weighted by recent minutes. Their earlier production, playing time and team strength follow them between schools. Previously unseen players are identified as newcomers.
   - **Lineup correction.** Two small terms measure current player production and whether recent minutes are going to better or worse players than usual.
   - **Timing.** Every coefficient used in a season comes only from earlier seasons. A box score counts from the day after the game. Opening-game forecasts do not know the new roster, because the archive has no dated preseason rosters. See [roster.py](roster.py).
   - **Fallback.** Without player boxes and an earlier trained season, teams start at 90% of last year's rating deviation.
   - **Style correction.** Adjust twelve columns for opponents, with the same weights and three games of shrinkage. They cover shooting luck by shot type, turnovers, offensive rebounds, threes, free throws, assists, rim attempts, blocks and steals. A ridge regression on earlier seasons' forecast errors learns how many points each is worth, for the offense and for the defense. It also learns small changes to the margin scale, which fade after a team's first game or two. Each team's net shift is split evenly between AdjO and AdjD, so projected totals do not move. See [style.py](style.py).
4. **Ratings.** AdjO and AdjD add the corresponding effect to the scoring baseline. Lower AdjD is better. AdjEM is AdjO − AdjD. SOS is the unweighted mean of opponents’ current AdjEM for games already played. Luck is actual wins minus the sum of date-frozen pregame probabilities, in wins. It includes model errors and roster changes. Δ7 compares national rank with seven days earlier.
5. **Venue and score.** Begin at 3.2 home points. Accumulate home margin residuals relative to that common edge, retaining 75% of prior history at season boundaries. Divide their sum by the weighted count plus 100, cap the correction at ±1.8 points and freeze it for the next season. The style regression also learns small home adjustments, one for a team's first game or two and one for conference opponents. A last term counts how much farther the visitor traveled, using venue cities and each team's base in earlier seasons. See [travel.py](travel.py). Neutral venues get only the travel term, and zero when the site is unknown. For a matchup, combine the teams' tempo effects with the league pace. Multiply each side's projected points per 100 by pace / 100 and split the venue adjustment equally in opposite directions.
6. **Probability.** Apply the normal CDF to projected margin divided by the margin error scale times the square root of matchup pace / league pace. The initial scale is 11 points. Each next season uses previous-season pregame root mean square error with 2,000 games of shrinkage toward the previous scale.
7. **Four Factors.** Pool complete paired box scores through the selected date. Effective shooting uses (FGM + 0.5 × 3PM) / FGA. Turnover rate is turnovers / trips. Offensive rebounding is offensive rebounds / (offensive rebounds + opponent defensive rebounds). Free throw rate is FTA / FGA. These are descriptive raw rates.
8. **Bracket odds.** For each possible pairing, multiply both teams’ probabilities of reaching that game by the win probability and sum over possible opponents. This computes exact advancement probabilities under fixed ratings and independent neutral-site games. Expected champions sum to one.

## Evaluation

Settings were chosen on 2012–2022 forecasts. Seasons 2023–2027 have now checked four upgrades, so they are no longer an untouched test. "Previous" is the model before travel was added. The last upgrade also used 2026–27 games to choose its settings, so its result there is not a test. [docs/EXPERIMENTS.md](docs/EXPERIMENTS.md) lists everything tried, including what failed. [ASSUMPTIONS.md](ASSUMPTIONS.md) covers the older settings. Reproduce every version on identical games with these commands. Neither changes the live archive.

```sh
.venv/bin/python -m ratings.experiment             # development seasons
.venv/bin/python -m ratings.experiment --held-out  # adds 2023-2027
```

| 2023 through December 21, 2026 | Games | Original | Previous | Current | Torvik | Market |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Margin MAE, all games | 25,107 | 9.169 | 8.933 | **8.927** | | |
| Margin MAE, Torvik games | 25,058 | 9.165 | 8.930 | **8.924** | 9.103 | |
| Margin MAE, Torvik games with a line | 12,508 | 9.185 | 8.966 | 8.965 | 9.111 | **8.945** |
| Cover rate on those lined games | 12,508 | 49.46% | 52.42% | **52.47%** | 50.54% | |
| Brier score, all games | 25,107 | 0.1793 | 0.1751 | **0.1750** | | |
| 2026–27 margin MAE, Torvik games | 2,142 | | 9.650 | **9.643** | 9.645 | |
| 2026–27 margin MAE, lined games | 2,134 | 10.013 | 9.640 | 9.632 | 9.641 | **9.369** |
| 2026–27 cover rate, lined games | 2,134 | 47.75% | 49.06% | 49.81% | **50.80%** | |

Travel gained 0.006 points over the previous model, with a 95% interval of 0.002 to 0.010 from resampling game dates. The style correction before it gained 0.036, and helped in all 16 seasons from 2012 on. The total gain over the original is 0.242, with an interval of 0.212 to 0.271.

On the Torvik games the MAE advantage is 0.179, with an interval of 0.144 to 0.213. The current partial season is a statistical tie. The model is ahead by 0.003, with an interval from 0.109 behind to 0.123 ahead, after its settings were partly chosen on those games. Torvik was much better on openers. Over 2023–2026 the model's MAE on lined games (8.827) was slightly below the archived spread's (8.858), but the market is well ahead this season. A 52.47% cover rate is about the 52.4% needed to break even at −110, and these lines have no verified closing time or price.

The first two seasons are slightly less accurate than under the original model (2008 MAE 9.62 versus 9.37, 2009 MAE 8.83 versus 8.74). They lack enough history to train the starting level. An installation with only one or two seasons has the same limitation.

The original score-only model remains available as `ORIGINAL` in [ratings.py](ratings.py), the first player-informed model as `PREVIOUS`, the one before the style correction as `TESTED`, and the one before travel as `STYLED`. Each reproduces its archived forecasts exactly. On the machine used for this work, the previous build is also saved as `hoops-data/ratings-original.zip`. Run `.venv/bin/python -m ratings.tune` to repeat its nine-candidate search on 54,574 games in 2009–2018.

Forecasts for a game date use only earlier dates, including for doubleheaders. The benchmark Elo starts at 1,500 with K = 28, a 70-point home adjustment and 60% offseason retention. The home baseline uses 63% home win probability or 50% at neutral sites. A probability of exactly 50% receives half credit for winner accuracy. Brier is mean squared probability error, log loss uses natural logarithms and margin MAE is mean absolute error in points. Smaller errors are better.

Across all 45,464 games in seasons ending 2019–2027, HoopsDB records 73.03% winner accuracy, 0.1755 Brier and 8.88 points margin MAE. The original recorded 72.26%, 0.1796 and 9.09. Elo recorded 70.72% and 0.1928 Brier. On 31,729 games with an archived spread, margin MAE is 8.88 for both HoopsDB and the spread. This wider period includes 2019–2022, which helped design the model. Use the 2023 onward view for the later check.

Market coverage varies. Positive home-team spread values in the source represent a favored home team. The comparison uses an 11-point normal conversion for market probabilities. Quote times are unverified. Torvik comparisons require a bundled snapshot dated strictly before game day in Eastern time and exclude zero or one probabilities. A preseason snapshot has less information than daily updates. Neither comparison is evidence of a betting edge.

The historical archive can contain later corrections. The model infers rosters and absences from earlier box scores. It has no injury reports, recruiting ratings or preseason rosters. Use the schedule counts and the pregame log to inspect surprising results.

## Verification and API

Run `.venv/bin/python -m unittest ratings.test_ratings ratings.test_hoops ratings.test_assumptions ratings.test_style ratings.test_travel`. The tests check that later results and box scores cannot change earlier forecasts, that live fits rebuild archived forecasts, same-day ordering, schedule adjustment, overtime, venue symmetry, bracket totals, benchmark matching and archive coverage.

All endpoints are read-only under `/api/ratings/`. Use `summary`, `table`, `team?id=150`, `matchup?home=150&away=153&neutral=1` or `bracket?seeds=150,153,12,248`. Except for summary, optional `season` and `through` select an ending year and inclusive ISO date. Defaults use the last available result. Source data and credits are in [HoopsDB](README.md#sources).

## Implied spreads and ATS grading

In [Backtest](http://127.0.0.1:8787/ratings?tab=backtest), each model's implied **home spread** is projected visitor points minus projected home points. Internally all input lines are converted to the opposite sign, the home margin. For a model expecting a seven-point home win and a market offering home −4.5, the model prefers the home side by 2.5 points. A five-point win covers. Predictions are kept at full precision. The model's own line is evaluated by mean absolute error against the actual margin. Its implied side is graded against the market spread, with pushes and passes excluded from the win rate.

Run `.venv/bin/python -m ratings.spreads 2027` to refresh the archived Torvik projections for a season. For a fresh installation use `.venv/bin/python -m ratings.spreads 2019 2020 2021 2022 2023 2024 2025 2026 2027`. Then run `.venv/bin/python -m ratings ratings` and restart the server. These comparisons are optional. The normal ratings build stays offline.

- The [Torvik bulk schedule](https://adamcwisports.blogspot.com/p/data.html) contains a nested historical results row at index 54. Use its projected scores at indices 3 and 4. Indices 5 and 6 are final scores used only to validate date and team matches. Exclude duplicate matchups, unmatched teams and mismatched scores. This archive does not establish exact projection timestamps. The original dated snapshot remains a separate comparison.
- The local KenPom sample comes from saved FanMatch tables for November 4, 5 and 7, 2025 in the user's cbb-odds analysis notebook and two earlier versions. It contains ten displayed rows per date. The rounded predicted scores yield integer margins. Sixteen have notebook sportsbook quotes, using FanDuel first and DraftKings when missing. Neutral-site designations are aligned to ESPN. Neither this sample nor the quotes represent the entire slate. The larger comparison uses only the SportsDataverse lines, which are unavailable for the 2024 and 2025 seasons.
- To add authorized [FanMatch exports](https://kenpom.com/api-documentation.php), put normalized rows in `hoops-data/benchmarks/kenpom.csv` with columns `game_id,day,home,away,home_margin,book,home_spread`. Use the ESPN game ID, ISO game date, exact archive school names and projected home score minus away score. The optional market home spread uses the usual negative sign for home favorites. Blank quotes fall back to the archive. Rebuild ratings. The three-model panel only includes games with Torvik coverage as well.
- The spreads report is descriptive. The main sample can include revised historical inputs, incomplete line coverage and unverified quote times. Differences by spread size are exploratory. No wager price or realized return is inferred.

Test the comparisons with `.venv/bin/python -m unittest ratings.test_spreads`.
