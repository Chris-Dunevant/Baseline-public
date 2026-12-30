"""Build a provisional 2026–27 overlay without changing the longitudinal inputs."""
from collections import Counter
from contextlib import closing
from datetime import date, datetime, timedelta
import hashlib
import json
import re
import sqlite3
import tempfile
import unicodedata
from zoneinfo import ZoneInfo
import duckdb
import dev
import history
import nba_lab
import pipeline

SEASON = 2027
RAW = dev.LOCAL.parent/'raw'/str(SEASON)
DB = dev.LOCAL.parent/'current.sqlite'
PINS = dev.ROOT/'current.json'
FEEDS = {'cbb':'mens-college-basketball','nba':'nba'}
CODES = {'NY':'NYK','SA':'SAS','GS':'GSW','UTAH':'UTA','WSH':'WAS','NO':'NOP'}


def release_database(release):
    """Choose the source by release identity, never by leftover season files."""
    year, active, completed = release['year'], release['active'], release['completed']
    if release['schema'] != 2 or release['transferOrigin'] >= completed:
        raise ValueError('Invalid release schema or transfer follow-up')
    if active is None and year == completed:
        return dev.LOCAL
    if active == year == SEASON and active == completed + 1:
        return DB
    raise ValueError('Release does not match the reviewed season')


def fold(name):
    return re.sub('[^a-z0-9]','',unicodedata.normalize('NFD',name.lower().replace('đ','d')))


def plain_name(name):
    """A name without punctuation, accents or a suffix."""
    return fold(re.sub(r'[\s,]+(jr|sr|ii|iii|iv|v)\.?\s*$','',name,flags=re.I))


def boards(league):
    """Supplement days, read from the scoreboard URLs in the reviewed manifest."""
    days={}
    for name,(url,_) in json.loads(PINS.read_text()).items():
        match=re.search(rf'/{FEEDS[league]}/scoreboard\?dates=(\d{{8}})(?:&|$)',url)
        if match:
            day=date.fromisoformat(match[1]).isoformat()
            if day in days:
                raise ValueError('Repeated scoreboard day: '+name)
            days[day]=name
    return sorted(days.items())


def check_days(league,end):
    """Every day after the bulk feed needs a scoreboard, including days without games."""
    days=[day for day,_ in boards(league)]
    if days!=[(date.fromisoformat(end)+timedelta(i)).isoformat() for i in range(1,len(days)+1)]:
        raise ValueError(f'Review {league} supplement dates: bulk ends {end}, scoreboards {days}')


def in_scope(league,event):
    """Whether a game belongs in this build: every college final, but only regular-season NBA games."""
    season=event.get('season') or {}
    if season.get('year')!=SEASON or season.get('type') not in ((2,3) if league=='cbb' else (2,3,5)):  # 5 is the play-in.
        raise ValueError(f"Review {league} season or phase: {event['id']} / {season}")
    if league=='cbb':
        return True
    notes=event['competitions'][0].get('notes',[])
    return season['type']==2 and not any(re.search(r'\bplay[- ]in\b|\bplayoffs?\b',n.get('headline',''),re.I) for n in notes)


def finals(league):
    days=boards(league)
    for day,name in days:
        for event in json.loads((RAW/name).read_bytes())['events']:
            # Late western tips belong to the previous Eastern game day.
            local=datetime.fromisoformat(event['date']).astimezone(ZoneInfo('America/New_York'))-timedelta(hours=6)
            if local.date().isoformat()!=day:
                raise ValueError(f'Scoreboard lists a different day: {name} / {event["id"]}')
            state=event['status']['type']
            if state['name']=='STATUS_FINAL':
                for side in final(league,event):
                    yield day,*side
            elif state['state']!='post' and day!=days[-1][0] and in_scope(league,event):
                raise ValueError(f'Unfinished game on an earlier day: {name} / {event["id"]}')


def final(league,event):
    """Both sides of one completed game from its saved summary."""
    if not in_scope(league,event):
        return
    game=event['id']
    detail=json.loads((RAW/f'{league}-{game}.json').read_bytes())
    comp=detail['header']['competitions'][0]
    if comp['id']!=game or not comp['status']['type']['completed']:
        raise ValueError(game)
    box=detail['boxscore']
    for side,other in (comp['competitors'],comp['competitors'][::-1]):
        def section(key):
            return next(x for x in box[key] if x['team']['id']==side['id'])
        group=section('players')['statistics'][0]
        logs=[]
        for row in group['athletes']:
            if row['didNotPlay'] or not row['stats']:
                continue
            s=dict(zip(group['labels'],row['stats'],strict=True))
            shots=[int(v) for k in ('FG','3PT','FT') for v in s[k].split('-')]
            stats=[int(s[k]) for k in ('PTS','REB','AST','STL','BLK','TO')]+shots
            logs.append((row['athlete'],row['starter'],None if s['MIN']=='-' else int(s['MIN']),stats,int(s['+/-']) if '+/-' in s else None,
                         [int(s[k]) if k in s else None for k in ('OREB','DREB','PF')]))
        team=section('teams')
        if league=='cbb':
            notes=event['competitions'][0].get('notes',[])
            team['notes_headline']=next((n['headline'] for n in notes if n.get('headline')),None)
            team['season_type']=event['season']['type']
        yield game,side,other,team,logs


def college(lab):
    for table in ('player_box','team_box'):
        lab.execute(f'CREATE TEMP TABLE {table} AS SELECT * FROM read_parquet(?)',[str(RAW/f'mbb-{table}.parquet')])
        invalid=lab.execute(f'SELECT game_id,season_type FROM {table} WHERE (season_type IN (2,3)) IS NOT TRUE LIMIT 1').fetchone()
        if invalid:
            raise ValueError(f'Unknown college phase in {table}: {invalid}')
        check_days('cbb',lab.execute(f'SELECT max(game_date) FROM {table}').fetchone()[0].isoformat())
    lab.execute('ALTER TABLE team_box ADD COLUMN notes_headline VARCHAR')
    for day,game,side,other,team,logs in finals('cbb'):
        common=(game,SEASON,team['season_type'],day,side['id'],other['id'])
        s={v['name']:v['displayValue'] for v in team['statistics']}
        fg=s.get('fieldGoalsMade-fieldGoalsAttempted','-').split('-')
        ft=s.get('freeThrowsMade-freeThrowsAttempted','-').split('-')
        lab.execute('''INSERT INTO team_box(game_id,season,season_type,game_date,team_id,opponent_team_id,notes_headline,team_score,
          field_goals_made,field_goals_attempted,free_throws_attempted,total_turnovers,offensive_rebounds,total_rebounds)
          VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',common+(team['notes_headline'],side['score'],fg[0] or None,fg[1] or None,ft[1] or None,s.get('totalTurnovers'),s.get('offensiveRebounds'),s.get('totalRebounds')))
        t=team['team']
        for a,starter,minutes,stats,*_ in logs:
            if not a.get('id'): continue
            lab.execute('''INSERT INTO player_box(game_id,season,season_type,game_date,team_id,opponent_team_id,
             athlete_id,athlete_display_name,athlete_jersey,athlete_position_abbreviation,team_location,team_display_name,
             opponent_team_display_name,home_away,starter,did_not_play,minutes,points,rebounds,assists,steals,blocks,turnovers,
             field_goals_made,field_goals_attempted,three_point_field_goals_made,three_point_field_goals_attempted,
             free_throws_made,free_throws_attempted) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
             common+(a['id'],a['displayName'],a.get('jersey'),a.get('position',{}).get('abbreviation'),t['location'],t['displayName'],
             other['team']['displayName'],side['homeAway'],starter,False,minutes,*stats))
    for table in ('player_box','team_box'):
        lab.execute(f'COPY {table} TO ? (FORMAT PARQUET)',[str(RAW/f'final-{table}.parquet')])


def add_headlines(lab):
    """Event names for supplement games the bulk schedule lacks, so NCAA games are recognized."""
    lab.execute('''MERGE INTO schedules s USING (SELECT DISTINCT season,game_id,notes_headline FROM read_parquet(?)
        WHERE notes_headline IS NOT NULL) h ON s.season=h.season AND s.game_id=h.game_id
        WHEN MATCHED AND coalesce(s.notes_headline,'')='' THEN UPDATE SET notes_headline=h.notes_headline
        WHEN NOT MATCHED THEN INSERT (season,game_id,notes_headline) VALUES(h.season,h.game_id,h.notes_headline)''',
        [str(RAW/'final-team_box.parquet')])


def completed_games(db):
    """Game logs of the completed seasons, from the same pinned files the site build reads."""
    logs=duckdb.connect()
    paths=[str(history.cached(f'box{y}.parquet',history.BOX.format(y),digest)) for y,digest in db.execute('SELECT season,digest FROM box_file')]
    logs.execute('''CREATE TABLE games AS SELECT season,game_date,team_id,athlete_id,athlete_display_name
        FROM read_parquet(?,union_by_name=true) WHERE minutes>0 AND athlete_id IS NOT NULL''',[paths])
    return logs


def earlier_careers(db,logs,names,stored):
    """Find the earlier career of each ESPN number in names. Returns the joins, and why each other number stays apart.
    db holds completed seasons only. stored lists careers a stored link already gives this season."""
    def table(name,columns,rows):
        logs.execute(f"CREATE TEMP TABLE {name} AS SELECT "+','.join(f'unnest(?::{kind}[]) AS {c}' for c,kind in columns.items()),
            [list(values) for values in zip(*rows)])
    table('players',dict(player_id='BIGINT',name='VARCHAR'),db.execute('SELECT player_id,name FROM player JOIN (SELECT DISTINCT player_id FROM college) USING(player_id)'))
    table('college_media',dict(player_id='BIGINT',season='BIGINT',team_id='BIGINT'),db.execute('SELECT player_id,season,team_id FROM v_college_media'))
    owners={}
    for pid,athlete,season in logs.execute((dev.ROOT/'sql/espn_ids.sql').read_text(encoding='utf8')).fetchall():
        owners.setdefault(athlete,[]).append((pid,season))
    seen={i for i, in logs.execute('SELECT DISTINCT athlete_id FROM games').fetchall()}
    mixed={i for i, in logs.execute('SELECT DISTINCT athlete_id FROM (SELECT athlete_id FROM games GROUP BY athlete_id,game_date HAVING count(DISTINCT team_id)>1)').fetchall()}
    # A career's own name, and any spelling ESPN gave its number at its schools.
    spellings={}
    for pid,athlete,name in logs.execute('''SELECT DISTINCT player_id,athlete_id,athlete_display_name FROM games JOIN college_media USING(season,team_id)
            WHERE list_contains(?::BIGINT[],athlete_id)''',[list(names)]).fetchall():
        spellings.setdefault((pid,athlete),set()).add(name)
    joined,apart={},{}
    for athlete,name in names.items():
        found=owners.get(athlete)
        if not found:
            apart[athlete]='no verified match' if athlete in seen else 'no earlier games'
            continue
        pid,shared=found[0]
        seasons=[y for y, in db.execute('SELECT season FROM college WHERE player_id=?',(pid,))]
        known={db.execute('SELECT name FROM player WHERE player_id=?',(pid,)).fetchone()[0],*spellings[pid,athlete]}
        reason='number belongs to two careers' if shared or len(found)>1 else \
            'two schools on one date' if athlete in mixed else \
            'more than two seasons ago' if SEASON-max(seasons)>2 else \
            'more than six seasons' if len(seasons)+1>6 else \
            'different name' if plain_name(name) not in map(plain_name,known) else \
            'career already has this season' if pid in stored else None
        if reason: apart[athlete]=reason
        else: joined[athlete]=pid
    twice={pid for pid,n in Counter(joined.values()).items() if n>1}
    for athlete in [a for a,pid in joined.items() if pid in twice]:
        del joined[athlete]
        apart[athlete]='career already has this season'
    return joined,apart


def college_seasons(db,lab,source):
    lab.read_parquet(str(RAW/'mbb-standings.parquet')).create_view('affiliations')
    schools=dict(db.execute('SELECT team_id,school FROM college_identity'))
    for tid,label,school in lab.sql('SELECT DISTINCT team_id,team_display_name,team_location FROM affiliations').fetchall():
        if not schools.get(tid):
            db.execute('''INSERT INTO college_identity VALUES(?,?,?) ON CONFLICT(team_id)
                DO UPDATE SET school=excluded.school,labels=excluded.labels''',(tid,school,label))
            schools[tid]=school
    prior={(i,fold(n)):pid for i,n,pid in db.execute('''SELECT athlete,name,player_id FROM box_season
        WHERE season=2026 GROUP BY athlete HAVING count(*)=1 AND player_id IS NOT NULL''')}
    rows=lab.sql('''SELECT athlete_id,mode(athlete_display_name ORDER BY athlete_display_name),team_id,count(*),
        avg(points),avg(rebounds),avg(assists),avg(steals),avg(blocks),sum(free_throws_made),sum(free_throws_attempted),
        sum(field_goals_made-three_point_field_goals_made),sum(field_goals_attempted-three_point_field_goals_attempted),
        sum(three_point_field_goals_made),sum(three_point_field_goals_attempted) FROM player_box
        WHERE minutes>0 AND athlete_id IS NOT NULL AND team_id IN (SELECT team_id FROM affiliations)
        GROUP BY athlete_id,team_id ORDER BY athlete_id''').fetchall()
    linked={athlete:prior[athlete,fold(name)] for athlete,name,*_ in rows if (athlete,fold(name)) in prior}
    with completed_games(db) as logs:
        joined,apart=earlier_careers(db,logs,{athlete:name for athlete,name,*_ in rows if athlete not in linked},set(linked.values()))
    print('College careers continued by stored link:',len(linked),'| by game logs:',len(joined),'| started this season:',dict(Counter(apart.values()).most_common()))
    linked|=joined
    # A career keeps the name of its finished seasons. This season shows the name he plays under now.
    earlier=dict(db.execute('SELECT player_id,name FROM player'))
    db.execute('CREATE TABLE current_name(player_id INTEGER PRIMARY KEY,name TEXT NOT NULL)')
    db.executemany('INSERT INTO current_name VALUES(?,?)',[(linked[athlete],name) for athlete,name,*_ in rows
        if athlete in linked and plain_name(name)!=plain_name(earlier[linked[athlete]])])
    for athlete,name,tid,*stats in rows:
        pid=linked.get(athlete)
        if not pid:
            pid=20000000+athlete
            db.execute('INSERT INTO player VALUES(?,?)',(pid,name))
        db.execute('INSERT INTO college VALUES(?,2027,?,NULL,NULL,?,?,?,?,?,?,?,?,?,?,?,?,?)',(pid,schools[tid],*stats,source))


def regular_games(rows, key):
    """Validate the phase before dropping non-regular NBA games from the overlay."""
    phase = 'season_type' if key == 'player_game_logs' else 'season_type_id'
    if phase == 'season_type':
        valid = """(left(game_id,3),season_type) IN (('002','regular-season'),('004','playoffs'),
                   ('005','play-in'),('006','nba-cup'))"""
    else:
        valid = "season_type_id IN ('2','4','5','6') AND left(game_id,3)='00'||season_type_id"
    invalid = rows.filter(f'({valid}) IS NOT TRUE').project('game_id,'+phase).limit(1).fetchall()
    if invalid:
        raise ValueError(f'Unknown or conflicting NBA phase in {key}: {invalid}')
    return rows.filter("left(game_id,3)='002'")


def nba(db,lab,files,source):
    for name,(url,digest) in files.items():
        if not name.endswith('.parquet') or name.startswith('mbb-'): continue
        key=name.removeprefix('nba-stats-').removesuffix('.parquet').replace('-','_')
        rows=lab.read_parquet(str(RAW/name))
        if key in ('player_game_logs','player_boxscores','shots'):
            rows=regular_games(rows,key)
        elif key!='nba_team_box':
            rows=rows.filter("season_type='Regular Season' AND per_mode='Totals'")
        rows.create_view(key)
        db.execute('INSERT INTO nba_file VALUES(2027,?,?,?)',(key,url,digest))
    lab.execute('CREATE TEMP TABLE eligible AS SELECT season,player_id AS nba_id FROM player_bio')
    end=str(lab.execute('SELECT max(game_date) FROM player_game_logs').fetchall()[0][0])
    check_days('nba',end)
    identities=dict(db.execute('SELECT nba_id,player_id FROM nba_identity'))
    roster={}
    for i,name,team,count,*stats in lab.sql('''SELECT b.player_id,b.player_name,b.team_abbreviation,a.team_count,
        b.gp,b.min,b.pts,b.reb,b.ast,b.stl,b.blk,b.tov,b.fgm,b.fga,b.fg3_m,b.fg3_a,b.ftm,b.fta
        FROM player_stats_base b JOIN player_stats_advanced a USING(player_id,team_id,gp,season,league_id,season_type,per_mode)
        WHERE b.season_type='Regular Season' AND b.per_mode='Totals' AND b.league_id='00' ''').fetchall():
        if i not in identities:
            identities[i]=30000000+i
            db.execute('INSERT INTO player VALUES(?,?)',(identities[i],name))
            db.execute('INSERT INTO nba_identity VALUES(?,?,?)',(i,identities[i],'NBA source ID only'))
        roster[team,fold(name)]=i
        db.execute('INSERT INTO nba VALUES(?,2027,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(identities[i],team,count,*stats,source))
    db.executemany('INSERT INTO nba_advanced VALUES(2027,?,?,?,?,?,?,?,?,?)',lab.sql('''SELECT player_id,
       off_rating,def_rating,net_rating,pace,poss,ast_pct*100,reb_pct*100,usg_pct*100 FROM player_stats_advanced
       WHERE season_type='Regular Season' AND per_mode='Totals' AND league_id='00' ''').fetchall())
    db.executemany('INSERT INTO nba_team VALUES(2027,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',lab.sql('''SELECT
       team_abbreviation,b.team_name,b.gp,b.w,b.pts,b.reb,b.ast,b.stl,b.blk,b.tov,b.fgm,b.fga,b.fg3_m,b.fg3_a,b.ftm,b.fta,
       a.off_rating,a.def_rating,a.net_rating,a.pace,a.poss,a.ast_pct*100,a.reb_pct*100 FROM team_stats_base b
       JOIN team_stats_advanced a USING(team_id,gp,w,season,season_type,league_id,per_mode)
       JOIN (SELECT DISTINCT team_id,team_abbreviation FROM player_stats_base) USING(team_id)
       WHERE b.season_type='Regular Season' AND b.per_mode='Totals' AND b.league_id='00' ''').fetchall())
    # The 2027 log release is at player grain, while CONTEXT expects one row per side.
    lab.execute('''CREATE TEMP TABLE sides AS SELECT season,game_id,team_id,team_abbreviation,game_date,
        season_type,wl,sum(pts) pts FROM player_game_logs GROUP BY ALL''')
    lab.execute('CREATE OR REPLACE TEMP VIEW player_game_logs AS SELECT * FROM sides')
    # Earlier seasons hold the 2,000 most-used groups per size; the source no longer applies that limit.
    lab.execute('''CREATE TEMP TABLE most_used AS SELECT * FROM lineups_advanced
        QUALIFY row_number() OVER (PARTITION BY group_quantity ORDER BY min DESC,poss DESC,team_id,group_id)<=2000''')
    lab.execute('CREATE OR REPLACE TEMP VIEW lineups_advanced AS SELECT * FROM most_used')
    for table,sql in nba_lab.CONTEXT.items():
        cur=lab.execute(sql)
        db.executemany('INSERT INTO '+table+' VALUES('+','.join('?' for _ in cur.description)+')',cur.fetchall())
    # Reviewed aliases: Portis Jr.; Jones made his first 2026–27 appearance after the bulk snapshot.
    aliases={('MIA','3064482'):1626171,('MIL','4697268'):1642880}
    def code(side):
        key=side['team']['abbreviation']
        return CODES.get(key,key)
    supplement=list(finals('nba'))
    def identity(club,a):
        return aliases.get((club,a['id'])) or roster.get((club,fold(a['displayName'])))
    unknown=[f"{code(side)} {a['id']} {a['displayName']}" for _,_,side,_,_,logs in supplement for a,*_ in logs if not identity(code(side),a)]
    if unknown:
        raise ValueError('Review NBA players missing from the bulk roster: '+', '.join(sorted(set(unknown))))
    # Season totals are published before game logs, so they may already include a supplement day.
    ahead=db.execute('SELECT (SELECT sum(games) FROM nba_team WHERE season=2027)-(SELECT count(*) FROM nba_game WHERE season=2027)').fetchone()[0]
    counted=[day for day,*_ in supplement[:max(ahead,0)]]
    extras={}
    for day,game,side,other,team,logs in supplement:
        club=code(side)
        five=sum(row[1] for row in logs)==5
        score,allowed=int(side['score']),int(other['score'])
        db.execute("INSERT INTO nba_game VALUES(?,?,?,?,?,?,?,?)",(SEASON,game,club,day,code(other),side['homeAway']=='home',score,allowed))
        if sum(row[3][0] for row in logs)!=score: raise ValueError(game)
        for a,starter,minutes,stats,pm,more in logs:
            i=identity(club,a)
            extras[f'{game}:{club}:{i}']=[*more,starter if five else None]
            db.execute('INSERT INTO nba_appearance VALUES(2027,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(game,club,i,minutes*60,*stats,pm))
            if day in counted: continue
            db.execute('''INSERT INTO nba VALUES(?,2027,?,1,1,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
              ON CONFLICT(player_id,season) DO UPDATE SET games=games+1,minutes=minutes+excluded.minutes,
              points=points+excluded.points,rebounds=rebounds+excluded.rebounds,assists=assists+excluded.assists,
              steals=steals+excluded.steals,blocks=blocks+excluded.blocks,turnovers=turnovers+excluded.turnovers,
              fgm=fgm+excluded.fgm,fga=fga+excluded.fga,three_pm=three_pm+excluded.three_pm,
              three_pa=three_pa+excluded.three_pa,ftm=ftm+excluded.ftm,fta=fta+excluded.fta''',(identities[i],club,minutes,*stats,source))
        if day in counted: continue
        s={v['name']:v['displayValue'] for v in team['statistics']}
        shots=[int(v) for k in ('fieldGoalsMade-fieldGoalsAttempted','threePointFieldGoalsMade-threePointFieldGoalsAttempted','freeThrowsMade-freeThrowsAttempted') for v in s[k].split('-')]
        db.execute('''UPDATE nba_team SET games=games+1,wins=wins+?,points=points+?,rebounds=rebounds+?,assists=assists+?,
            steals=steals+?,blocks=blocks+?,turnovers=turnovers+?,fgm=fgm+?,fga=fga+?,three_pm=three_pm+?,three_pa=three_pa+?,
            ftm=ftm+?,fta=fta+? WHERE season=2027 AND team=?''',(score>allowed,score,s['totalRebounds'],s['assists'],s['steals'],s['blocks'],s['totalTurnovers'],*shots,club))
    (RAW/'final-nba_extras.json').write_text(json.dumps(extras))
    # The bulk files are published separately, so one can lag behind another.
    if db.execute('''SELECT 1 FROM nba_team t LEFT JOIN (SELECT team,count(*) n,sum(points) pts FROM nba_game
          WHERE season=2027 GROUP BY team) g USING(team) WHERE t.season=2027 AND (t.games IS NOT g.n OR t.points IS NOT g.pts)''').fetchone():
        raise ValueError('Team schedule does not match totals')
    days=[day for day,*_ in supplement]
    return dict(ratingsThrough=max([end,*counted]),contextThrough=end,roundedDay=' to '.join(dict.fromkeys((days[0],days[-1]))) if days else None)


def media(db):
    """Add reviewed artwork. Returns NBA IDs whose photo waits for a first season row, which also names the club."""
    waiting=[]
    for key,(url,digest) in json.loads((dev.ROOT/'media/2027/index.json').read_text()).items():
        kind,code=key.split('-')
        path='media/2027/'+key+'.webp'
        if kind=='college':
            db.execute('INSERT INTO college_logo VALUES(2027,?,?,?,?,?,?)',(code,'ESPN 2026–27',url,'https://www.espn.com/mens-college-basketball/standings',path,digest))
        else:
            i=int(code) if kind=='face' else 0
            row=db.execute('SELECT reported_team FROM nba JOIN nba_identity USING(player_id) WHERE season=2027 AND nba_id=?',(i,)).fetchone() if i else (code,)
            if not row:
                waiting.append(i)
                continue
            club=row[0]
            db.execute('INSERT INTO nba_media VALUES(2027,?,?,?,?,?)',(club,i,path,url,digest))
    return waiting


def build():
    # The inserts, identity exceptions and artwork below are source-specific.
    if SEASON != 2027:
        raise ValueError('Only the reviewed 2026–27 overlay is supported')
    with closing(dev.readonly(dev.LOCAL)) as archive:
        for table in ('nba', 'college', 'box_file'):
            if archive.execute(f'SELECT max(season) FROM {table}').fetchone()[0] != SEASON - 1:
                raise ValueError('Completed archive does not precede the reviewed overlay: ' + table)
    files=json.loads(PINS.read_text())
    for name,(_,digest) in files.items():
        if hashlib.sha256((RAW/name).read_bytes()).hexdigest()!=digest:
            raise ValueError('Snapshot changed: '+name)
    with tempfile.TemporaryDirectory(dir=DB.parent) as tmp:
        path=DB.parent/tmp/DB.name
        with closing(dev.readonly(dev.LOCAL)) as old,closing(sqlite3.connect(path)) as db,duckdb.connect() as lab:
            old.backup(db)
            pipeline.migrate(path)  # Until the archive is migrated, only this copy is.
            db.execute('PRAGMA foreign_keys=ON')
            db.execute('CREATE TABLE current_inputs(filename TEXT PRIMARY KEY,url TEXT,digest TEXT)')
            db.executemany('INSERT INTO current_inputs VALUES(?,?,?)',[(k,*v) for k,v in files.items()])
            def source(name):
                return db.execute('INSERT INTO source(title,url) VALUES(?,?)',('2026–27 provisional: hoopR + ESPN finals; see current_inputs',files[name][0])).lastrowid
            college(lab)
            college_seasons(db,lab,source('mbb-player_box.parquet'))
            cutoffs=nba(db,lab,files,source('nba-stats-player_stats_base.parquet'))
            waiting=media(db)
            print('NBA photos without a season row:',len(waiting))
            (RAW/'final-waiting_photos.json').write_text(json.dumps(waiting))
            import backfill
            if (backfill.ROOT/'elo.csv').exists():
                import college_archive
                backfill.check_inputs(db)
                backfill.nba(db,lab)
                college_archive.build(db,lab)
            db.commit()
            if db.execute('PRAGMA foreign_key_check').fetchone(): raise ValueError('Broken reference')
            for t in ('nba','nba_game','nba_appearance','college','college_logo'):
                print(t,db.execute('SELECT count(*) FROM '+t+' WHERE season=2027').fetchone()[0])
        path.replace(DB)
    return cutoffs


if __name__=='__main__': build()
