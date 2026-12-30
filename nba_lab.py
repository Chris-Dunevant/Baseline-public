"""Rebuild the independent NBA extension. Never writes the release database."""
from collections import defaultdict
from contextlib import closing
import csv
import hashlib
import json
import re
from urllib.parse import urlsplit
import duckdb
import dev
import history
import pipeline

BASE = 'https://raw.githubusercontent.com/sportsdataverse/hoopR-nba-stats-data/634d595f3742ea6d8d8960be14af75dc7bc1418d/nba_stats'


def context_files(years):
    manifest = json.loads((dev.ROOT / 'nba_context.json').read_text())
    (history.RAW / 'nba_context').mkdir(parents=True, exist_ok=True)
    for filename, digest in manifest.items():
        kind, suffix = filename.rsplit('_', 1)
        season = int(suffix[:4])
        if season not in years:
            continue
        group = kind if kind in ('player_game_logs','player_boxscores','shots') else 'leaguedash'
        url = f'{BASE}/{group}/parquet/{filename}'
        file = history.cached('nba_context/'+filename,url,digest)
        yield kind, season, url, digest, str(file)


def context(db, engine, inputs):
    paths = defaultdict(list)
    for kind,season,url,digest,path in inputs:
        db.execute('INSERT INTO nba_file VALUES(?,?,?,?)',(season,kind,url,digest))
        paths[kind].append(path)
    for name, files in paths.items():
        engine.read_parquet(files, union_by_name=True).create_view(name)
    # Restrict the game and event data to the same season + provider ID universe.
    engine.execute("CREATE TEMP TABLE eligible AS SELECT season,player_id AS nba_id FROM player_bio WHERE season_type='Regular Season'")
    for table, sql in CONTEXT.items():
        cur = engine.execute(sql)
        query = 'INSERT INTO '+table+' VALUES('+','.join('?' for _ in cur.description)+')'
        while rows := cur.fetchmany(10000):
            db.executemany(query,rows)


def media_row(db,season,team,nba_id,path,url):
    source = urlsplit(url)
    if not source.hostname or source.scheme not in ('https','http'):
        raise ValueError('Missing media source: '+url)
    if not re.fullmatch(r'media/(players|teams)/[\w./-]+\.(webp|png)',path) or '..' in path:
        raise ValueError('Invalid image path: '+path)
    if nba_id:
        ok = db.execute('SELECT 1 FROM nba JOIN nba_identity USING(player_id) WHERE season=? AND reported_team=? AND nba_id=?',(season,team,nba_id))
    else:
        ok = db.execute('SELECT 1 FROM nba_team WHERE season=? AND team=?',(season,team))
    if not ok.fetchone():
        raise ValueError(f'Media identity not found: {season} {team} {nba_id}')
    content = (dev.ROOT/path).read_bytes()
    if not (content.startswith(b'\x89PNG\r\n\x1a\n') or content[8:12]==b'WEBP'):
        raise ValueError('Invalid image: '+path)
    return season,team,nba_id,path,url,hashlib.sha256(content).hexdigest()


def load_media(db):
    for manifest in ['logos','photos']:
        with (dev.ROOT/'media'/(manifest+'.csv')).open(encoding='utf-8-sig',newline='') as file:
            for row in csv.DictReader(file):
                nba_id = int(row['nba_id']) if manifest=='photos' else 0
                db.execute('INSERT INTO nba_media VALUES(?,?,?,?,?,?)',media_row(db,int(row['season']),row['team'],nba_id,row['path'],row['source_url']))


CONTEXT = {
    'nba_game': """SELECT a.season,a.game_id,a.team_abbreviation,a.game_date,b.team_abbreviation,
        venue.side='home',a.pts,b.pts FROM player_game_logs a JOIN player_game_logs b USING(season,game_id)
        JOIN (SELECT DISTINCT game_id,season,team_id,side FROM player_boxscores) venue
          ON venue.season=a.season AND venue.game_id=a.game_id AND venue.team_id=a.team_id
        WHERE a.team_id<>b.team_id AND a.season_type='regular-season' AND a.wl IN ('W','L')""",
    'nba_appearance': """SELECT b.season,b.game_id,g.team_abbreviation,b.person_id,
        cast(split_part(minutes,':',1) AS INT)*60+coalesce(try_cast(split_part(minutes,':',2) AS INT),0),
        points,rebounds_total,assists,steals,blocks,turnovers,field_goals_made,field_goals_attempted,
        three_pointers_made,three_pointers_attempted,free_throws_made,free_throws_attempted,plus_minus_points
        FROM player_boxscores b JOIN player_game_logs g USING(season,game_id,team_id)
        JOIN eligible e ON e.season=b.season AND e.nba_id=b.person_id
        WHERE g.season_type='regular-season' AND minutes<>'' ORDER BY b.season,b.person_id,b.game_id""",
    'nba_profile': """SELECT b.season,b.player_id,age,player_height_inches,try_cast(player_weight AS INT),country,
        t.gp,drives,drive_pts,passes_made,potential_ast,ast_pts_created,touches,avg_sec_per_touch,
        CASE WHEN t.gp>0 THEN catch_shoot_fga END,100*catch_shoot_pts/nullif(2*catch_shoot_fga,0),
        CASE WHEN t.gp>0 THEN pull_up_fga END,100*pull_up_pts/nullif(2*pull_up_fga,0)
        FROM player_bio b LEFT JOIN player_tracking_possessions t USING(season,player_id,season_type)
        LEFT JOIN player_tracking_drives USING(season,player_id,season_type)
        LEFT JOIN player_tracking_passing USING(season,player_id,season_type)
        LEFT JOIN player_tracking_catchshoot USING(season,player_id,season_type)
        LEFT JOIN player_tracking_pullupshot USING(season,player_id,season_type)
        WHERE b.season_type='Regular Season'""",
    'nba_zone': """SELECT s.season,s.person_id,g.team_abbreviation,CASE
        WHEN shot_value=3 AND abs(x_legacy) BETWEEN 220 AND 250 AND y_legacy BETWEEN -53 AND 89 THEN 'Corner 3'
        WHEN shot_value=3 THEN 'Other 3' WHEN shot_distance<4 THEN '0–3 ft'
        WHEN shot_distance<10 THEN '4–9 ft' WHEN shot_distance<16 THEN '10–15 ft' ELSE '16+ ft 2' END,
        countif(shot_result='Made'),count(*) FROM shots s JOIN player_game_logs g USING(season,game_id,team_id)
        JOIN eligible e ON e.season=s.season AND e.nba_id=s.person_id
        WHERE g.season_type='regular-season' AND shot_value IN (2,3) GROUP BY ALL""",
    'nba_lineup': """SELECT season,team_abbreviation,group_id,coalesce(group_name,group_id),group_quantity,gp,min,poss,
        off_rating,def_rating,net_rating,pace,efg_pct*100,ts_pct*100 FROM lineups_advanced
        WHERE season_type='Regular Season' AND per_mode='Totals'"""
}


def import_feed(db,feed):
    known = set(db.execute('SELECT season,nba_id,reported_team FROM nba JOIN nba_identity USING(player_id)'))
    keys = {(r['season'],r['nba_id'],r['team']) for r in feed['players']}
    if known != keys or len(keys)!=len(feed['players']):
        raise ValueError(f'Advanced player season mismatch: {len(known-keys)} missing; {len(keys-known)} extra')
    if {(y,t) for y,_,t in known} != {(r['season'],r['team']) for r in feed['teams']}:
        raise ValueError('Team season mismatch')
    for table,key in [('nba_file','sources'),('nba_team','teams'),('nba_advanced','players')]:
        cols = [r[1] for r in db.execute(f'PRAGMA table_info({table})')]
        marks = ','.join(':'+k for k in cols)
        db.executemany(f'INSERT INTO {table} VALUES({marks})', feed[key])


def rebuild():
    import nba_feed
    with closing(dev.readonly(dev.LOCAL)) as source:
        if pipeline.pending(source):
            raise ValueError('Migrate first')
        feed = nba_feed.load(source)
        paths = list(context_files([r[0] for r in source.execute('SELECT DISTINCT season FROM nba')]))
    with pipeline.writer(dev.LOCAL) as db, duckdb.connect() as engine:
        print('Backup:',pipeline.backup(dev.LOCAL))
        for table in ['nba_media','nba_file','nba_team','nba_advanced',*reversed(CONTEXT)]:
            db.execute(f'DELETE FROM {table}')
        import_feed(db,feed)
        context(db,engine,paths)
        load_media(db)
        if db.execute('SELECT 1 FROM (SELECT season,team,count(*) gp FROM nba_game GROUP BY 1,2) g JOIN nba_team USING(season,team) WHERE gp<>games').fetchone():
            raise ValueError('Team schedule does not match totals')
        n = db.execute('SELECT count(*) FROM nba').fetchone()[0]
        if db.execute('SELECT count(*) FROM v_nba_players').fetchone()[0]!=n or db.execute('SELECT count(*) FROM nba_profile').fetchone()[0]!=n:
            raise ValueError('Player season not preserved')
        dev.check(db)
        for name in ['nba_team','nba_advanced','nba_media','nba_file',*CONTEXT]:
            print(name,db.execute(f'SELECT count(*) FROM {name}').fetchone()[0])


if __name__=='__main__':
    rebuild()

