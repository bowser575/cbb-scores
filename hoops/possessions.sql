-- One row per uninterrupted sequence of offensive actions. Administrative events,
-- steals (already recorded as turnovers), and dead-ball rebounds are not new trips.
-- Technical free throws score outside ordinary possessions and are audited separately.
create or replace temp table actions as
with scored as (
    select *, (home_score-lag(home_score,1,0) over w) dh,
              (away_score-lag(away_score,1,0) over w) da
    from events
    window w as (partition by game_id order by game_play_number)
)
select game_id::bigint game_id, game_play_number::int n, period_number::int period,
       (60*clock_minutes + clock_seconds)::int seconds_left, team_id::bigint team_id,
       is_field_goal fg, is_free_throw ft, is_offensive_rebound oreb,
       (is_turnover or (type_text = 'Not Available' and text ilike '%turnover%')) tov,
       coalesce(ft_trip_kind = 'technical',false) technical,
       case when not scoring_play then 0
            when score_value in (1,2,3) then score_value::int
            -- Some historical made shots (especially hooks) have zero value.
            -- Only infer points from an unambiguous jump by the shooter's team.
            when team_id=home_team_id and dh in (2,3) and da=0 and is_field_goal then dh::int
            when team_id=away_team_id and da in (2,3) and dh=0 and is_field_goal then da::int
            else 0 end pts
from scored
where is_field_goal or is_free_throw or is_turnover or is_offensive_rebound
   or (type_text = 'Not Available' and text ilike '%turnover%');

create or replace temp table trips as
with ordered as (
    select *, lag(team_id) over w prev_team, lag(tov) over w prev_tov,
           lag(fg and pts > 0) over w prev_basket
    from actions where not technical and team_id is not null
    window w as (partition by game_id, period order by n)
), numbered as (
    select *, sum((prev_team is distinct from team_id or prev_tov
                 or (prev_basket and not ft))::int)
             over (partition by game_id order by n rows unbounded preceding)::int possession
    from ordered
)
select game_id, possession, team_id, period, min(n) first_play, max(n) last_play,
       arg_min(seconds_left,n) first_clock, arg_max(seconds_left,n) last_clock,
       sum(pts)::int points, sum(fg)::int fga, sum(ft)::int fta,
       bool_or(tov) turnover, bool_or(oreb) second_chance
from numbered group by game_id, possession, team_id, period;

-- Keep raw trips for inspection. Only release qualified games into the rate tables.
insert into audits
with counts as (
    select game_id::bigint game_id, count(*) plays, count(distinct game_play_number) unique_plays,
           sum(is_substitution::int) subs, max(period_number) periods
    from events group by 1
), totals as (
    select t.game_id, count(*) filter (t.team_id=g.home_id) hp, count(*) filter (t.team_id=g.away_id) ap,
           sum(points) filter (t.team_id=g.home_id) hpts, sum(points) filter (t.team_id=g.away_id) apts,
           sum(turnover::int) turnovers, count(*) n
    from trips t join games g using(game_id) group by 1
), box_checks as (
    select game_id,bool_or(abs(tov-turnovers)>3 or abs(shots-fga)>3) mismatch
    from (select game_id,team_id,sum(turnover) tov,sum(fga) shots from trips group by 1,2)
    join boxes using(game_id,team_id) group by game_id
), tech as (
    select a.game_id, sum(pts) filter (a.team_id=g.home_id) ht, sum(pts) filter (a.team_id=g.away_id) atp
    from actions a join games g using(game_id) where technical group by 1
)
select c.game_id, plays, subs, periods, hp, ap, coalesce(ht,0), coalesce(atp,0),
       case when not coalesce(g.final,false) then 'no final'
            when plays <> unique_plays then 'duplicate sequence'
            when coalesce(turnovers,0) = 0 then 'no turnovers'
            when mismatch then 'box mismatch'
            when hp + ap <> n or least(hp,ap)<35 or abs(hp-ap)>4 or greatest(hp,ap)>115+10*(periods-2)
                then 'implausible counts'
            when hpts + coalesce(ht,0) is distinct from home_score
              or apts + coalesce(atp,0) is distinct from away_score then 'score mismatch'
            else 'ok' end
from counts c left join totals using(game_id) left join tech using(game_id) left join box_checks using(game_id) left join games g using(game_id);

insert into possession_log select * from trips order by game_id, possession;

-- Include the score carried into the final five, even when there is no event at 5:00.
insert into margins
with scores as (
    select game_id,game_play_number n,home_score-away_score margin,
           period_number period,clock_minutes*60+clock_seconds remaining from events
)
select game_id, greatest(max(margin),0),greatest(-min(margin),0),
       arg_max(margin,n) filter (period=1 or (period=2 and remaining>=300)),
       -arg_max(margin,n) filter (period=1 or (period=2 and remaining>=300))
from scores group by 1;
