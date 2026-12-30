"""Checksum-pinned supplementary series, never matched by name."""
import hashlib
from urllib.request import urlopen
import duckdb
import dev
import pipeline

RAW = dev.LOCAL.parent / 'raw'
BOX = 'https://raw.githubusercontent.com/sportsdataverse/hoopR-mbb-data/main/mbb/player_box/parquet/player_box_{}.parquet'
SOURCES = {
    'raptor.csv': ('https://raw.githubusercontent.com/fivethirtyeight/data/master/nba-raptor/historical_RAPTOR_by_player.csv', '9c90010404c2b557524b6ab7172e2b41a08cf57e929f2753a6c7e9ac7c520ac8'),
    'box2005.parquet': (BOX.format(2005), 'dc1c434db6572086364aadde4c8218983e1c9093f603b060c9c99d945f34ae9d'),
    'box2006.parquet': (BOX.format(2006), '6835d968d605f22e8b2969c764a4605238e000edb5e9f6a2c8729a91530ad8e7'),
    'box2007.parquet': (BOX.format(2007), 'b4c2598a1cee3cea6efde82a003280d59cbe2d204a1b48366c89f4cc7155fc72')}


def cached(filename, url, digest, refresh=False):
    RAW.mkdir(exist_ok=True)
    path = RAW / filename
    if refresh or not path.exists():
        with urlopen(url, timeout=60) as response:
            content = response.read()
        actual = hashlib.sha256(content).hexdigest()
        if actual != digest:
            raise ValueError(f'Upstream changed: {url} SHA256 {actual}; review before accepting')
        if not path.exists():
            path.write_bytes(content)
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(f'Unexpected file: {filename}')
    return path


def load():
    RAW.mkdir(exist_ok=True)
    batches = []
    with duckdb.connect() as engine:
        for filename, (url, digest) in SOURCES.items():
            path = cached(filename, url, digest)
            if filename.endswith('.csv'):
                title, target = 'FiveThirtyEight | historical RAPTOR', 'archive_impact'
                query = 'SELECT player_id,player_name,season,poss,mp,raptor_total,war_total FROM read_csv_auto(?)'
            else:
                title, target = 'hoopR | observed college player boxes', 'archive_college'
                query = '''SELECT cast(athlete_id as varchar),min(athlete_display_name),season,team_display_name,
                    count(distinct game_id),sum(minutes),sum(points) FROM read_parquet(?)
                    WHERE minutes>0 AND athlete_id IS NOT NULL AND points IS NOT NULL GROUP BY athlete_id,season,team_display_name'''
            rows = engine.execute(query, [str(path)]).fetchall()
            if not rows or len({(r[0],r[2],r[3] if target=='archive_college' else None) for r in rows}) != len(rows):
                raise ValueError(filename)
            batches.append((digest, title, url, target, rows))
    with pipeline.writer(dev.LOCAL) as db:
        if pipeline.pending(db):
            raise ValueError('Migrate first')
        done = dict(db.execute('SELECT digest,rows FROM archive_batch'))
        if all(batch[0] in done for batch in batches):
            print('Already loaded', sum(done.values()))
            return
        print('Backup:', pipeline.backup(dev.LOCAL))
        for digest, title, url, target, rows in batches:
            if digest in done:
                continue
            sid = db.execute('INSERT INTO source(title,url) VALUES(?,?)', (title,url)).lastrowid
            db.executemany(f'INSERT INTO {target} VALUES(?,?,?,?,?,?,?,?)', (r+(sid,) for r in rows))
            db.execute('INSERT INTO archive_batch VALUES(?,?,?)', (digest,sid,len(rows)))
            print(target, len(rows))
        dev.check(db)


if __name__ == '__main__':
    load()
