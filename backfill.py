"""Pinned archive extension for the working snapshot, not the release or cohort DB."""
import csv
from collections import defaultdict
from datetime import datetime
import hashlib
import json
import re
import unicodedata
import dev

ROOT=dev.LOCAL.parent/'raw/legacy'
MANIFEST=dev.ROOT/'legacy.json'


def check_inputs(db):
    db.execute('CREATE TABLE history_inputs(filename TEXT PRIMARY KEY,url TEXT,digest TEXT)')
    pins=json.loads(MANIFEST.read_text())
    for pattern in ('*.htm','unc????.html','cbb*.parquet'):
        unreviewed={f.name for f in ROOT.glob(pattern) if f.name[:2].isdigit() or not pattern.endswith('.htm')}-pins.keys()
        if unreviewed:raise ValueError('Unreviewed historical inputs: '+str(unreviewed))
    for file,(url,digest) in pins.items():
        with (ROOT/file).open('rb') as stream:
            if hashlib.file_digest(stream,'sha256').hexdigest()!=digest:
                raise ValueError('Historical input changed: '+file)
        db.execute('INSERT INTO history_inputs VALUES(?,?,?)',(file,url,digest))


def rows(file):
    with (ROOT/file).open(newline='',encoding='utf-8-sig') as stream:
        yield from csv.DictReader(stream)


def fold(name):
    return re.sub('[^a-z0-9]','',unicodedata.normalize('NFD',name.casefold().replace('đ','d')))


def number(s):
    return None if s in (None,'','NA','—','-') else float(s) if '.' in s else int(s)


def basestats(row):
    return [number(row[k]) for k in 'pts trb ast stl blk tov fg fga x3p x3pa ft fta'.split()]


def nba(db,lab):
    url='https://www.kaggle.com/datasets/sumitrodatta/nba-aba-baa-stats'
    source=db.execute('INSERT INTO source(title,url) VALUES(?,?)',('Historical NBA regular-season totals · Sumitro Datta',url)).lastrowid
    team_codes={}
    summaries={(r['season'],r['abbreviation']):r for r in rows('Team Summaries.csv') if r['lg']=='NBA'}
    for r in rows('Team Totals.csv'):
        y,code=int(r['season']),r['abbreviation']
        if r['lg']!='NBA' or not 1950<=y<=1996 or r['g']=='NA' or r['team']=='League Average': continue
        s=summaries[r['season'],code]
        team_codes[y,r['team']]=code
        rates=[number(s[k]) for k in ('o_rtg','d_rtg','n_rtg','pace')]
        db.execute('INSERT INTO nba_team VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,NULL,NULL,NULL)',
                   (y,code,r['team'],int(r['g']),int(s['w']),*basestats(r),*rates))
    games={}
    for r in rows('elo.csv'):
        y=int(r['year_id'])
        if not 1950<=y<=1996 or r['lg_id']!='NBA' or r['is_playoffs']!='0':continue
        date=datetime.strptime(r['date_game'],'%m/%d/%Y').date().isoformat()
        code=r['team_id'];opp=r['opp_id']
        db.execute('INSERT INTO nba_game VALUES(?,?,?,?,?,?,?,?)',(y,r['game_id'],code,date,opp,int(r['game_location']=='H' or (r['game_location']=='N' and r['game_id'].endswith(code))),r['pts'],r['opp_pts']))
        games[date,code,opp,int(r['pts']),int(r['opp_pts'])]=r['game_id']
    # Never force a disputed score to match. Keep both values when the date and teams uniquely identify the game.
    db.execute('CREATE TABLE historical_score_review(game_id TEXT,team TEXT,season INTEGER,archive_score INTEGER,box_score INTEGER,PRIMARY KEY(game_id,team))')
    pair=defaultdict(list)
    for (day,team,opp,pts,allowed),gid in games.items():pair[day,team,opp].append((gid,pts))
    sides=[]
    for gid,day,city,name,oc,oname,pts,allowed,home in lab.sql(f'''SELECT gameId,left(gameDateTimeEst,10),teamCity,teamName,
          opponentTeamCity,opponentTeamName,teamScore,opponentScore,home FROM '{ROOT}/TeamStatistics.parquet' ''').fetchall():
        y=int(day[:4])+int(day[5:7]>'06')
        def code(c,n):return team_codes.get((y,(c+' '+n).replace('Ft. Wayne Zollner','Fort Wayne')))
        team,opp=code(city,name),code(oc,oname)
        match=games.get((day,team,opp,int(pts),int(allowed)))
        if not match and len(pair[day,team,opp])==1:
            match,original=pair[day,team,opp][0]
            db.execute('INSERT INTO historical_score_review VALUES(?,?,?,?,?)',(match,team,y,original,pts))
        if match:sides.append((gid,int(home),y,team,match))
    lab.execute('CREATE TEMP TABLE matched(gid VARCHAR,home INTEGER,y INTEGER,team VARCHAR,game VARCHAR,PRIMARY KEY(gid,home))')
    with (ROOT/'matched.csv').open('w',newline='') as out:csv.writer(out).writerows(sides)
    lab.execute('COPY matched FROM ? (FORMAT CSV,HEADER FALSE)',[str(ROOT/'matched.csv')])
    lab.execute(f'''CREATE TEMP TABLE legacy_logs AS SELECT m.y,m.game,m.team,personId::INT AS person,
        concat_ws(' ',firstName,lastName) AS full_name,round(numMinutes::DOUBLE*60)::INT AS seconds,
        points::INT AS pts,reboundsTotal::INT AS reb,assists::INT AS ast,steals::INT AS stl,blocks::INT AS blk,
        turnovers::INT AS tov,fieldGoalsMade::INT AS fg,fieldGoalsAttempted::INT AS fga,
        threePointersMade::INT AS threes,threePointersAttempted::INT AS attempts,freeThrowsMade::INT AS ft,freeThrowsAttempted::INT AS fta
        FROM '{ROOT}/PlayerStatistics.parquet' p JOIN matched m ON m.gid=p.gameId AND m.home=p.home::INT''')
    # Reuse an existing NBA identity only on unique name + GP + PTS evidence in an overlapping season.
    existing=defaultdict(set)
    for y,i,name,g,pts in db.execute('SELECT season,nba_id,name,games,points FROM v_nba_players WHERE season BETWEEN 1997 AND 2010'):
        existing[y,fold(name),g,pts].add(i)
    by_name=defaultdict(set)
    for y,team,name,i in lab.sql('SELECT DISTINCT y,team,full_name,person FROM legacy_logs').fetchall():
        by_name[y,team,fold(name)].add(i)
    # Birthdate + surname + same team-season can resolve nicknames (e.g. Nate / Tiny Archibald).
    births={r['player_id']:r['birth_date'] for r in rows('Player Career Info.csv') if r['birth_date']}
    profiles={int(r['personId']):(r['birthDate'],fold(r['lastName'])) for r in rows('Players.csv') if r['birthDate']}
    by_birth=defaultdict(set)
    for y,team,i in lab.sql('SELECT DISTINCT y,team,person FROM legacy_logs').fetchall():
        if i in profiles:
            dob,last=profiles[i]
            by_birth[y,team,dob,last].add(i)
    people=defaultdict(list);candidates=defaultdict(set)
    for r in rows('Player Totals.csv'):
        y=int(r['season']);ref=r['player_id'];name=fold(r['player'])
        if r['lg']!='NBA' or not 1950<=y<=2010:continue
        if y>=1997:
            candidates[ref].update(existing.get((y,name,number(r['g']),number(r['pts'])),()))
        else:
            people[y,ref].append(r)
            candidates[ref].update(by_name.get((y,r['team'],name),()))
            if ref in births:
                candidates[ref].update(by_birth.get((y,r['team'],births[ref],fold(r['player'].split()[-1])),()))
    reverse=defaultdict(set)
    for ref,ids in candidates.items():
        for i in ids:reverse[i].add(ref)
    known=dict(db.execute('SELECT nba_id,player_id FROM nba_identity'))
    db.execute('CREATE TABLE historical_nba_ids(ref TEXT PRIMARY KEY,nba_id INTEGER UNIQUE,provider_id INTEGER)')
    db.execute('CREATE TABLE historical_stints(season INTEGER,ref TEXT,team TEXT,games INTEGER,minutes REAL,points INTEGER,rebounds INTEGER,assists INTEGER)')
    indexed={};bridge=[]
    for (y,ref),records in sorted(people.items()):
        aggregate=[r for r in records if re.fullmatch(r'\dTM',r['team'])]
        stints=[r for r in records if r not in aggregate]
        if len(aggregate)>1 or (not aggregate and len(records)!=1):raise ValueError((y,ref))
        r=aggregate[0] if aggregate else records[0]
        if ref not in indexed:
            ids=candidates[ref];provider=next(iter(ids)) if len(ids)==1 else None
            if provider and len(reverse[provider])!=1:provider=None
            i=provider or -(100000+len(indexed))
            if i not in known:
                known[i]=70000000+len(indexed)
                db.execute('INSERT INTO player VALUES(?,?)',(known[i],r['player']))
                db.execute('INSERT INTO nba_identity VALUES(?,?,?)',(i,known[i],'Historical provider: '+ref))
            indexed[ref]=i
            db.execute('INSERT INTO historical_nba_ids VALUES(?,?,?)',(ref,i,provider))
        i=indexed[ref];pid=known[i]
        for stint in stints:
            db.execute('INSERT INTO historical_stints VALUES(?,?,?,?,?,?,?,?)',(y,ref,stint['team'],*[number(stint[k]) for k in ('g','mp','pts','trb','ast')]))
            if i>0:bridge.append((y,stint['team'],i))
        team=stints[-1]['team']
        db.execute('INSERT INTO nba VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(pid,y,team,len(stints),number(r['g']),number(r['mp']),*basestats(r),source))
        db.execute('INSERT INTO nba_profile(season,nba_id,age) VALUES(?,?,?)',(y,i,number(r['age'])))
    lab.execute('CREATE TEMP TABLE bridge(y INTEGER,team VARCHAR,person INTEGER,PRIMARY KEY(y,team,person))')
    lab.executemany('INSERT INTO bridge VALUES(?,?,?)',bridge)
    # Suppress provider zero placeholders when an entire side lacks the statistic.
    metrics='seconds pts reb ast stl blk tov fg fga threes attempts ft fta'.split()
    coverage={'fg':'fga','threes':'attempts','ft':'fta'}
    stats=','.join(f'CASE WHEN max({coverage.get(k,k)}) OVER w>0 THEN {k} END AS {k}' for k in metrics)
    lab.execute(f'''CREATE TEMP TABLE checked AS SELECT y,game,team,person,{stats},NULL::INTEGER FROM legacy_logs
        WINDOW w AS (PARTITION BY game,team)''')
    cur=lab.execute('SELECT c.* FROM checked c JOIN bridge USING(y,team,person)')
    while chunk:=cur.fetchmany(20000):
        db.executemany('INSERT INTO nba_appearance VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',chunk)
    print('Historical NBA:',db.execute('SELECT count(*),count(provider_id) FROM historical_nba_ids').fetchone(),len(sides),'game sides')
