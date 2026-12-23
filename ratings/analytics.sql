create view possessions as select p.* from possession_log p join audits using(game_id) where status='ok';

create view coverage as
with t as (select game_id,count(distinct team_id) teams from boxes group by 1),
     b as (select game_id,count(distinct team_id) teams from players group by 1),
     r as (select game_id,count(*) teams from rotation_checks where status='ok' group by 1)
select season, count(*) finals, count(*) filter(t.teams=2) team_boxes,
       count(*) filter(b.teams=2) player_boxes,count(plays) play_by_play,
       count(*) filter(status='ok') qualified, count(*) filter(r.teams=2) rotations
from games left join audits using(game_id) left join t using(game_id)
left join b using(game_id) left join r using(game_id) where final group by season;

create table team_games as
with sides as (
    select g.game_id,season,game_date,home_id team_id, home team,away opponent,home_score pts,away_score allowed,
           home_conf conf,away_conf opp_conf,home_after elo,home_probability probability,
           home_poss poss,away_poss def_poss,home_peak peak,home_5 margin5,status
    from games g join games_elo using(game_id) left join audits using(game_id) left join margins using(game_id)
    union all
    select g.game_id,season,game_date,away_id,away,home,away_score,home_score,away_conf,home_conf,away_after,
           1-home_probability,away_poss,home_poss,away_peak,away_5,status
    from games g join games_elo using(game_id) left join audits using(game_id) left join margins using(game_id)
)
select s.*,pts>allowed won,b.fgm,b.threes,b.fga,b.fta,b.oreb,b.turnovers
from sides s left join boxes b using(game_id,team_id);

create view team_ratings as
select season,team_id,arg_max(team,game_date) team,count(*) games,sum(won) wins,
       arg_max(elo,(game_date,game_id)) elo,avg(pts) ppg,avg(allowed) opp_ppg,
       count(*) filter(status='ok') tracked,
       100*sum(pts) filter(status='ok')/nullif(sum(poss) filter(status='ok'),0) offense,
       100*sum(allowed) filter(status='ok')/nullif(sum(def_poss) filter(status='ok'),0) defense,
       offense-defense net,
       100*sum(fgm+0.5*threes)/nullif(sum(fga),0) efg,
       avg((poss+def_poss)/2) filter(status='ok') pace
from team_games where conf is not null group by season,team_id;

-- Shrink per-40 Game Score toward the minutes-weighted season average.
create view player_ratings as
with totals as (
    select p.season,p.team_id,p.athlete_id,any_value(p.player) player,any_value(p.team) team,
           count(*) games,sum(p.minutes) as minutes,avg(points) ppg,avg(p.assists) apg,
           avg(p.oreb+p.dreb) rpg,sum(points)*50/nullif(sum(p.fga+0.475*p.fta),0) ts,
           sum(points+0.4*p.fgm-0.7*p.fga-0.4*(p.fta-p.ftm)+0.7*p.oreb+0.3*dreb+
               steals+0.7*assists+0.7*blocks-0.4*fouls-p.turnovers) gscore
    from players p join team_games t using(game_id,team_id)
    where p.minutes>0 and athlete_id is not null and t.conf is not null
      and p.points+p.fgm+p.fga+p.fta+p.ftm+p.oreb+dreb+steals+assists+blocks+fouls+p.turnovers is not null
    group by p.season,p.team_id,p.athlete_id
)
select *,40*(gscore+200*sum(gscore) over w/sum(minutes) over w)/(minutes+200) rating
from totals window w as (partition by season);

-- Attribute each trip to the five on the floor at the first offensive action.
create table lineup_games as
with joined as (
    select s.game_id,s.team_id,p1,p2,p3,p4,p5,p.team_id=s.team_id offense,points
    from stints s join possessions p on p.game_id=s.game_id and p.first_play between s.first_play and s.last_play
)
select game_id,team_id,p1,p2,p3,p4,p5,count(*) filter(offense) poss,
       count(*) filter(not offense) def_poss,sum(points) filter(offense) pts,
       sum(points) filter(not offense) allowed from joined group by all;

create view lineup_ratings as
with totals as (
    select season,team_id,p1,p2,p3,p4,p5,count(*) games,
           sum(poss) poss,sum(def_poss) def_poss,
           100*sum(pts)/nullif(sum(poss),0) offense,
           100*sum(allowed)/nullif(sum(def_poss),0) defense,offense-defense net
    from lineup_games join games using(game_id) group by season,team_id,p1,p2,p3,p4,p5
), names as (
    select season,team_id,athlete_id,any_value(player) player,any_value(team) team
    from players where season in (select distinct season from totals) group by season,team_id,athlete_id
)
select t.*,a.team,concat_ws(' · ',a.player,b.player,c.player,d.player,e.player) lineup
from totals t
join names a using(season,team_id)
join names b using(season,team_id)
join names c using(season,team_id)
join names d using(season,team_id)
join names e using(season,team_id)
where a.athlete_id=p1 and b.athlete_id=p2 and c.athlete_id=p3 and d.athlete_id=p4 and e.athlete_id=p5;
