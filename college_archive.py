"""Independent historical men's standings, results and player evidence."""
from datetime import date,datetime,timedelta
from collections import defaultdict
import csv
import html
import re
import dev
from backfill import ROOT,rows,number


def text(s):
    return ' '.join(html.unescape(re.sub('<[^>]+>',' ',s)).split())


def cells(row):
    return {k:text(v) for k,v in re.findall(r'data-stat="([^"]+)"[^>]*>(.*?)</t[dh]>',row,re.S)}


def ratings(db,espn):
    names={}
    for year in range(1950,2027):
        doc=(ROOT/f'{year}-standings.html').read_text()
        for row in doc.split('</tr>'):
            ref=re.search(r'data-stat="school_name"[^>]*>\s*<a href="/cbb/schools/([^/]+)/men/\d+.html">',row)
            if not ref:continue
            slug=ref[1];r=cells(row);names[slug]=r['school_name']
            values=[number(r.get(k)) for k in ('wins','losses','wins_conf','losses_conf','pts_per_g','opp_pts_per_g','srs','sos','rank_final')]
            db.execute('INSERT INTO college_standings VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                (year,slug,espn.get(slug),names[slug],r['conf_abbr'],*values))
    return names


def individuals(db,lab):
    for year in range(1950,2008):
        doc=(ROOT/f'{year}-leaders.html').read_text()
        for section in doc.split('<div id="leaders_')[1:]:
            metric=section.split('"')[0];label=text(section.split('</h4>')[0].split('<h4')[-1].split('>',1)[-1])
            for ref,name,school,value in re.findall(r'''class="who"><a href='/cbb/players/([^']+).html'>([^<]+)</a>\s*<small>([^<]*)</small></span>\s*<span class="value">\s*([^<]+)</span>''',section):
                db.execute('INSERT INTO college_leaders VALUES(?,?,?,?,?,?,?)',(year,metric,label,ref,text(name),text(school),number(value.strip().replace(',',''))))
    for f in sorted(ROOT.glob('unc????.html')):
        year=int(f.stem[-4:]);doc=f.read_text().split('id="players_totals"')[1].split('</table>')[0]
        for row in doc.split('</tr>'):
            ref=re.search(r'data-append-csv="([^"]+)"',row)
            if not ref:continue
            r=cells(row)
            if not r.get('games'):continue
            vals=[number(r.get(k)) for k in ('games','pts','trb','ast','stl','blk','fg','fga','fg3','fg3a','ft','fta')]
            db.execute('INSERT INTO early_college VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
               (year,'Sports Reference',ref[1],r['name_display'],153,'North Carolina',*vals))
    fields=['gamesPlayed','points','totalRebounds','assists','steals','blocks']
    expr=','.join(f"max(value) FILTER(stat_name='{k}')::INTEGER" for k in fields)
    pairs=['fieldGoalsMade-fieldGoalsAttempted','threePointFieldGoalsMade-threePointFieldGoalsAttempted','freeThrowsMade-freeThrowsAttempted']
    expr+=','+','.join(f"try_cast(split_part(max(display_value) FILTER(stat_name='{k}'),'-',{i}) AS INT)" for k in pairs for i in (1,2))
    cur=lab.execute(f'''SELECT season,'hoopR',athlete_id::VARCHAR,athlete_display_name,team_id,team_display_name,{expr}
        FROM read_parquet('{ROOT}/cbb*.parquet') WHERE category='totals' OR stat_name='gamesPlayed'
        GROUP BY ALL HAVING max(value) FILTER(stat_name='gamesPlayed')>0''')
    db.executemany('INSERT INTO early_college VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',cur.fetchall())


def results(db,codes):
    def put(year,day,src,phase,provider,a,x,b,y,site):
        one=codes[provider,a];two=codes[provider,b]
        db.execute('INSERT INTO college_results(season,day,file,phase,team1,score1,team2,score2,site) VALUES(?,?,?,?,?,?,?,?,?)',
          (year,day,src,phase,one,x,two,y,site))
    for path in sorted(ROOT.glob('*.htm')):
        if not path.name[:2].isdigit():continue
        year=int(path.name[:2])+1901
        kind=path.stem.replace('.','_').split('_')[-1].lower()
        if kind=='dts' and year>=1985:continue
        doc=text(path.read_text(encoding='cp1252',errors='replace')).upper()
        pattern=r'([A-Z&0-9]{3})\s+(\d+)\s+([A-Z&0-9]{3})\s+(\d+)\s+([HAN?]\??)'
        if kind=='dts':pattern=r'(\d{3})\s+'+pattern
        for match in re.finditer(pattern,doc):
            day=None
            if kind=='dts':
                serial=match[1];m=int(serial[0]);d=int(serial[1:])
                try:day=date(year-int(m<4),(m+8)%12+1,d).isoformat()
                except ValueError:pass
            put(year,day,path.name,'Regular' if kind=='dts' else kind.upper(),'trono',*match.groups()[-5:])
    starts={int(r['Season']):datetime.strptime(r['DayZero'],'%m/%d/%Y').date() for r in rows('MSeasons.csv')}
    for file,phase in [('MRegularSeasonCompactResults.csv','Regular'),('MNCAATourneyCompactResults.csv','NCAA')]:
        for r in rows(file):
            year=int(r['Season'])
            if 1985<=year<=2004:
                day=starts[year]+timedelta(days=int(r['DayNum']))
                put(year,day.isoformat(),file,phase,'kaggle',r['WTeamID'],r['WScore'],r['LTeamID'],r['LScore'],r['WLoc'])


def build(db,lab):
    db.executescript('''
      CREATE TABLE college_standings(season INTEGER,slug TEXT,team_id INTEGER,school TEXT,conference TEXT,wins INTEGER,losses INTEGER,
        conf_w INTEGER,conf_l INTEGER,ppg REAL,allowed REAL,srs REAL,sos REAL,ap_final INTEGER,PRIMARY KEY(season,slug));
      CREATE TABLE college_leaders(season INTEGER,metric TEXT,label TEXT,ref TEXT,name TEXT,school TEXT,value REAL,PRIMARY KEY(season,metric,ref));
      CREATE TABLE early_college(season INTEGER,provider TEXT,ref TEXT,name TEXT,team_id INTEGER,school TEXT,games INTEGER,points INTEGER,
        rebounds INTEGER,assists INTEGER,steals INTEGER,blocks INTEGER,fgm INTEGER,fga INTEGER,three_pm INTEGER,three_pa INTEGER,ftm INTEGER,fta INTEGER,
        PRIMARY KEY(season,provider,ref,team_id));
      CREATE TABLE college_results(game INTEGER PRIMARY KEY,season INTEGER,day TEXT,file TEXT,phase TEXT,team1 TEXT,score1 INTEGER,team2 TEXT,score2 INTEGER,site TEXT);
      CREATE TABLE historical_schools(provider TEXT,code TEXT,label TEXT,slug TEXT,PRIMARY KEY(provider,code));''')
    with (dev.ROOT/'historical_schools.csv').open() as f:
        aliases=list(csv.DictReader(f))
    codes={(r['provider'],r['code']):r['slug'] or r['provider']+':'+r['code'] for r in aliases}
    espn={slug:int(code) for (provider,code),slug in codes.items() if provider=='espn'}
    db.executemany('INSERT INTO historical_schools VALUES(?,?,?,?)',[(r['provider'],r['code'],r['label'],codes[r['provider'],r['code']]) for r in aliases])
    ratings(db,espn)
    individuals(db,lab)
    results(db,codes)
    for table in ['college_standings','college_leaders','early_college','college_results']:
        print(table,db.execute('SELECT min(season),max(season),count(distinct season),count(*) FROM '+table).fetchone())

# Two Trono brackets were imported from case-variant filenames. Exclude the
# lowercase copy only when all game evidence agrees; never merge rematches.
RESULTS = """SELECT g.* FROM college_results g WHERE NOT EXISTS (
    SELECT 1 FROM college_results m WHERE g.phase='NCAA' AND m.phase=g.phase
      AND g.file IN ('77_78_ncaa.htm','78_79_ncaa.htm') AND m.file<g.file AND lower(m.file)=g.file
      AND m.season=g.season AND m.day IS NOT DISTINCT FROM g.day
      AND m.team1=g.team1 AND m.team2=g.team2 AND m.score1=g.score1 AND m.score2=g.score2
      AND m.site IS NOT DISTINCT FROM g.site)"""

HISTORICAL_GAMES = f"""WITH labels AS (SELECT slug,min(label) school FROM historical_schools GROUP BY slug)
        SELECT g.season,g.day::VARCHAR,coalesce(a.school,l.school),g.score1,coalesce(b.school,m.school),g.score2,g.phase FROM ({RESULTS}) g
        LEFT JOIN college_standings a ON g.season=a.season AND a.slug=g.team1
        LEFT JOIN college_standings b ON g.season=b.season AND b.slug=g.team2
        LEFT JOIN labels l ON l.slug=g.team1 LEFT JOIN labels m ON m.slug=g.team2 ORDER BY g.day DESC NULLS LAST,g.game"""


def publish(lab,folder,year):
    import json
    import team_home
    years=defaultdict(lambda:{'teams':[],'games':[],'leaders':[],'players':[],'gaps':[]})
    def collect(key,sql):
        for record in lab.sql(sql).fetchall():
            years[record[0]][key].append(record)
    collect('teams',"""SELECT season,school,conference,wins,losses,conf_w,conf_l,ppg,allowed,srs,sos,ap_final
      FROM college_standings ORDER BY season,srs DESC NULLS LAST,school""")
    collect('teams',"""SELECT t.season,r.school,r.conference,sum(t.won::INT),sum((NOT t.won)::INT),NULL,NULL,
        round(avg(team_score),1),round(avg(allowed),1),NULL,NULL,NULL FROM team_context t
        JOIN registry r USING(season,team_id) WHERE t.season=2027 AND r.conference IS NOT NULL GROUP BY ALL ORDER BY 4 DESC,2""")
    collect('games',HISTORICAL_GAMES)
    collect('gaps',"""WITH dates AS (
        SELECT season,game_id,team_id,min(game_date) AS played FROM games
        SEMI JOIN game_gaps USING(season,game_id,team_id) GROUP BY ALL
        HAVING count(DISTINCT game_date)=1)
        SELECT g.season,coalesce(b.game_date,d.played)::VARCHAR,
            coalesce(r.school,'Team #'||g.team_id),g.team_score,g.player_total,g.issue,
            g.game_id::VARCHAR,g.team_id::VARCHAR
        FROM game_gaps g LEFT JOIN team_boxes b USING(season,game_id,team_id)
        LEFT JOIN dates d USING(season,game_id,team_id)
        LEFT JOIN registry r USING(season,team_id)
        ORDER BY g.season,2 DESC NULLS LAST,g.game_id,g.team_id""")
    collect('games',"""WITH matches AS (SELECT season,game_id,min(game_date) day_played,max(season_type) phase FROM team_boxes GROUP BY ALL)
        SELECT t.season,day_played::VARCHAR,coalesce(r.school,'Team #'||t.team_id),team_score,coalesce(o.school,'Team #'||t.opponent_team_id),allowed,
        CASE WHEN phase=3 THEN 'Postseason' WHEN phase=2 THEN 'Regular' END FROM team_context t
        JOIN matches USING(season,game_id) LEFT JOIN registry r USING(season,team_id)
        LEFT JOIN registry o ON o.season=t.season AND o.team_id=t.opponent_team_id WHERE t.team_id<t.opponent_team_id ORDER BY day_played DESC,t.game_id""")
    collect('leaders',"""SELECT season,name,school,label,value FROM college_leaders
        ORDER BY season,CASE metric WHEN 'pts' THEN 1 WHEN 'pts_per_g' THEN 2 ELSE 3 END,label,value DESC,name,ref,school""")
    collect('players',"""SELECT season,name,school,games,points,round(points/games,2),round(rebounds/games,2),round(assists/games,2),provider
        FROM early_college WHERE games>0 AND (team_id<>153 OR provider='Sports Reference') ORDER BY season,points DESC NULLS LAST,ref,team_id,name,school,provider""")
    # A leaderboard is evidence only for its listed metric. Keep it separate from full-season lines.
    collect('players',"""SELECT season,name,school,max(value) FILTER(metric='g'),max(value) FILTER(metric='pts'),
        max(value) FILTER(metric='pts_per_g'),max(value) FILTER(metric='trb_per_g'),max(value) FILTER(metric='ast_per_g'),'Leaders only'
        FROM college_leaders l WHERE NOT EXISTS (SELECT 1 FROM early_college e WHERE e.provider='Sports Reference' AND e.season=l.season AND e.ref=l.ref)
        AND NOT EXISTS (SELECT 1 FROM college_standings c JOIN early_college e USING(season,team_id)
          WHERE c.school=l.school AND c.season=l.season AND e.provider='hoopR')
        GROUP BY season,ref,name,school HAVING count(*) FILTER(metric IN ('pts','pts_per_g','trb_per_g','ast_per_g'))>0
        ORDER BY season,5 DESC NULLS LAST,ref,name,school""")
    collect('players',"""SELECT season,name,team,games,NULL,ppg,rpg,apg,if(season=2027,'Game logs','Pathways')
        FROM players WHERE level='College' AND season>=2008 ORDER BY season,ppg DESC NULLS LAST,player_id,team""")
    years[year]['totals']=team_home.leaders(lab,year)
    for y,items in years.items():
        if not items['teams'] or not items['games']:raise ValueError('Missing season '+str(y))
        payload=json.dumps(items,ensure_ascii=False,allow_nan=False,separators=(',',':')).replace('<',r'\u003c')
        (folder/f'college-{y}.js').write_text(f'window.collegeYears[{y}]={payload};\n',encoding='utf8')
    lab.execute('CREATE TABLE archive_coverage(season INTEGER, college_schools INTEGER, college_games INTEGER, dated_games INTEGER, college_player_rows INTEGER, leaderboard_entries INTEGER)')
    lab.executemany('INSERT INTO archive_coverage VALUES (?,?,?,?,?,?)',[
        (y,len(d['teams']),len(d['games']),sum(g[1] is not None for g in d['games']),len(d['players']),len(d['leaders'])) for y,d in sorted(years.items())])
    lab.execute('''CREATE TABLE season_coverage AS SELECT c.*,n.players AS nba_players,n.teams AS nba_teams,n.games AS nba_games,
        n.log_differences AS nba_player_log_gaps,l.box_games AS nba_games_with_logs
        FROM archive_coverage c JOIN nba_coverage n ON c.season=try_cast(n.season AS INTEGER)
        JOIN (SELECT season,count(distinct game_id) box_games FROM nba_logs GROUP BY season) l ON l.season=c.season ORDER BY c.season''')
    for fmt in ('csv','parquet'):
        lab.execute(f'COPY season_coverage TO ? (FORMAT {fmt})',[str(folder/('season_coverage.'+fmt))])
    return sorted(years,reverse=True)
