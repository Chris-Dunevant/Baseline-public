"""Build one lazy history file per active program. Never join players by name."""
import json
import college_game_boxes


def field_rates(lab, year):
    """Per team-game, weighting each recorded side equally."""
    return {league:lab.execute(f'''SELECT avg({score}),avg(allowed) FROM {table}
        WHERE season=? AND {score} IS NOT NULL AND allowed IS NOT NULL''',[year]).fetchall()[0]
        for league,score,table in [('nba','points','nba_game'),('college','team_score','team_context')]}


def peer_metrics(metrics):
    return [metrics.get(k) for k in ('gp','wins','off','defense','pace','margin','scored','conf_wins','conf_losses','last_wins','last_games','published')]


# Conference games as ESPN's standings count them. See recent_and_conference.
COUNTS = """s.conference_competition AND NOT (s.neutral_site AND coalesce(s.notes_headline,'')<>'')
              AND NOT regexp_matches(lower(coalesce(s.notes_headline,'')),'tournament|championship|quarterfinal|semifinal|round|playoff|final')"""


def recent_and_conference(lab,year):
    """Conference W-L, last-ten W-L and points per game for each team.

    ESPN also flags conference tournaments and early-season events between members,
    but leaves them out of its standings. Those carry a headline: a round name, or an
    event name at a neutral site. Unlabelled neutral-site league games do count.
    This reproduced ESPN's final record for 363 of 365 teams in 2026.
    `published` holds ESPN's conference record only when it differs.
    """
    rows=lab.execute(f'''WITH sides AS (SELECT t.team_id,t.won,t.team_score,
            {COUNTS} counts,
            row_number() OVER(PARTITION BY t.team_id ORDER BY b.game_date DESC,t.game_id DESC) latest
          FROM team_context t JOIN team_boxes b USING(season,game_id,team_id)
          LEFT JOIN schedules s USING(season,game_id) WHERE t.season=?)
        SELECT team_id,avg(team_score),count(*) FILTER(counts AND won),count(*) FILTER(counts AND NOT won),
          count(*) FILTER(latest<=10 AND won),count(*) FILTER(latest<=10) FROM sides GROUP BY team_id''',[year]).fetchall()
    published=dict(lab.sql('SELECT team_id,conference_record FROM published_records').fetchall())
    result={}
    for tid,scored,wins,losses,last_wins,last_games in rows:
        listed=published.get(tid)
        result[tid]=dict(scored=scored,conf_wins=wins,conf_losses=losses,last_wins=last_wins,last_games=last_games,
                         published=listed.replace('-','–') if listed and listed!=f'{wins}-{losses}' else None)
    return result


def unplayed(lab,year):
    """0-0 records for listed teams with no player or team box this season. Rates stay missing, so they are never ranked.

    `listed` and `published` hold ESPN's overall and conference records when they already show a game that the box scores lack.
    """
    return {tid:dict(gp=0,wins=0,sample=0,conf_wins=0,conf_losses=0,last_wins=0,last_games=0,
                     **{key:record.replace('-','–') for key,record in zip(('listed','published'),espn) if record and record!='0-0'})
            for tid,*espn in lab.execute('''SELECT p.team_id,r.record,r.conference_record FROM programs p LEFT JOIN published_records r USING(team_id)
                WHERE NOT EXISTS (SELECT 1 FROM games g WHERE g.season=$1 AND g.team_id=p.team_id)
                  AND NOT EXISTS (SELECT 1 FROM team_boxes b WHERE b.season=$1 AND b.team_id=p.team_id)''',[year]).fetchall()}


def conference_totals(lab,year):
    """Scoring and possessions in the games of each team's conference record, for teams with one.

    Points and points allowed; games with possessions, their points, points allowed and possessions; games with a pace, and pace.
    Rates use the same definitions as the season figures in build.
    """
    return {tid:tuple(row) for tid,*row in lab.execute(f'''SELECT t.team_id,sum(t.team_score)::INT,sum(allowed)::INT,
            count(*) FILTER(poss>0),sum(t.team_score) FILTER(poss>0)::INT,sum(allowed) FILTER(poss>0)::INT,round(sum(poss) FILTER(poss>0),4),
            count(pace) FILTER(duration BETWEEN 38 AND 70 AND poss>0),round(avg(pace) FILTER(duration BETWEEN 38 AND 70 AND poss>0),6)
        FROM team_context t JOIN schedules s USING(season,game_id) WHERE t.season=? AND t.won IS NOT NULL AND {COUNTS}
        GROUP BY t.team_id ORDER BY t.team_id''',[year]).fetchall()}


def leaders(lab,year):
    """Season totals for every player who appeared for a listed team, one row per team.

    ESPN shows a brief appearance as 0 minutes. Published games played count those, as do our box scores.
    """
    return lab.execute('''SELECT team_id,athlete_id,arg_max(athlete_display_name,game_date),count(DISTINCT game_id),round(sum(minutes))::INT,
            sum(points)::INT,sum(rebounds)::INT,sum(assists)::INT,sum(steals)::INT,sum(blocks)::INT
        FROM appearances JOIN registry USING(season,team_id) WHERE season=? AND conference IS NOT NULL AND did_not_play IS NOT true
        GROUP BY team_id,athlete_id ORDER BY team_id,athlete_id''',[year]).fetchall()


def scouting_logs(lab,year):
    logs={}
    seen=set()
    for tid,pid,gid,*stats in lab.execute('''SELECT team_id,athlete_id,game_id::VARCHAR,
            game_date::VARCHAR,opponent_team_display_name,minutes,points,rebounds,assists,turnovers
            FROM games WHERE season=? ORDER BY game_date DESC NULLS LAST,game_id DESC,team_id,athlete_id''',[year]).fetchall():
        if (tid,pid,gid) in seen:
            raise ValueError(f'Duplicate scouting appearance: {tid}/{pid}/{gid}')
        seen.add((tid,pid,gid))
        logs.setdefault(tid,{}).setdefault(pid,[]).append([gid,*stats])
    return logs


def program_records(lab):
    from college_archive import RESULTS
    records={}
    for tid,season,wins,losses,ap in lab.sql('''SELECT team_id,season,wins,losses,ap_final
            FROM college_standings WHERE team_id IS NOT NULL ORDER BY team_id,season DESC''').fetchall():
        record=records.setdefault(tid,dict(seasons=[],tournament=[],leaders=[]))
        if record['seasons'] and record['seasons'][-1][0]==season:
            raise ValueError(f'Ambiguous standings: {tid} / {season}')
        record['seasons'].append((season,wins,losses,ap))
    bounds=lab.sql("SELECT min(season),max(season) FROM college_results WHERE phase='NCAA'").fetchall()[0]
    for record in records.values():
        record['bounds']=bounds
    for tid,*game in lab.sql(f'''WITH bracket AS (SELECT * FROM ({RESULTS}) WHERE phase='NCAA'), sides AS (
            SELECT season,game,day,team1 slug,team2 opponent,score1 pts,score2 allowed FROM bracket
            UNION ALL SELECT season,game,day,team2,team1,score2,score1 FROM bracket)
            SELECT t.team_id,s.season,s.day::VARCHAR,coalesce(o.school,s.opponent),s.pts,s.allowed
            FROM sides s JOIN college_standings t USING(season,slug)
            LEFT JOIN college_standings o ON o.season=s.season AND o.slug=s.opponent
            WHERE t.team_id IS NOT NULL ORDER BY s.season DESC,s.day DESC NULLS LAST,s.game''').fetchall():
        records[tid]['tournament'].append(game)
    for tid,*leader in lab.sql('''SELECT team_id,season,athlete_id,name,gp,round(ppg,2)
            FROM scouting WHERE gp>=10 AND ppg IS NOT NULL
              AND season<=(SELECT max(season) FROM college_standings)
            QUALIFY rank() OVER(PARTITION BY team_id,season ORDER BY ppg DESC)=1
            ORDER BY season DESC,team_id,athlete_id''').fetchall():
        if tid in records:
            records[tid]['leaders'].append(leader)
    return records


def build(lab, folder):
    year=lab.execute('SELECT max(season) FROM registry').fetchall()[0][0]
    lab.execute('''CREATE TEMP TABLE programs AS SELECT team_id,labels,conference FROM registry
                   WHERE season=? AND conference IS NOT NULL''',[year])
    teams={tid:dict(name=name,conference=conf,history=[],alumni=[],moves=[])
           for tid,name,conf in lab.sql('SELECT * FROM programs ORDER BY labels').fetchall()}
    extra=recent_and_conference(lab,year)
    for tid,played,wins,margin,off,defense,pace,orb,tov,n in lab.execute('''
        WITH totals AS (SELECT t.team_id,count(*) played,sum(won::int) wins,avg(t.team_score-allowed) margin,
          100*sum(t.team_score) FILTER(poss>0)/nullif(sum(poss) FILTER(poss>0),0) off_rtg,
          100*sum(allowed) FILTER(poss>0)/nullif(sum(poss) FILTER(poss>0),0) def_rtg,
          avg(pace) FILTER(duration BETWEEN 38 AND 70 AND poss>0) pace,
          100*sum(b.offensive_rebounds)/nullif(sum(b.offensive_rebounds+o.total_rebounds-o.offensive_rebounds),0) orb,
          100*sum(b.total_turnovers) FILTER(poss>0)/nullif(sum(poss) FILTER(poss>0),0) tov,
          count(*) FILTER(poss>0) n
          FROM team_context t JOIN programs USING(team_id) JOIN team_boxes b USING(season,game_id,team_id)
          JOIN team_boxes o ON o.season=t.season AND o.game_id=t.game_id AND o.team_id=t.opponent_team_id
          WHERE t.season=? GROUP BY t.team_id)
        SELECT team_id,played,wins,margin,off_rtg,def_rtg,pace,orb,tov,n FROM totals''',[year]).fetchall():
        teams[tid]['metrics']=dict(gp=played,wins=wins,margin=margin,off=off,defense=defense,
                                   pace=pace,orb=orb,tov=tov,sample=n,**extra[tid])
    waiting=unplayed(lab,year)
    print('Listed teams without a game:',len(waiting))
    for tid,record in waiting.items():
        teams[tid]['metrics']=record
    # One game per side; ties in scoring use athlete ID as a stable tie-breaker.
    history=lab.sql('''WITH leaders AS (
        SELECT season,game_id,team_id,game_date,opponent_team_display_name,athlete_display_name,points
        FROM games JOIN programs USING(team_id)
        QUALIFY row_number() OVER(PARTITION BY season,game_id,team_id ORDER BY points DESC NULLS LAST,athlete_id)=1)
        SELECT t.team_id,coalesce(b.game_date,l.game_date)::VARCHAR played,
               coalesce(l.opponent_team_display_name,o.labels,'Team #'||t.opponent_team_id),
               t.team_score,t.allowed,l.athlete_display_name,l.points,t.game_id,t.season
        FROM team_context t JOIN programs USING(team_id)
        JOIN team_boxes b USING(season,game_id,team_id)
        LEFT JOIN leaders l USING(season,game_id,team_id)
        LEFT JOIN registry o ON o.season=t.season AND o.team_id=t.opponent_team_id
        WHERE coalesce(b.game_date,l.game_date) IS NOT NULL AND t.team_score IS NOT NULL AND t.allowed IS NOT NULL
        ORDER BY played DESC,t.game_id DESC''').fetchall()
    for tid,*row,game_id,season in history:
        if season==year:
            row.append(str(game_id))
        teams[tid]['history'].append(row)
    for tid,pid in lab.execute('''SELECT DISTINCT c.team_id,c.player_id FROM college_media c
        JOIN programs USING(team_id) JOIN nba_players n USING(player_id) WHERE n.season=? AND c.season<n.season''',[year]).fetchall():
        teams[tid]['alumni'].append(pid)
    for tid,*row in lab.sql('''SELECT a.team_id,a.player_id,b.season,b.school,b.team_id,p.ppg,q.ppg
        FROM college_media a JOIN programs USING(team_id)
        JOIN college_media b ON a.player_id=b.player_id AND a.season+1=b.season AND a.team_id<>b.team_id
        JOIN players p ON a.player_id=p.player_id AND p.season=a.season AND p.level='College'
        JOIN players q ON b.player_id=q.player_id AND q.season=b.season AND q.level='College'
        ORDER BY b.season DESC,q.ppg DESC NULLS LAST,a.player_id''').fetchall():
        teams[tid]['moves'].append(row)
    if lab.sql("SELECT count(*) FROM information_schema.tables WHERE table_name='college_results'").fetchall()[0][0]:
        for tid,record in program_records(lab).items():
            if tid in teams:
                teams[tid]['record']=record
        for tid,day,opponent,score,allowed in lab.sql('''WITH sides AS (
            SELECT season,day,team1 slug,team2 opponent,score1 pts,score2 allowed FROM college_results
            UNION ALL SELECT season,day,team2,team1,score2,score1 FROM college_results)
            SELECT t.team_id,s.day::VARCHAR,coalesce(o.school,s.opponent),s.pts,s.allowed FROM sides s
            JOIN college_standings t USING(season,slug) JOIN programs USING(team_id)
            LEFT JOIN college_standings o ON o.season=s.season AND o.slug=s.opponent
            WHERE s.day IS NOT NULL ORDER BY s.day DESC''').fetchall():
            teams[tid]['history'].append([day,opponent,score,allowed,None,None])
    for tid,logs in scouting_logs(lab,year).items():
        if tid in teams:
            teams[tid]['logs']=logs
    college_game_boxes.attach(lab,year,teams)
    for tid,team in teams.items():
        if 'metrics' not in team or not team['history'] and tid not in waiting:
            raise ValueError(f'Missing program data: {tid}')
        team['alumni'].sort()
        payload=json.dumps(team,ensure_ascii=False,allow_nan=False,separators=(',',':')).replace('<',r'\u003c')
        (folder/f'program-{tid}.js').write_text(f'window.programs[{tid}]={payload};\n',encoding='utf8')
    return {'year':year,'schools':[(i,t['name']) for i,t in teams.items()],'field':field_rates(lab,year),
            'peers':{i:peer_metrics(t['metrics']) for i,t in teams.items()},
            'confGames':{i:row for i,row in conference_totals(lab,year).items() if i in teams},
            'clubs':lab.sql('SELECT team,name,min(season),max(season) FROM nba_teams WHERE season>=1997 GROUP BY team,name ORDER BY 1,3').fetchall(),
            'conferences':{c:[i for i,t in teams.items() if t['conference']==c] for c in sorted({t['conference'] for t in teams.values()})}}
