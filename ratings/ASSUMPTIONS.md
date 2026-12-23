# Testing the ratings model's assumptions

> **Later update.** The version this page calls live is now `TESTED` in [ratings.py](ratings.py). A style correction was added on top of it on December 23, 2026. See the [experiment log](docs/EXPERIMENTS.md) for that, for everything else tried and for the home and margin calibration mentioned below.

December 22, 2026. "Baseline" is the player-informed model that was live before this work, kept as `PREVIOUS` in [ratings.py](ratings.py). Gains are in points of margin MAE on identical games. Positive is better. Brackets are 95% intervals from resampling game dates.

## Findings

1. **The three named settings are close to right, and they matter in very different amounts.** Shooting luck was set slightly too low. The other two sit on flat ground.
2. **No single change is worth much.** Three small ones together gain 0.009 on 2012–22 and 0.0185 [0.013, 0.025] on 2023–27, about 0.2% of the error. They improved all 16 seasons and are now live.
3. **Most Bayesian alternatives matched the simple rules without beating them.** One idea survived in simple form: train the starting level on a less shrunken target.
4. **None of this shows up against the spread.** The cover rate on 12,508 shared games went from 51.73% to 51.71%. This season's went from 48.83% to 49.02%, four more wins in 2,134.

## Method

- **Metric:** margin MAE on every game. Probability and spread results never chose a setting.
- **Development:** 2012–22, 58,771 games. Seasons 2010–11 were used only as earlier training.
- **Rolling selection:** each season uses whichever setting was best over all *earlier* seasons. This measures what tuning is really worth. The best cell in a grid flatters itself.
- **Later check:** nine candidates were fixed in code, then scored once on 2023–27 (25,107 games). That window had already judged the previous upgrade, so it is **not a clean holdout**. Only new seasons can provide one.
- **Rule written first:** a gain of at least 0.01, an interval above zero in both windows, most seasons better, and no loss either in the first 45 days or later.
- **No leakage:** forecasts use only earlier dates. No spreads or outside ratings enter. Tests replace every later result and box score and require identical earlier forecasts.

[lab.py](lab.py) replays many settings at once. It matches all 20 archived seasons of the production model to within 1e-12.

## The three named settings

210 combinations were tested jointly. Each entry is the change in MAE when only that setting moves, so positive is **worse** in this table.

| Half-life, days | 45 | 65 | **95** | 130 | 180 | 300 | none |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2012–22 | +0.004 | +0.000 | 0 | +0.001 | +0.002 | +0.004 | +0.008 |
| 2023–27 | +0.004 | +0.000 | 0 | +0.001 | +0.002 | +0.003 | +0.007 |

| Preseason games | 3 | 4.5 | **6** | 8 | 11 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2012–22 | +0.036 | +0.009 | 0 | +0.000 | +0.012 |
| 2023–27 | +0.038 | +0.010 | 0 | −0.001 | +0.011 |

| Three-point share removed | 0% | 15% | **30%** | 45% | 60% | 80% |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2012–22 | +0.032 | +0.012 | 0 | −0.004 | +0.002 | +0.022 |
| 2023–27 | +0.042 | +0.017 | 0 | −0.009 | −0.009 | +0.005 |

- **95 days: holds, and barely matters.** Anything from 65 to 130 is equivalent. Removing recency weighting costs only 0.007–0.008. With the other two settings re-optimized, even no recency weighting ties the baseline.
- **Six games: holds.** Six to eight is flat. Below 4.5 or at 11 it gets clearly worse. Having a preseason weight at all is worth 0.16, and 0.32–0.34 in the first 45 days.
- **30% shooting: slightly low.** The best value was 40–45% in development and 45–60% later. Rolling selection chose 45% in every season. It is now 40%, the best value once free throws joined it.
- **Interactions are small.** The best joint cell in development changed only the shooting share. The 18 cells within 0.005 of it span every half-life, but only 6–8 games and 30–45% shooting.
- **By stage of season:** the best half-life and weight vary with games played, but in development no such choice gained more than 0.003, and the later winners differ. For teams with 3–5 games played, 11 preseason games was 0.019 better later, while 8 won by 0.003 in development. More shooting adjustment helped most before each team's 20th game.

## What matters most

Cost of removing each piece from the baseline. All intervals exclude zero.

| Removed | 2012–22 | 2023–27 | Later window, first 45 days |
| --- | ---: | ---: | ---: |
| Home edge | 0.365 | 0.328 | 0.370 |
| Preseason weight (1 game instead of 6) | 0.163 | 0.163 | 0.320 |
| Learned starting level (plain carryover instead) | 0.152 | 0.185 | 0.336 |
| Player inputs to the starting level | 0.050 | 0.069 | 0.115 |
| Three-point adjustment | 0.032 | 0.042 | 0.048 |
| Lineup correction | 0.011 | 0.021 | 0.025 |
| Gym-specific home edge | 0.014 | 0.009 | 0.013 |
| Recency weighting | 0.008 | 0.007 | 0.004 |

## Bayesian and other alternatives

| Idea | 2012–22, rolling | 2023–27, locked setting | Verdict |
| --- | ---: | ---: | --- |
| Trust each roster prior by its learned reliability | +0.001 [−0.000, +0.003] | −0.001 [−0.004, +0.003] | Did not hold up |
| Drift filter (exact Bayes updates, strength wanders daily) | 0, never chosen | +0.000 [−0.004, +0.005] | Ties the half-life |
| Learn each team's own three-point level first | +0.004 [+0.002, +0.006] | not scored | Rolling choice became a flat 45% |
| Preseason weight that fades with time | 0, never chosen | not scored | Worse or tied |
| Different weights for offense and defense | 0, never chosen | not scored | Worse or tied |
| Average the ten best settings | +0.003 [+0.001, +0.005] | not scored | Same as picking one |
| Free throw luck | +0.003 [+0.002, +0.005] | +0.001 [−0.004, +0.005] | Kept at 20% in the package |
| Two-point luck | worse at every share alone | not scored | Those makes carry skill |
| Less shrinkage in the starting level's training target | +0.003 [+0.001, +0.005] | +0.010 [+0.006, +0.016] | Kept |

**Roster trust.** The model learned how wrong past priors were from games played, newcomer share, returning share and proven minutes. It found a real pattern: with many newcomers, squared prior error is roughly 25–60% higher in the seasons inspected. Trust then varied from about 4.5 to 8.5 games. Because 6 to 8 games is flat, moving inside that range hardly changes a forecast. The unscaled textbook weight came out near 12–18 games and was 0.04 worse. A plausible reason is that it treats strength as fixed and priors as independent of the box scores that inform them.

**Training target.** Starting levels learn to predict each team's season-long rating. That rating was itself pulled toward average by 1.5 games, which made early projections too timid. Using 0.7 games helps mainly in the first 45 days, by 0.006 in development and 0.024 later.

## The change

| | Baseline | Now live |
| --- | ---: | ---: |
| Three-point luck removed | 30% | 40% |
| Free throw luck removed (against a 70% rate) | none | 20% |
| Training target shrinkage | 1.5 games | 0.7 games |
| **MAE 2012–22** | 8.5892 | **8.5801** |
| **MAE 2023–27** | 8.9877 | **8.9692** |
| First 45 days / later games, 2023–27 | 9.356 / 8.767 | 9.320 / 8.760 |
| Brier / log loss, 2023–27 | 0.17575 / 0.51996 | 0.17561 / 0.51954 |
| Slope of actual on forecast margin (1 is ideal) | 1.067 | 1.058 |
| Lined games MAE, 2023–27 | 9.008 | 8.993 |
| Cover rate, 2023–27 (n=12,508) | 51.73% | 51.71% |
| 2026–27 MAE / cover rate (n=2,134) | 9.719 / 48.83% | 9.682 / 49.02% |

Gain by season, in thousandths of a point:

| 12 | 13 | 14 | 15 | 16 | 17 | 18 | 19 | 20 | 21 | 22 | 23 | 24 | 25 | 26 | 27 |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2 | 8 | 13 | 12 | 12 | 4 | 14 | 4 | 9 | 11 | 12 | 11 | 21 | 12 | 22 | 37 |

**A judgment call.** The main locked candidate also included learned roster trust. It passed the rule: +0.0105 [0.007, 0.014] in development under rolling selection, +0.0177 [0.011, 0.024] later. The live version drops that piece because it added nothing later (−0.0008) and needs much more machinery. The simpler version was also locked in advance, but its development gain of 0.0091 [0.006, 0.012] falls just short of the 0.01 bar. The choice between the two used the later window.

## Other constants

Settings marked "learned" come from earlier seasons only. "Chosen" means set by hand.

| Assumption | Origin | Result on 2012–22 |
| --- | --- | --- |
| Half-life 95 days | Nine-candidate search, 2009–18 | Holds, flat |
| Preseason weight 6 games | Previous upgrade, 2012–22 | Holds, flat to 8 |
| Preseason weight equal on both sides of the ball | Chosen | Holds |
| Three-point share 30% | Previous upgrade, 2012–22 | Raised to 40% |
| Expected make rate 34.5% | Chosen | Learned team levels were no better |
| Box-estimated possessions weigh 0.9 | Chosen | 1.0 ties, 0.5 costs 0.009 |
| No cap on margins | Previously tested | Confirmed. Caps of 15–30 cost 0.009–0.094 |
| Pace weight 10 games, 55% carryover | Chosen | All tested values within 0.001 |
| League baseline of 200 games | Chosen | Within 0.001 |
| Home edge 3.2 points | Chosen | 2.9 ties. 2.6 helps later in the season but hurts early |
| Gym correction: 100 games, ±1.8, 75% kept | Chosen | Holds. More shrinkage or less memory costs 0.003–0.005 |
| Twenty solver steps | Chosen | Converged |
| Lineup correction slopes | Learned | Halving or adding half changes nothing |
| Starting level ridge penalty 30 | Chosen | 3 ties, 300 costs 0.010 |
| Player shrinkage 300 minutes, history kept 70% | Chosen | Within 0.002 |
| Playing-time decays 0.8 and 0.7 per game | Chosen | Within 0.001 |
| Older training seasons weigh 85% per year | Chosen | 100% ties, 70% costs 0.001 |
| Program history kept 60% | Chosen | 85% ties, 30% costs 0.003 |
| Last season's weight in the lineup term, 0.6 | Chosen | 1.0 ties, 0.2 costs 0.001 |
| Lineup shrinkage 100 minutes | Chosen | 30 and 300 within 0.001 |
| Player value formula | Chosen | Points alone cost 0.010 |
| Training target uses raw scoring and equal game weights | Chosen | Removing shooting luck costs 0.007. Weighing recent games costs 0.018 |

**Not tested.** Individual weights in the player value formula. The 0.475 free throw possession factor and the 40–105 trip limits. The 70% free throw and 34.5% three-point rates themselves. The error scale's 2,000-game shrinkage and pace scaling. The normal curve for win probability. The games-played stages of the starting level. The 0.3 program shrinkage. Efficiency that adds rather than multiplies. A changing league home edge was tried in the previous upgrade and not repeated. Rest, travel, injuries, recruiting and dated preseason rosters are absent from the model. Home and margin calibration by time of season is being tested separately.

## Limits

- Several families were compared. Three were added after the first development results: the training target, the combined package and the average of ten settings. The drift filter also gained one more starting weight. Rolling selection protects each season from its own future. It does not fully account for which ideas were tried.
- The later window was reused. Its larger gain is encouraging but not independent proof.
- Intervals resample dates. They do not cover persistent differences between eras.
- The archive has no lines for 2024 and 2025. On 12,508 games a cover rate has a standard error near 0.45 points, far larger than the difference between these models.

## Reproduce

```sh
.venv/bin/python -m ratings.assumptions            # development, about 5 minutes
.venv/bin/python -m ratings.assumptions --roster   # also the roster constants, about 10
.venv/bin/python -m ratings.assumptions --later    # locked candidates, about 3
.venv/bin/python -m ratings.experiment --held-out  # original, previous and live models
.venv/bin/python -m unittest ratings.test_assumptions
```

These read the existing database, use up to five processes and a few GB of memory, and delete their temporary files. Nothing is downloaded. Saved output is in `hoops-data/assumptions-development.log`, `assumptions-later.log` and `experiment.log`.
