"""Season team stats for the site's team pages: what each team does, and what it allows.

Only games between D-I teams count. Possessions are the average of both sides' box
estimates, as in RATINGS.md. Play types come from play-by-play, from games whose shots
agree with the box score.
"""

# Each is a numerator and denominator, summed over the season. Box score terms first:
# m, a (field goals), m3, a3, ftm, fta, orb, odrb (opponent's defensive rebounds), tov, ast,
# oblk, ostl (opponent's blocks and steals), pts, poss.
BOX = {
    "efg": ("m + 0.5 * m3", "a"),
    "to": ("tov", "poss"),
    "orb": ("orb", "orb + odrb"),
    "ftr": ("fta", "a"),
    "three": ("m3", "a3"),
    "two": ("m - m3", "a - a3"),
    "ft": ("ftm", "fta"),
    "blk": ("oblk", "a - a3"),
    "stl": ("ostl", "poss"),
    "threeRate": ("a3", "a"),
    "ast": ("ast", "m"),
    "pts3": ("3 * m3", "pts"),
    "pts2": ("2 * (m - m3)", "pts"),
    "ptsFt": ("ftm", "pts"),
}
RIM = "family in ('layup', 'dunk', 'tip')"
MID = f"points = 2 and not {RIM}"
FAST = "fast and not again"
VALUE = "made * (case when points = 3 then 1.5 else 1 end)"
# Play-by-play: what to average, and over which shots.
PLAYS = {
    "rim": ("made", RIM),
    "mid": ("made", MID),
    "rimRate": (f"({RIM})::int", "true"),
    "midRate": (f"({MID})::int", "true"),
    "fast": (VALUE, FAST),
    "fastRate": (f"({FAST})::int", "true"),
    "half": (VALUE, f"not ({FAST})"),
    "second": (VALUE, "again"),
    "offTo": (VALUE, "off_turnover"),
}
KEYS = [*BOX, *PLAYS]
FAST_SECONDS = 6  # After a defensive rebound or a steal.

SQL = f"""
with d1 as (
    select game_id, home_id, away_id from games
    where season = $year and final and home_conf is not null and away_conf is not null
), box as (
    select game_id::bigint game, team_id::bigint team, field_goals_made m, field_goals_attempted a,
           three_point_field_goals_made m3, three_point_field_goals_attempted a3,
           free_throws_made ftm, free_throws_attempted fta, offensive_rebounds orb,
           defensive_rebounds drb, total_turnovers tov, assists ast, blocks blk, steals stl,
           team_score pts, a - orb + tov + 0.475 * fta trips
    from team_boxes join d1 using (game_id) where season = $year and field_goals_attempted > 0
), pairs as (
    select t.* exclude (trips), o.team opponent, o.drb odrb, o.blk oblk, o.stl ostl,
           (t.trips + o.trips) / 2 poss
    from box t join box o on t.game = o.game and t.team <> o.team
), shots as (
    select game_id::bigint game, team_id::bigint team, is_made_shot::int made,
           -- A few games give every shot 0 points, so fall back on the description.
           case when points_attempted in (2, 3) then points_attempted
                when text ilike '%three point%' then 3 else 2 end points, shot_family family,
           coalesce(possession_start_type in ('after_live_ball_turnover', 'after_def_rebound')
                    and seconds_into_possession <= {FAST_SECONDS}, false) fast,
           coalesce(is_second_chance_play, false) again,
           coalesce(possession_start_type in ('after_live_ball_turnover', 'after_dead_ball_turnover')
                    and not again, false) off_turnover
    from plays join d1 using (game_id) where season = $year and is_field_goal and team_id is not null
), checked as (
    select s.*, p.opponent
    from shots s join pairs p using (game, team)
    where game in (
        select game from (select game, team, count(*) n from shots group by all)
        join pairs using (game, team) group by game
        having count(*) = 2 and bool_and(n between 0.85 * a and 1.15 * a))
)
"""


def rates(db, year, group, box_column, shot_column):
    """{team: [value for each of KEYS]}, as percentages. None when it never came up."""
    box = ",".join(f"100.0 * sum({n}) / nullif(sum({d}), 0)" for n, d in BOX.values())
    plays = ",".join(f"100.0 * avg({v}) filter ({w})" for v, w in PLAYS.values())
    a = db.execute(f"{SQL} select {box_column}, {box} from pairs {group}", {"year": year}).fetchall()
    b = db.execute(f"{SQL} select {shot_column}, {plays} from checked {group}", {"year": year}).fetchall()
    shots = {t: x for t, *x in b}
    return {
        t: [None if v is None else round(float(v), 3) for v in (*x, *shots.get(t, [None] * len(PLAYS)))]
        for t, *x in a
    }


def team_stats(db, year):
    """What each team does, what its opponents do against it, and the D-I average."""
    return {
        "keys": KEYS,
        "offense": rates(db, year, "group by 1", "team", "team"),
        "defense": rates(db, year, "group by 1", "opponent", "opponent"),
        "average": rates(db, year, "", "0", "0").get(0, []),
    }
