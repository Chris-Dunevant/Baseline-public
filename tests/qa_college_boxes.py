"""Run against a private build directory without regenerating any outputs."""
import argparse
import json
from pathlib import Path

import duckdb

from college_game_boxes import attach


def check(lab,folder):
    year = lab.execute('select max(season) from registry').fetchone()[0]
    teams = {i: {} for i, in lab.execute('select team_id from registry where season=? and conference is not null', [year]).fetchall()}
    attach(lab, year, teams)
    def load(name):
        return json.loads((folder/name).read_text(encoding='utf8').split('=',1)[1].rstrip(';\n'))
    for tid,expected_team in teams.items():
        program=load(f'program-{tid}.js')
        assert program['boxes']==expected_team['boxes'],tid
        assert set(program['boxes'])=={row[6] for row in program['history'] if len(row)>6},tid
    def rates(source):
        return {(str(g),team):rate for g,team,rate in lab.execute(f'''WITH paired AS ({source})
            SELECT game_id,team,avg(won::INT) OVER(PARTITION BY team ORDER BY played
            RANGE BETWEEN UNBOUNDED PRECEDING AND INTERVAL 1 DAY PRECEDING) FROM paired''',[year]).fetchall()}
    records=rates('''SELECT a.game_id,a.team_id AS team,a.game_date AS played,a.team_score>b.team_score AS won
        FROM team_boxes a JOIN team_boxes b ON a.game_id=b.game_id AND a.season=b.season
        AND a.team_id=b.opponent_team_id AND b.team_id=a.opponent_team_id WHERE a.season=?''')
    release=json.loads((folder/'release.json').read_text())
    if year==release['active']:
        nba=load(f'nba-{year}.js')
        nba_rates=rates('SELECT game_id,team,game_date::DATE AS played,points>allowed AS won FROM nba_game WHERE season=?')
        assert {k:v['pregame'] for k,v in nba['context'].items()}=={f'{g}:{t}':v for (g,t),v in nba_rates.items()}
        logs={f'{r[0]}:{r[1]}:{r[2]}':r for r in nba['logs']}
        assert len(logs)==len(nba['logs'])
        for key,(oreb,dreb,pf,starter) in nba['extras'].items():
            assert oreb+dreb==logs[key][5] and pf>=0 and type(starter) is bool,key
        if year==2027 and release['nbaThrough']>='2026-12-19':
            assert nba['extras']['0022600399:DEN:203999']==[0,4,5,True]
        for gid,team,_,_,_,pts,_ in nba['games']:
            periods=nba['context'][f'{gid}:{team}'].get('periods')
            assert not periods or sum(periods)==pts
        print('NBA pregame records, extras, games with periods:',len(nba_rates),len(nba['extras']),
              sum(bool(s.get('periods')) for s in nba['context'].values())//2)
    source = lab.execute("""
        select a.game_id::varchar,a.team_id,b.team_id,a.team_score,b.team_score,
               a.total_rebounds,a.field_goals_made,a.field_goals_attempted,a.total_turnovers
        from team_boxes a join team_boxes b on a.game_id=b.game_id and a.season=b.season
        and a.team_id=b.opponent_team_id and b.team_id=a.opponent_team_id where a.season=?
    """, [year]).fetchall()
    expected = {(tid,g) for g,tid,*_ in source if tid in teams}
    assert expected == {(tid,g) for tid,t in teams.items() for g in t['boxes']}
    logs = {(g,t,p): line for g,t,p,*line in lab.execute("""
        select game_id::varchar,team_id,athlete_id,athlete_display_name,round(minutes*60),
               points,rebounds,assists,steals,blocks,turnovers,field_goals_made,field_goals_attempted,
               three_point_field_goals_made,three_point_field_goals_attempted,free_throws_made,free_throws_attempted
        from games where season=?""", [year]).fetchall()}
    empty = mismatches = dnp = played = 0
    for g,t,o,a,b,*stats in source:
        if t not in teams and o not in teams:
            continue
        x,y = teams[t]['boxes'][g] if t in teams else teams[o]['boxes'][g][::-1]
        assert (x['id'], y['id'], x['pts'], y['pts']) == (t,o,a,b)
        assert x['pregame']==records[g,t]
        if x.get('periods'):
            assert sum(x['periods'])==a
        if o in teams:
            assert teams[o]['boxes'][g] == [y,x]
        assert [x['totals'].get(k) for k in ('reb','fgm','fga','tov')] == stats
        rows = x['players']
        assert len(rows) == len({p[0] for p in rows})
        empty += not rows
        mismatches += bool(rows) and sum(p[3] or 0 for p in rows) != a
        for p in rows:
            assert len(p) == 21 and all(v is None or type(v) is bool for v in p[-2:])
            if p[-1]:
                assert p[2:19] == [None]*17
                dnp += 1
            else:
                played += 1
                if p[2]:
                    assert logs.pop((g,t,p[0])) == p[1:15]
    paired = {(g,t) for g,t,o,*_ in source if t in teams or o in teams}
    assert not any((g,t) in paired for g,t,p in logs)
    if year == 2027 and release['collegeThrough'] >= '2026-12-21':
        duke, tech = teams[150]['boxes']['401909692']
        assert (duke['pts'],tech['pts'],duke['venue'],duke['totals']['pf']) == (68,48,'neutral',13)
        assert [5041937,'Cayden Boozer',2100,17,2,7,1,0,3,7,10,1,2,2,2,None,1,1,1,True,False] in duke['players']
        assert [(x['pts'],sum(p[3] or 0 for p in x['players'])) for x in teams[47]['boxes']['401932058']] == [(68,68),(63,63)]
    sizes = {i:len(json.dumps(t['boxes'], separators=(',',':'), allow_nan=False).encode()) for i,t in teams.items()}
    print(year,len(teams),'teams',len(expected),'selections',len(source),'source sides',played,'played',dnp,'DNP',empty,'empty',mismatches,'point mismatches',sizes.get(150),'Duke bytes',max(sizes.values()),'max bytes')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    folder = parser.parse_args().folder
    if not folder.is_absolute():
        parser.error('Expected absolute private build directory')
    with duckdb.connect(str(folder/'lab.duckdb'), read_only=True) as lab:
        check(lab,folder)
