"""Cross-check the NBA lab against the working SQLite database and built dashboard."""
from contextlib import closing
import hashlib
import json
import duckdb
import dev
import current
from research import OUT

release = json.loads((OUT/'release.json').read_text(encoding='utf8'))
with closing(dev.readonly(current.release_database(release))) as db, duckdb.connect(str(OUT/'lab.duckdb'), read_only=True) as lab:
    for table in ['nba_players','nba_teams','nba_logs','nba_game','nba_lineup','nba_zone','nba_media','nba_file']:
        source = ('v_' if table in ['nba_players','nba_teams','nba_logs'] else '')+table
        n = db.execute('SELECT count(*) FROM '+source).fetchone()[0]
        assert n == lab.execute('SELECT count(*) FROM '+table).fetchall()[0][0] > 0, table
        print(table,n)
    assert lab.sql('SELECT count(distinct (season,nba_id)) FROM nba_players WHERE season BETWEEN 1997 AND 2026').fetchall()==[(14569,)]
    assert lab.sql('SELECT count(distinct (season,team)) FROM nba_teams WHERE season BETWEEN 1997 AND 2026').fetchall()==[(892,)]
    assert lab.sql('SELECT count(logo),count(photo) FROM nba_players WHERE season BETWEEN 1997 AND 2026').fetchall()==[(14569,5431)]
    assert lab.sql('SELECT count(logo) FROM nba_teams WHERE season BETWEEN 1997 AND 2026').fetchall()==[(892,)]
    assert lab.sql('SELECT count(*) FROM nba_coverage').fetchall()==[(2+db.execute('SELECT count(distinct season) FROM nba').fetchone()[0],)]
    assert lab.sql('SELECT kind,count(*) FROM nba_gaps WHERE season BETWEEN 1997 AND 2026 GROUP BY 1 ORDER BY 1').fetchall()==[('player',46),('team',6)]
    assert not lab.sql('SELECT season,game_id FROM nba_game GROUP BY ALL HAVING count(*)<>2 OR sum(home)<>1 OR sum(points)<>sum(allowed)').fetchall()
    assert lab.sql('SELECT count(*) FROM nba_players WHERE season<2014 AND pull_fga IS NOT NULL').fetchall()==[(0,)]
    assert lab.sql('SELECT count(*) FROM nba_lineup WHERE size<>len(string_split(trim(members,\'-\'),\'-\'))').fetchall()==[(0,)]
    assert lab.sql('SELECT count(*) FROM nba_players WHERE games<1 OR minutes<=0 OR usage_pct>100 OR usage_pct<0').fetchall()==[(0,)]
    print('Differences vs season totals (GP or PTS):', lab.sql('SELECT count(*) FROM (SELECT season,nba_id,count(*) gp,sum(points) pts FROM nba_logs GROUP BY ALL) JOIN nba_players USING(season,nba_id) WHERE games<>gp OR pts<>points').fetchall())
    for y, in db.execute('SELECT DISTINCT season FROM nba'):
        script=(OUT/f'nba-{y}.js').read_text(encoding='utf8')
        bundle=json.loads(script.split('=',1)[1].rstrip(';\n'))
        for key,table in [('logs','nba_appearance'),('games','nba_game'),('groups','nba_lineup'),('zones','nba_zone')]:
            assert len(bundle[key])==db.execute('SELECT count(*) FROM '+table+' WHERE season=?',(y,)).fetchone()[0], (key,y)
    for file,digest in db.execute('SELECT DISTINCT path,digest FROM nba_media'):
        assert hashlib.sha256((dev.ROOT/file).read_bytes()).hexdigest()==digest
    print('Per-season assets and image hashes matched')
