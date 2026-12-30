"""Validate the private, portable team release and its static loopback HTTP contract."""
import csv
import hashlib
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from functools import partial
import json
from pathlib import Path
import sqlite3
import sys
from threading import Thread
from urllib.error import HTTPError
from urllib.request import ProxyHandler, build_opener
from contextlib import closing

import duckdb
import dev


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self,*args):
        pass


def check(root):
    manifest = json.loads((root/'manifest.json').read_text())
    assert manifest['audience']=='private'
    expected = manifest['files']
    actual = {f.relative_to(root).as_posix() for f in root.rglob('*') if f.is_file()}
    assert actual==set(expected)|{'manifest.json'}
    for name,item in expected.items():
        path=root/name
        assert not path.is_symlink() and path.stat().st_size==item['bytes']
        assert hashlib.sha256(path.read_bytes()).hexdigest()==item['sha256'],name
    with closing(dev.readonly(root/'teams.sqlite')) as db:
        assert db.execute('PRAGMA integrity_check').fetchall()==[('ok',)]
        assert not db.execute('PRAGMA foreign_key_check').fetchall()
        games=db.execute('SELECT * FROM games ORDER BY league,team_id,game_id').fetchall()
        teams=db.execute('SELECT * FROM teams ORDER BY league,team_id').fetchall()
        assert db.execute((root/'example.sql').read_text()).fetchall()
    with duckdb.connect(str(root/'teams.duckdb'),read_only=True) as lab:
        for name,rows in [('teams',teams),('games',games)]:
            order=' ORDER BY league,team_id'+(',game_id' if name=='games' else '')
            assert lab.execute('SELECT * FROM '+name+order).fetchall()==rows
            assert lab.execute('SELECT * FROM read_parquet(?)'+order,[str(root/(name+'.parquet'))]).fetchall()==rows
            with (root/(name+'.csv')).open(newline='',encoding='utf8') as f:
                data=csv.reader(f)
                next(data)
                assert list(data)==[[str(v) for v in row] for row in rows]
    for league in ['college','nba']:
        with closing(dev.readonly(root/(league+'.sqlite'))) as db:
            assert db.execute('SELECT * FROM games ORDER BY team_id,game_id').fetchall()==[g for g in games if g[0]==league]
    with ThreadingHTTPServer(('127.0.0.1',0),partial(Quiet,directory=str(root/'api'))) as server:
        Thread(target=server.serve_forever,daemon=True).start()
        client=build_opener(ProxyHandler({}))
        def get(route):
            with client.open(f'http://127.0.0.1:{server.server_port}/'+route,timeout=4) as response:
                return json.load(response)
        try:
            doc=get('v1/teams.json')
            assert len(doc['teams'])==len(teams)
            assert doc['release']==manifest['release']
            indexed={}
            for league,tid,season,gid,date,opponent,points,allowed in games:
                indexed.setdefault((league,tid),[]).append([gid,date,opponent,points,allowed])
            for item in doc['teams']:
                body=get(item['path'])
                key=item['league'],item['team_id']
                assert body['release']==doc['release'] and body['team']==item
                records=sorted(indexed[key],key=lambda x:(x[1],x[0]),reverse=True)
                assert body['games']==records
                assert item['wins']==sum(g[3]>g[4] for g in records)
                if len(records)>=10:
                    margins=[p-a for _,_,_,p,a in records[:10]]
                    assert body['change']==(sum(margins[:5])-sum(margins[5:]))/5
                else:
                    assert body['change'] is None
            for route in ('v1/teams/nba/XXX/2027.json','v1/teams/nba/DEN/1800.json','teams.sqlite','manifest.json'):
                try:
                    get(route)
                except HTTPError as error:
                    assert error.code==404
                else:
                    raise AssertionError(route)
        finally:
            server.shutdown()
    print('Verified',len(teams),'team routes,',len(games),'game sides,',len(expected),'file digests; unsupported routes returned 404')


if __name__=='__main__':
    check(Path(sys.argv[1]))
