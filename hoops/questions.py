"""Translate supported sports questions into parameterized, inspectable queries."""

import re

EXAMPLES = [
    "Biggest blown leads in 2026",
    "How often do teams win after trailing by 10 with 5 minutes left in 2026?",
    "Best lineups for Duke in 2026",
    "Which teams had the best defense in 2025?",
    "Top 10 players by rating in 2026",
    "Biggest upsets in 2024",
    "Most wins after trailing with 5 minutes left in 2026",
    "NFL Elo rankings in 2025",
    "Data coverage by season",
]


def ask(db, question):
    q = " ".join(question.lower().split())
    if len(q) > 240 or not q:
        raise ValueError(
            "Enter a short question about a team, player ranking, game or season."
        )
    nfl = bool(re.search(r"\bnfl\b", q))
    source = "football" if nfl else "games"
    if (
        nfl
        and not db.execute(
            "select count(*) from duckdb_tables() where table_name='football'"
        ).fetchall()[0][0]
    ):
        raise ValueError("Run sync with NFL data and rebuild first.")
    years = re.findall(r"\b(?:19|20)\d{2}\b", q)
    if len(years) > 1 or re.search(
        r"\b(since|between|before|after 20\d\d|all.time)\b", q
    ):
        raise ValueError("Choose one season, using its ending year for basketball.")
    season = (
        int(years[0])
        if years
        else db.execute(f"select max(season) from {source} where final").fetchall()[0][
            0
        ]
    )
    if re.search(
        r"\b(?:on the road|home games|away games|halftime|ranked|against|versus|vs|conference games|overtime)\b",
        q,
    ):
        raise ValueError(
            "That filter isn't supported. Try a single school, season or lead size."
        )
    top = re.search(r"\b(?:top|bottom|first) (\d{1,3})\b", q)
    limit = min(100, max(1, int(top[1]))) if top else 25
    params = [season]
    note = ""
    if "coverage" in q and not nfl:
        sql = "select * from coverage order by season desc"
        params = []
        title = "Basketball coverage by season"
        note = "Counts of finals. Rotations require validated lineups on both sides."
    elif nfl:
        if not re.search(r"elo|teams?|rank|points|scoring|wins|defense", q):
            raise ValueError(
                "NFL supports team rankings by Elo, wins, scoring or defense."
            )
        order = (
            "wins desc"
            if "wins" in q
            else "allowed asc"
            if "defense" in q
            else "ppg desc"
            if re.search(r"points|scoring", q)
            else "elo desc"
        )
        title = f"NFL · {season} · {order.split()[0]}"
        note = "Completed games including postseason. Team codes follow nflverse."
        sql = f"""with sides as (
            select season,game_date,home_id team,home_score pts,away_score opp,home_after rating
            from football join football_elo using(game_id)
            union all select season,game_date,away_id,away_score,home_score,away_after
            from football join football_elo using(game_id)
        ) select team,count(*) games,sum(pts>opp) wins,sum(pts=opp) ties,
            round(avg(pts),1) ppg,round(avg(opp),1) allowed,round(arg_max(rating,game_date),1) elo
        from sides where season=? group by team order by {order},team limit {limit}"""
    else:
        # A full school name in the question is a filter. Prefer the longest
        # matching name, e.g. Michigan State over Michigan.
        schools = db.execute(
            "select distinct team,team_id from team_games where season=? and conf is not null",
            params,
        ).fetchall()
        if not schools:
            raise ValueError(f"No completed college basketball games for {season}.")
        aliases = {"unc": "north carolina", "uconn": "uconn", "ku": "kansas"}
        normalized = re.sub(r"\b(unc|uconn|ku)\b", lambda m: aliases[m[0]], q)
        matched = [
            (name, tid)
            for name, tid in schools
            if name
            and re.search(r"(?<!\w)" + re.escape(name.lower()) + r"(?!\w)", normalized)
        ]
        team = ""
        team_filter = ""
        if matched:
            name, tid = max(matched, key=lambda x: len(x[0]))
            if any(
                other.lower() not in name.lower() or (other == name and oid != tid)
                for other, oid in matched
            ):
                raise ValueError("Choose one unambiguous school at a time.")
            team = " · " + name
            team_filter = " and team_id=?"
            params.append(tid)
        elif re.search(r"\b(?:for|by|of) [a-z]+", q) and re.search(
            r"\bfor (?!the |20\d\d)", q
        ):
            raise ValueError(
                "I couldn't match the school. Use its full name, for example Duke or Michigan State."
            )
        outcome = re.match(r"show (wins|losses) (?:when|after)", q)
        if outcome or re.search(r"how often|win rate|win percentage|what percent", q):
            match = re.search(
                r"\b(trailing|down|leading|up|behind)(?: by)?(?: at least)? (\d{1,2})\b",
                q,
            )
            if not match or int(match[2]) < 1:
                raise ValueError(
                    "Try asking how often teams win after trailing by 10 in 2026."
                )
            if re.search(
                r"\b(?:minutes?|mins?|seconds?|left|remaining)\b", q
            ) and not re.search(r"\b(?:5|five) (?:minutes?|mins?)\b", q):
                raise ValueError(
                    "Time filters support five minutes left in regulation."
                )
            late = bool(re.search(r"\b(?:5|five) (?:minutes?|mins?)\b|5:00", q))
            down = match[1] in ("trailing", "down", "behind")
            margin = (
                ("-margin5" if down else "margin5")
                if late
                else ("deficit" if down else "peak")
            )
            title = f"Win rate when {'down' if down else 'up'} {match[2]}+"
            title += " at 5:00" if late else " at any point"
            note = "Each qualifying team counts once per game. Includes overtime results. Only games with qualified play-by-play."
            params.append(int(match[2]))
            base = f"""with results as (
                select *,sum(peak) over(partition by game_id)-peak deficit from team_games where season=?
            ), filtered as (
                select *,{margin} gap from results where status='ok'{team_filter} and {margin}>=?
            )"""
            if outcome:
                title = title.replace("Win rate", outcome[1].title())
                condition = "won" if outcome[1] == "wins" else "not won"
                note = "Up to 100 matching games, largest margin first. Select a game to see its scoring history."
                sql = (
                    base
                    + f"""select game_date,team,opponent,pts,allowed,gap,game_id from filtered
                    where {condition} order by gap desc,game_id limit 100"""
                )
            else:
                sql = (
                    base
                    + """select count(*) team_games,count(*) filter(won) wins,
                    count(*) filter(not won) losses,round(100*avg(won::int),2) win_pct from filtered"""
                )
        elif re.search(r"lineups?|five.man|rotations?", q):
            minimum = 20 if team else 80
            title = "Lineups by net rating"
            note = f"At least {minimum} trips on each side. First-action lineups from validated rotations. Technical free throws excluded."
            sql = f"""select team,lineup,games,poss,def_poss,round(offense,1) offense,
                round(defense,1) defense,round(net,1) net from lineup_ratings
                where season=?{team_filter} and least(poss,def_poss)>={minimum}
                order by net desc,poss desc,lineup limit {limit}"""
        elif re.search(r"players?|scorers?|rebounders?|passers?|assists?", q):
            metric = (
                "apg"
                if re.search(r"assists?|passer", q)
                else "rpg"
                if "rebound" in q
                else "ppg"
                if re.search(r"scor|points|ppg", q)
                else "ts"
                if "shooting" in q
                else "rating"
            )
            title = f"Players by {metric.upper()}"
            note = "At least 100 minutes with complete box scores. Rating is Game Score per 40 minutes, adjusted toward the season average."
            sql = f"""select player,team,games,round(minutes) as minutes,round(ppg,1) ppg,round(rpg,1) rpg,
                round(apg,1) apg,round(ts,1) ts_pct,round(rating,2) rating from player_ratings
                where season=?{team_filter} and minutes>=100 order by player_ratings.{metric} desc nulls last,player limit {limit}"""
        elif re.search(r"bl[oe]w|lost.*lead|comeback|upset|trailing|collapse", q):
            if "upset" in q:
                title, where, order = (
                    "Biggest upsets",
                    "won and probability<0.5",
                    "probability",
                )
                note = "Winners ranked by lowest pregame Elo probability."
                extra = "round(probability*100,1) win_pct"
            elif "trailing" in q or "5 minutes" in q or "five minutes" in q:
                title, where, order = (
                    "Wins from behind at 5:00",
                    "won and margin5<0 and status='ok'",
                    "margin5",
                )
                extra = "-margin5 deficit"
                note = "Deficit with five minutes left in regulation. Includes overtime wins."
            elif "comeback" in q:
                title, where, order = (
                    "Biggest comebacks",
                    "won and status='ok' and deficit>0",
                    "deficit desc",
                )
                extra = "deficit"
            else:
                title, where, order = (
                    "Biggest blown leads",
                    "not won and status='ok' and peak>0",
                    "peak desc",
                )
                extra = "peak lead"
            if "most wins" in q and "trailing" in q:
                title = "Most wins from behind at 5:00"
                sql = f"""select team,count(*) wins,max(-margin5) largest_deficit from team_games
                    where season=?{team_filter} and {where} group by team order by wins desc,team limit {limit}"""
            else:
                sql = f"""with results as (select *,sum(peak) over(partition by game_id)-peak deficit
                    from team_games where season=?)
                    select game_date,team,opponent,pts,allowed,{extra},game_id from results
                    where {where}{team_filter} order by {order},game_id limit {limit}"""
            note = (
                note
                or "Largest lead at any point in a game with qualified play-by-play."
            )
        elif re.search(
            r"teams?|elo|rank|offens|defens|pace|fastest|scoring|wins|efficien|net rating|efg",
            q,
        ):
            metric = next(
                (
                    m
                    for pattern, m in [
                        (r"defens", "defense"),
                        (r"offens", "offense"),
                        (r"net rating|efficien", "net"),
                        (r"efg", "efg"),
                        (r"pace|fastest", "pace"),
                        (r"scoring|points", "ppg"),
                        (r"wins", "wins"),
                    ]
                    if re.search(pattern, q)
                ),
                "elo",
            )
            direction = "asc" if metric == "defense" else "desc"
            if re.search(r"worst|bottom|lowest", q):
                direction = "desc" if direction == "asc" else "asc"
            title = f"Teams by {metric.upper()}"
            note = "At least 5 games. Offense and defense are points per 100 possessions in qualified games. Pace is trips per team per game."
            check = (
                " and tracked>=5"
                if metric in ("offense", "defense", "net", "pace")
                else ""
            )
            sql = f"""select team,games,wins,round(elo,1) elo,round(ppg,1) ppg,tracked,round(offense,1) offense,
                round(defense,1) defense,round(net,1) net,round(pace,1) pace,round(efg,1) efg_pct
                from team_ratings where season=?{team_filter} and games>=5{check} and {metric} is not null
                order by team_ratings.{metric} {direction},team limit {limit}"""
        else:
            raise ValueError(
                "Try asking about comebacks, blown leads, upsets, player or team rankings, lineups or data coverage."
            )
        title += f" · {season}{team}"
    result = db.execute(sql, params)
    columns = [col[0] for col in result.description]
    rows = result.fetchall()
    return {
        "title": title,
        "note": note,
        "columns": columns,
        "rows": rows,
        "sql": sql,
        "parameters": params,
    }
