-- The source has no usable neutral-site flags before 2008. Require two
-- conference IDs as the archive's proxy for D-I vs D-I competition.
with eligible as (
    select g.*, coalesce(greatest(2,s.status_period::int),2) periods, s.status_type_name,
           a.status, (a.home_poss+a.away_poss)/2 trips,
           (h.fga+v.fga+0.475*(h.fta+v.fta)-h.oreb-v.oreb+h.turnovers+v.turnovers)/2 estimated
    from games g join schedules s using(game_id)
    left join audits a using(game_id)
    left join boxes h on h.game_id=g.game_id and h.team_id=g.home_id
    left join boxes v on v.game_id=g.game_id and v.team_id=g.away_id
    where g.home_conf is not null and g.away_conf is not null and g.season>=2008
      and g.home_id>0 and g.away_id>0 and g.home_id<>g.away_id
      and ((g.final and least(g.home_score,g.away_score)>0) or s.status_type_name='STATUS_SCHEDULED')
)
select season,game_id,game_date,home_id,away_id,neutral,home_score,away_score,
       case when status='ok' then trips
            when estimated*40/(40+5*(periods-2)) between 40 and 105 then estimated end poss,
       40+5*(periods-2) duration,
       case when status='ok' then 'plays' when poss is not null then 'box' else 'missing' end kind,
       home,away,home_conf,away_conf,final
from eligible order by season,game_date,game_id
