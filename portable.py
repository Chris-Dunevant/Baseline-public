"""Produce a new, private team-season edition. Never publish or overwrite one."""
from collections import defaultdict
from contextlib import closing
import csv
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import sys
from tempfile import TemporaryDirectory

import duckdb
from research import OUT

SCHEMA = {
    'teams': '''CREATE TABLE teams(league VARCHAR NOT NULL,team_id VARCHAR NOT NULL,season INTEGER NOT NULL,
        name VARCHAR NOT NULL,games INTEGER NOT NULL,wins INTEGER NOT NULL,PRIMARY KEY(league,team_id,season))''',
    'games': '''CREATE TABLE games(league VARCHAR NOT NULL,team_id VARCHAR NOT NULL,season INTEGER NOT NULL,
        game_id VARCHAR NOT NULL,played VARCHAR NOT NULL,opponent VARCHAR NOT NULL,points INTEGER NOT NULL,
        allowed INTEGER NOT NULL,PRIMARY KEY(league,team_id,season,game_id),
        FOREIGN KEY(league,team_id,season) REFERENCES teams(league,team_id,season))'''
}
EXAMPLE = '''WITH ranked AS (
    SELECT league,team_id,points-allowed AS margin,
           row_number() OVER(PARTITION BY league,team_id ORDER BY played DESC,game_id DESC) AS rn
    FROM games
)
SELECT league,team_id,avg(CASE WHEN rn<=5 THEN margin END) AS last_five,
       avg(CASE WHEN rn>5 THEN margin END) AS prior_five
FROM ranked WHERE rn<=10 GROUP BY league,team_id HAVING count(*)=10 ORDER BY league,team_id;
'''


def write_json(path, value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,ensure_ascii=False,allow_nan=False,sort_keys=True,indent=2)+'\n',encoding='utf8')


def collect(db,year):
    # Paired scores only. Never require player stats for either side.
    rows = db.execute('''SELECT 'college',t.team_id::VARCHAR,t.season,t.game_id::VARCHAR,b.game_date::VARCHAR,
        coalesce(o.labels,'Team #'||t.opponent_team_id),t.team_score,t.allowed,r.labels
        FROM team_context t JOIN team_boxes b USING(season,team_id,game_id)
        JOIN registry r USING(season,team_id)
        LEFT JOIN registry o ON o.season=t.season AND o.team_id=t.opponent_team_id
        WHERE t.season=? AND r.conference IS NOT NULL
        UNION ALL SELECT 'nba',g.team,g.season,g.game_id,g.game_date::VARCHAR,g.opponent,g.points,g.allowed,n.name
        FROM nba_game g JOIN nba_teams n USING(season,team) WHERE g.season=? ORDER BY 1,2,4''',[year,year]).fetchall()
    indexed = defaultdict(list)
    names = {}
    for league,tid,season,gid,date,opp,p,a,name in rows:
        if not re.fullmatch('[A-Z0-9]+',tid) or not date or p is None or a is None or p==a:
            raise ValueError(f'Invalid team side: {league} {tid} {gid}')
        key=(league,tid,season)
        names[key]=name
        indexed[key].append((gid,date,opp,p,a))
    teams=[(*key,names[key],len(items),sum(p>a for _,_,_,p,a in items)) for key,items in indexed.items()]
    if not teams:
        raise ValueError('No team data for this release')
    return {'teams':teams,'games':[r[:-1] for r in rows]},indexed


def populate(conn,tables,league=None):
    for name,schema in SCHEMA.items():
        conn.execute(schema)
        rows=[r for r in tables[name] if not league or r[0]==league]
        if not rows:
            raise ValueError(f'No {league} {name}')
        conn.executemany(f"INSERT INTO {name} VALUES ({','.join(['?']*len(rows[0]))})",rows)


def build(folder):
    meta=json.loads((OUT/'release.json').read_text())
    release={k:meta[k] for k in ('built','year','active','completed','collegeThrough','nbaThrough')}
    with duckdb.connect(str(OUT/'lab.duckdb'),read_only=True) as lab:
        tables,index=collect(lab,release['year'])
    for league in [None,'nba','college']:
        with closing(sqlite3.connect(folder/((league or 'teams')+'.sqlite'))) as db, db:
            db.execute('PRAGMA foreign_keys=ON')
            populate(db,tables,league)
    with duckdb.connect(str(folder/'teams.duckdb')) as db:
        db.execute('BEGIN TRANSACTION')
        populate(db,tables)
        db.execute('COMMIT')
        for table,rows in tables.items():
            db.execute(f'COPY (SELECT * FROM {table} ORDER BY 1,2,4) TO ? (FORMAT PARQUET)',[str(folder/(table+'.parquet'))])
            fields=db.table(table).columns
            with (folder/(table+'.csv')).open('w',encoding='utf8',newline='') as out:
                writer=csv.writer(out)
                writer.writerow(fields)
                writer.writerows(rows)
    (folder/'example.sql').write_text(EXAMPLE)
    teams=[]
    for league,tid,season,name,games,wins in tables['teams']:
        path=f'v1/teams/{league}/{tid}/{season}.json'
        item=dict(league=league,team_id=tid,season=season,name=name,games=games,wins=wins,path=path)
        teams.append(item)
        sides=sorted(index[league,tid,season],key=lambda r:(r[1],r[0]),reverse=True)
        margins=[p-a for _,_,_,p,a in sides[:10]]
        change=(sum(margins[:5])-sum(margins[5:]))/5 if len(margins)==10 else None
        write_json(folder/'api'/path,dict(release=release,team=item,change=change,change_unit='last five minus prior five, points per game',
            columns=['game_id','played','opponent','points','allowed'],games=sides))
    write_json(folder/'api/v1/teams.json',dict(release=release,teams=teams))
    files={}
    for file in sorted(folder.rglob('*')):
        if file.is_file():
            files[file.relative_to(folder).as_posix()]=dict(bytes=file.stat().st_size,sha256=hashlib.sha256(file.read_bytes()).hexdigest())
    write_json(folder/'manifest.json',dict(release=release,schema=SCHEMA,files=files,audience='private',
        sources=['Pathways team_context, team_boxes and registry','NBA game and team season exports'],
        scope='Latest release only. Listed college programs and NBA teams. Scores by team side, not unique games. Active season is provisional. No media, player data or raw inputs.',
        rights='Internal review only. Redistribution and public display not approved.',
        keys='Use league + team_id + season; retain leading zeroes in text game IDs. Season is ending year.'))


def create(target):
    if target.exists() or target.is_symlink():
        raise FileExistsError(target)
    with TemporaryDirectory(dir=target.parent) as scratch:
        folder=Path(scratch)/'edition'
        folder.mkdir(mode=0o700)
        build(folder)
        folder.rename(target)
    print(target)


if __name__=='__main__':
    name=sys.argv[1]
    if not re.fullmatch('portable-[a-z0-9-]+',name):
        raise SystemExit('Use a new portable-<edition> directory name')
    create(OUT.parent/name)
