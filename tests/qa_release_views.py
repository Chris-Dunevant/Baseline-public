"""Cross-check the actual generated assets, not an older working research directory."""
from collections import Counter
import json
from pathlib import Path
import sys


def check_tournament(root,programs,actual):
    """Independently reconcile team results without using the export query."""
    import duckdb
    expected=Counter()
    matches=set()
    with duckdb.connect(str(root/'lab.duckdb'),read_only=True) as db:
        schools={(year,slug):(tid,name) for year,slug,tid,name in db.sql(
            'SELECT season,slug,team_id,school FROM college_standings').fetchall()}
        for year,day,t1,s1,t2,s2 in db.sql('''SELECT DISTINCT season,day,team1,score1,team2,score2
                FROM college_results WHERE phase='NCAA' ''').fetchall():
            key=(year,*sorted((t1,t2)))
            assert key not in matches,('Review repeated NCAA matchup',key)
            matches.add(key)
            for team,opponent,pts,allowed in [(t1,t2,s1,s2),(t2,t1,s2,s1)]:
                tid=schools.get((year,team),(None,None))[0]
                if tid in programs:
                    label=schools.get((year,opponent),(None,opponent))[1]
                    expected[tid,year,str(day) if day is not None else None,label,pts,allowed]+=1
    assert expected==actual,((expected-actual).most_common(2),(actual-expected).most_common(2))
    print('NCAA matchups and linked team results:',len(matches),actual.total())


def check(root):
    def load(name):
        body=(root/name).read_text(encoding='utf8')
        return json.loads(body.split('=',1)[1].strip().rstrip(';'))

    page=(root/'index.html').read_text(encoding='utf8')
    data=json.loads(page.split('const data=',1)[1].splitlines()[0].rstrip(';'))
    assert not any(token in page for token in ('@SCRIPT@','@site_search.js@','@team_layout.js@','@scout_board.js@','/root/',str(Path.home())+'/'))
    release=data['release']
    year=release['year']
    directory=load('bundle-directory.js')
    profiles=load('bundle-careers.js')[1]
    keys={(pid,name,y,level,team) for pid,name,y,level,team,*_ in profiles}
    latest={}
    names={}
    for pid,name,y,*_ in profiles:
        names.setdefault(pid,set()).add(name)
        latest[pid]=max(y,latest.get(pid,0))
    assert len(latest)==len(directory['players'])
    assert set(latest)=={r[0] for r in directory['players']}
    for row in directory['players']:
        assert tuple(row[:5]) in keys and latest[row[0]]==row[2],row
        assert row[5:]==sorted({name for name in names[row[0]] if name!=row[1]}),row
    memberships=set()
    for conference,years in directory['groups'].items():
        for season,indices in years.items():
            for i in indices:
                tid,label=directory['schools'][i]
                assert label and (season,tid) not in memberships,(conference,season,tid)
                memberships.add((season,tid))

    scouts={}
    fields=data['scoutColumns']
    for y in data['scoutYears']:
        for row in load(f'bundle-scout-{y}.js'):
            assert len(row)==len(fields) and row[3]==y
            key=(y,row[22],row[21])
            assert key not in scouts,key
            scouts[key]=row
    programs=data['home']['schools']
    games=leaders=0
    tournament=Counter()
    missing=[]
    for tid,name in programs:
        team=load(f'program-{tid}.js')
        assert team['name']==name,(tid,name)
        record=team.get('record')
        if record:
            tournament.update((tid,*g) for g in record['tournament'])
            years=[r[0] for r in record['seasons']]
            assert years==sorted(set(years),reverse=True) and max(years)<=release['completed']
            for y,pid,player,gp,ppg in record['leaders']:
                row=scouts[y,tid,pid]
                assert (row[0],row[4],row[5])==(player,gp,ppg)
                leaders+=1
        else:
            missing.append(tid)
        for r in team['roster']:
            assert r==scouts[year,tid,r[21]]
            logs=team.get('logs',{}).get(str(r[21]),[])
            assert len(logs)==r[4]==len({g[0] for g in logs}),(tid,r[21])
            games+=len(logs)
            complete=all(g[-1] is not None and g[-2] is not None for g in logs)
            turnovers=sum(g[-1] for g in logs) if complete else None
            if not turnovers:
                assert r[fields.index('ast_to')] is None
            else:
                ratio=sum(g[-2] for g in logs)/turnovers
                assert abs(ratio-r[fields.index('ast_to')])<=0.005001
    if (root/'lab.duckdb').is_file():
        check_tournament(root,{tid for tid,_ in programs},tournament)
        import duckdb
        with duckdb.connect(str(root/'lab.duckdb'),read_only=True) as db:
            expected=Counter(db.sql('''SELECT season,game_id::VARCHAR,team_id::VARCHAR,team_score,
                player_total,issue FROM game_gaps''').fetchall())
            actual=Counter()
            for season,_,_,_,teams,players,disagreements,*_ in data['coverage']:
                gaps=load(f'college-{season}.js')['gaps']
                assert len(gaps)==teams+players+disagreements,season
                actual.update((y,gid,tid,score,points,issue) for y,_,_,score,points,issue,gid,tid in gaps)
            assert actual==expected,((actual-expected).most_common(2),(expected-actual).most_common(2))
            print('College gap sides:',actual.total())
    for season,count in [(1978,32),(1979,40)]:
        scores=load(f'college-{season}.js')['games']
        pairs=Counter(tuple(sorted((g[2],g[4]))) for g in scores if g[6]=='NCAA')
        assert len(pairs)==count and max(pairs.values())==1
    print('Verified directory, memberships, programs, leaders, scouts and roster appearances:',
          len(latest),len(memberships),len(programs),leaders,len(scouts),games,'unlinked standings IDs:',missing)


if __name__=='__main__':
    check(Path(sys.argv[1]))
