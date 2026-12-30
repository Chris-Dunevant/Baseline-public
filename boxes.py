"""Collect college boxes, reconcile without changing primary records, and review links."""
import argparse
import json
import re
import unicodedata
from contextlib import closing
import duckdb
import dev
import history
import pipeline


def key(text):
    return re.sub('[^a-z0-9]', '', unicodedata.normalize('NFKD',text.casefold()))


def collect(refresh=False):
    manifest = json.loads((dev.ROOT/'boxes.json').read_text())
    teams = json.loads((dev.ROOT/'teams.json').read_text()) if refresh else {}
    batches = []
    with closing(dev.readonly(dev.LOCAL)) as db, duckdb.connect() as lab:
        if pipeline.pending(db):
            raise ValueError('Migrate first')
        done = dict(db.execute('SELECT season,digest FROM box_file'))
        candidates = {}
        for year, school, name, pid in db.execute('SELECT season,school,name,player_id FROM college JOIN player USING(player_id)'):
            k = year,key(school),key(name)
            candidates[k] = None if k in candidates else pid
        for year, digest in manifest.items():
            year = int(year)
            url = history.BOX.format(year)
            path = history.cached(f'box{year}.parquet',url,digest,refresh)
            if refresh:
                history.cached(f'team{year}.parquet',url.replace('player_box','team_box'),teams[str(year)],True)
            if year in done:
                if done[year] != digest:
                    raise ValueError(f'Replacement requires a reviewed migration: {year}')
                continue
            lab.read_parquet(str(path)).create_view('raw',replace=True)
            lab.execute('CREATE OR REPLACE TEMP VIEW played AS SELECT * FROM raw WHERE minutes>0 AND athlete_id IS NOT NULL')
            count,unique,valid = lab.execute('''SELECT count(*),count(distinct(game_id,athlete_id)),
              count(*) FILTER(WHERE season=? AND points>=0 AND game_id IS NOT NULL AND athlete_display_name IS NOT NULL AND team_location IS NOT NULL) FROM played''',[year]).fetchone()
            if not count or not count == unique == valid:
                raise ValueError(f'Invalid player boxes: {year}')
            records = []
            for aid,team,name,games,pts,minutes,names in lab.execute('''SELECT athlete_id,team_location,min(athlete_display_name),count(*),sum(points),sum(minutes),count(distinct athlete_display_name)
              FROM played GROUP BY athlete_id,team_location''').fetchall():
                pid = candidates.get((year,key(team),key(name))) if names==1 else None
                records.append((year,aid,team,name,games,pts,minutes,pid))
            batches.append((year,url,digest,count,records))
    if not batches:
        print('Current:',len(done),'seasons')
        return
    with pipeline.writer(dev.LOCAL) as db:
        print('Backup:',pipeline.backup(dev.LOCAL))
        for year,url,digest,count,records in batches:
            db.execute('INSERT INTO source(title,url) VALUES(?,?) ON CONFLICT(url) DO NOTHING',('hoopR | observed college player boxes',url))
            db.execute('INSERT INTO box_file SELECT ?,?,source_id,? FROM source WHERE url=?',(year,digest,count,url))
            db.executemany('INSERT INTO box_season VALUES(?,?,?,?,?,?,?,?)',records)
        dev.check(db)
        print(db.execute('SELECT count(*),sum(appearances) FROM box_file').fetchone())


def review(db, athlete, pid, verdict, note):
    if not db.execute('SELECT 1 FROM v_box_candidates WHERE athlete=? AND player_id=?',(athlete,pid)).fetchone():
        raise ValueError('Not a candidate')
    if verdict=='confirmed' and db.execute("SELECT 1 FROM identity_review WHERE provider='hoopR' AND external_id=? AND verdict='confirmed'",(str(athlete),)).fetchone():
        raise ValueError('Already confirmed')
    db.execute("INSERT INTO identity_review(provider,external_id,player_id,verdict,note) VALUES('hoopR',?,?,?,?)",(str(athlete),pid,verdict,note))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--refresh',action='store_true')
    parser.add_argument('--review',type=int,metavar='ATHLETE')
    args=parser.parse_args()
    if args.review is None:
        collect(args.refresh)
    else:
        with closing(dev.readonly(dev.LOCAL)) as db:
            rows=db.execute('SELECT player_id,name,season,school,games,base_games,points,shot_points,ppg,status FROM v_box_candidates WHERE athlete=? ORDER BY season',(args.review,)).fetchall()
            if not rows:
                raise SystemExit('No candidate')
            print('ID, name, season, school, box/base games, box/shot points, PPG, status')
            for row in rows:
                print(row)
        pid=input('Player ID to review (Enter cancels): ')
        if pid:
            verdict=input('Type confirmed or rejected: ').strip()
            note=input('Evidence: ').strip()
            with pipeline.writer(dev.LOCAL) as db:
                print('Backup:',pipeline.backup(dev.LOCAL))
                review(db,args.review,int(pid),verdict,note)
            print('Saved')
