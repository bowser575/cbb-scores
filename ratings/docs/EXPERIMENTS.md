# Model experiment log

Everything tried on the HoopsDB spread model, in order, including what failed. Read this before proposing a change. Add an entry for every experiment, whatever the result.

[RATINGS.md](../RATINGS.md) describes the live model. [ASSUMPTIONS.md](../ASSUMPTIONS.md) has the full tables behind entry 4.

Gains are points of margin MAE on identical games. Positive is better. Brackets are 95% intervals from resampling game dates.

## Rules

1. **Better overall comes first.** The owner's rule: never ship a model that beats Torvik this season but is worse overall. A change must improve all-games MAE in both 2012–22 and 2023–26.
2. **Choose on 2012–22.** Lock candidates before opening later seasons. Report the current season against Torvik, but do not use it to choose. Entry 8 is the one exception, and says so.
3. **Bar for adoption:** a gain of at least 0.01, an interval above zero in both windows, most seasons better, and no loss early (first 45 days) or later.
4. **No leaks.** A forecast uses only earlier dates. Doubleheaders share one table. Coefficients come from earlier seasons.
5. **Stay independent.** No betting lines, Torvik, KenPom or polls as inputs. They are benchmarks only.
6. **2023–27 is not a clean holdout.** Every upgrade since entry 2 has been checked on it. Only games not yet played can give a clean test.
7. **Suspect exact ties.** A variant identical to the baseline usually means an empty input, not a useless idea. See the on/off impact row under entry 5.

## Where the model stands

| Version | 2012–22 | 2023–27 | 2026–27 | Setting |
| --- | ---: | ---: | ---: | --- |
| 1. Score only | 8.749 | 9.169 | | `ORIGINAL` |
| 2. Player-informed | 8.589 | 8.988 | 9.741 | `PREVIOUS` |
| 4. Tested assumptions | 8.580 | 8.969 | 9.704 | `TESTED` |
| 5. Style correction | 8.560 | 8.933 | 9.660 | `STYLED` |
| 8. Travel (**live**) | **8.555** | **8.927** | **9.653** | `CURRENT` |

Games: 58,771, 25,107 and 2,150. The 2026–27 column runs through December 21, 2026.

**Against Torvik, on shared games:**

| | Games | Live model | Torvik | Our lead |
| --- | ---: | ---: | ---: | ---: |
| 2019–22 | 20,319 | 8.816 | 8.993 | +0.178 [0.136, 0.219] |
| 2023–26 | 22,916 | 8.857 | 9.052 | +0.195 [0.157, 0.230] |
| 2026–27 so far | 2,142 | 9.643 | 9.645 | +0.003 [−0.109, 0.123] |
| – openers | 213 | 9.837 | 9.486 | −0.350 [−0.715, 0.276] |
| – after openers | 1,929 | 9.621 | 9.663 | +0.042 [−0.066, 0.150] |

**The 2026–27 lead is a hair, and it was chosen for.** Entry 8 used this season's games to pick between settings, at the owner's request. Treat it as a tie and not as evidence of being better this season. The 2019–26 leads are the evidence. After day 49 of the four previous seasons our lead was 0.12, 0.27, 0.22 and 0.21. Only games after December 21, 2026 can test this season fairly.

## 1. Original model (December 22, 2026)

Ridge-adjusted offense, defense and pace from scores alone. A nine-candidate search on 2009–18 chose a 95-day half-life, four games of preseason weight and 90% carryover. `ratings.tune` repeats it.

- It trailed Torvik by 0.03 over 45,377 shared games and by 0.37 on this season's lined games.
- **Picking big disagreements with the market is not an edge.** Gaps of 5+ points covered 53.3% over the long run and 44.1% this season.
- KenPom: only 30 saved forecasts exist, too few to judge.

## 2. Player-informed starting levels (adopted)

Error came from the first few games. The old model carried over last year's rating although returning players supply only about 30% of minutes.

| Change | 2012–22 | Verdict |
| --- | ---: | --- |
| Learned starting level from program history, conference and players | +0.128 | Adopted |
| Remove 30% of unusual three-point shooting | +0.032 | Adopted, together with the lineup term |
| Correction for recent lineup changes | +0.011 | Adopted |
| Cap blowouts | negative | Rejected |
| Changing league-wide home edge | none | Rejected |

Total gain on 2023–27: 0.181 [0.156, 0.206].

## 3. Home and margin calibration (not adopted alone)

A side check fitted four numbers from earlier seasons: home edge and margin scale, each for the first 45 days and for later. It ran on version 2.

| 2023–27 | Gain |
| --- | ---: |
| All games | +0.010 [+0.004, +0.016] |
| First 45 days | +0.024 [+0.008, +0.040] |
| Later | +0.002 [−0.001, +0.005] |

It was scored on 2023–27 only, without a development check. Cover rate slipped from 51.73% to 51.54%. Learned values for 2027 were +0.38 home points early, −0.23 later, and 4.6% wider margins early.

## 4. Systematic test of the assumptions (adopted)

210 joint settings, ablations, Bayesian alternatives and roster constants. Full results are in [ASSUMPTIONS.md](../ASSUMPTIONS.md).

- **95 days:** 65–130 are equivalent. **Six preseason games:** 6–8 is flat. **Three-point share:** 30% was low and is now 40%.
- **Adopted:** 40% three-point share, 20% free throw share, 0.7-game training target. +0.009 on 2012–22, +0.0185 on 2023–27.
- **No gain:** learned trust in roster priors, a Bayesian drift filter, learned team shooting levels, fading or side-specific preseason weights, averaging the ten best settings.
- **Lesson:** retuning existing constants is exhausted. Further gains need new information.

## 5. Style correction (adopted December 23, 2026)

**Idea.** Teams with equal efficiency are not equally likely to repeat it. Twelve box and play-by-play columns are adjusted for opponents like scoring is. A ridge regression then learns from earlier seasons' forecast errors how far to move each team. Code: [style.py](../style.py).

**Result.** Better in all 16 seasons, early and late.

| | Games | Gain over version 4 |
| --- | ---: | ---: |
| 2012–22, used to choose | 58,771 | +0.020 [0.015, 0.026] |
| 2023–26, opened after locking | 22,957 | +0.035 [0.025, 0.045] |
| 2026–27 so far | 2,150 | +0.044 [0.003, 0.088] |

Cover rate on 12,508 lined games in 2023–27 went from 51.71% to 52.42%. Break-even at −110 is 52.38%, quote times are unverified and this season sits at 49.06%. **Not evidence of a betting edge.**

**Method.** The protocol was written before scoring anything. Later seasons were opened once for three locked candidates. The production form then swapped a pairwise early-season term for a per-team one so that ratings stay consistent across pages. That was checked on both windows and changed nothing (+0.0204 and +0.0351).

What had already been seen: error by stage of season against Torvik for 2019–27, and entry 3. Both pointed toward early-season scale. The style columns were found on 2012–22 alone.

**Which columns matter.** Cost of dropping each from the locked version on 2012–22: assists 0.005, blocks 0.004, free throw luck 0.002, two-point luck 0.002, threes tried 0.0015, rim attempts 0.0015. The rest are within 0.001. Teams that assist more, attack the rim and protect it beat their efficiency. The simpler version without play-by-play gained 0.019 and 0.028. Calibration alone gained 0.003 and 0.010.

**Insensitive to:** ridge penalty 0.1–40, coefficient memory of one year to forever, column half-life 45 days to none, column shrinkage 3–12 games, daily or yearly coefficient updates.

### Tested on top and left out

Gains on 2012–22. The first group was added to calibration, the second to the full style correction.

| Idea | Gain | |
| --- | ---: | --- |
| Elo as a second opinion | 0.000 | |
| Conference strength, starting level, program history | 0.000 | |
| Newcomers, returning minutes, experience | −0.002 | |
| Recent forecast errors, 25-day form, no recency | 0.000 | |
| Curved margin scale, pace interactions | 0.000 | |
| **Travel distance** (state to state), adopted by city in entry 8 | **+0.004** [0.002, 0.006] | Also +0.004 [−0.000, 0.008] on 2023–26, −0.001 this season. Below the bar and needs venue data. The best small gain left |
| Time zones | +0.002 | Mostly the same signal as distance |
| Altitude | 0.000 | |
| Rest days and games in the last week | 0.000 | |
| Rematches | +0.001 | |
| Neutral games in a team's own state or city | 0.000 | |
| Garbage time, first half, live-ball turnovers | +0.001 | Needs possession logs, about 60–90% covered before 2018 |
| Style effects that change through the season | +0.001 | |

## 6. Better starting levels (nothing adopted)

Openers are the one place Torvik clearly beats us. Our home teams, usually favorites, were underrated by 1.0 points in 2019–22, 2.5 in 2023–25 and about 3 since. The learned scale in entry 5 recovers part of it.

Error here is the miss on a team's season-long net rating before its first game. The live model misses by 6.55 (2015–22) and 7.19 (2023–25).

| Idea | 2015–22 | 2023–25 | Verdict |
| --- | ---: | ---: | --- |
| Last season's style columns | 6.53 | 7.18 | Too small to matter |
| Last season's late form | 6.54 | 7.20 | None |
| Programs that keep beating their level | 6.55 | 7.18 | None once training years match |
| Forget old seasons faster (50% a year) | | 7.14 | Worse from the first box score on |
| Nonlinear model (Gaussian process) | 6.53 on 2012–22 | | Under 0.4% better |
| Made shots and free throws per player | 6.55 | | None |

**The limit is information, not model shape.** We do not know an opening-night roster until the first box score.

**On/off player impact could not be tested.** Lineup possessions exist only from 2025. The first run matched the baseline exactly because its input was empty. Revisit once several seasons exist.

## 7. Style matchups and nonlinear effects (nothing adopted)

Tested December 23, 2026 on 2012–22, on top of the live model. The bar was written first. Nothing reached it, so 2023–27 was not opened for any of these.

| Idea | Best of the settings tried | Verdict |
| --- | ---: | --- |
| Each offensive column against the same defensive column | +0.0003 [−0.0001, 0.0006] | None |
| Every offensive column against every defensive one (144 pairs) | +0.0002 [−0.0001, 0.0006] | None. −0.004 with a light penalty |
| Pairs of a team's own columns (78) | +0.0003 [−0.0004, 0.0011] | None |
| Nonlinear correction (500 random Fourier features) | +0.0009 [−0.0012, 0.0031] | None. Up to −0.014 with a light penalty |
| Travel distance, rest and rematches together | +0.0044 [0.0017, 0.0073] | Real but small. Distance alone gives +0.0038 |

**Style matchups do not matter at this level.** Good rebounding teams gain nothing extra against poor rebounding teams beyond the two ratings added together. More flexible models on these columns lose accuracy. Further gains need new information.

## 8. Travel, faster fade and longer memory (adopted December 23, 2026)

**Why.** The owner asked for a model ahead of Torvik on this season's games so far, without being worse overall. So 2026–27 **was used to choose** here. The gate: no worse than entry 5 on 2012–22 and on 2023–26.

**What changed.** Code: [travel.py](../travel.py), [cities.csv](../cities.csv).
1. The learned correction gets one more input: how much farther the visitor traveled, in log miles between cities. A team's base comes from earlier seasons only.
2. Its early-season terms fade over one game instead of two.
3. Each earlier season counts 90% as much as the next, instead of 80%.

| | Games | Gain over entry 5 |
| --- | ---: | ---: |
| 2012–22 | 58,771 | +0.004 [0.002, 0.007] |
| 2023–26 | 22,957 | +0.006 [0.001, 0.011] |
| 2026–27 so far | 2,150 | +0.007 [−0.008, 0.022] |

Better in 11 of 15 full seasons, worse in 2012, 2020, 2021 and 2026 by at most 0.007. **This is below the 0.01 bar in the rules.** It was adopted because both long windows improve with intervals above zero, and because the owner set the goal. It is a small, real gain, nearly all from travel.

**How it was searched.** 205 settings in three rounds, with research code.

| Round | Tried | Passed the gate and beat Torvik |
| --- | ---: | --- |
| Memory, daily updates, fade length, travel by state | 40 | 0 |
| Fade, first-game terms, heavier clipping of big misses | 144 | 3, by 0.002 or less |
| Travel by city, with fade and memory | 21 | 13, including all 7 with the one-game fade |

- **City beats state** once every venue is matched: +0.006 against +0.005 with daily updates. With 4% unmatched it looked no better. The travel formula was chosen on 2012–22 alone. Scales from 25 to 1,000 miles are nearly equal.
- **Daily updating** of the weights gains about 0.001 more on 2012–22, and was left out as not worth the complexity.
- **Clipping misses at 4 or 8 points** instead of 16 is worse everywhere.

**A bug worth remembering.** The first production build fed each game's own possession count to the correction, because a local variable reused the name of the travel input. The clue was a gain far below the research result and a travel weight near zero. It was fixed before adoption, and no reported number uses it. `test_a_game_cannot_inform_its_own_forecast` now covers it.

## Forward test (started December 23, 2026)

Picks from the live model and Torvik are saved before tip-off to the `ratings-data` branch and scored on the same games. Read this record before claiming anything about the current season.

First look, before the log began: the model was locked before December 22 results were available. On the 43 of that day's games with a saved Torvik projection, it missed by 6.51 and Torvik by 6.13. That is one standard error, too few games to mean much, and enough to erase the 0.003 lead in entry 8.

## Ideas not yet tried

1. **Dated preseason rosters, transfers and recruiting ratings.** The biggest known gap. They need a source with real publication dates, or a snapshot saved each October from now on.
2. **Injury and availability news.** The model sees an absence only after a box score.
3. **Shot location quality.** Full coordinates start in 2026, with 6–27% coverage from 2014 to 2025.
4. **On/off player impact**, once enough seasons have lineups.

## Reproduce

```sh
.venv/bin/python -m ratings.experiment --held-out   # every version on identical games, about 2 minutes
.venv/bin/python -m ratings.assumptions             # entry 4, development
.venv/bin/python -m ratings.tune                    # entry 1
.venv/bin/python -m unittest ratings.test_style ratings.test_travel
```

The exploratory scripts and written protocol for entries 5 to 8 are in `hoops-data/research/2026-12-23-style/` on the original machine. They are saved as run, against the version 4 archive, with paths from that session. They are not maintained, and they import this folder by its old name, `hoops`.
