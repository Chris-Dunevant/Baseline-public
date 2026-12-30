"""Compact, offline-capable NBA payloads. The archive DB and raw media stay private."""
import json
import hashlib
import dev

QUERIES = {key:'SELECT * FROM '+table for key,table in {
    'nba_players':'v_nba_players', 'nba_teams':'v_nba_teams', 'nba_logs':'v_nba_logs',
    'nba_game':'nba_game', 'nba_lineup':'nba_lineup','nba_zone':'nba_zone',
    'nba_file':'nba_file','nba_media':'nba_media'
}.items()}
QUERIES['nba_gaps'] = (dev.ROOT/'sql/nba_gaps.sql').read_text(encoding='utf8')
QUERIES['nba_coverage'] = (dev.ROOT/'sql/nba_coverage.sql').read_text(encoding='utf8')

# The sidecars can be opened as classic scripts over file:// as well as HTTP.
SLICES = {
    'games': 'game_id,team,game_date,opponent,home,points,allowed FROM nba_game',
    'logs': 'game_id,team,nba_id,seconds,points,rebounds,assists,steals,blocks,turnovers,fgm,fga,three_pm,three_pa,ftm,fta,plus_minus FROM nba_appearance',
    'groups': 'team,members,size,games,minutes,poss,off_rating,def_rating,net_rating,pace,round(efg_pct,2),round(ts_pct,2) FROM nba_lineup',
    'zones': 'nba_id,team,zone,fgm,fga FROM nba_zone'
}


def new_gaps(previous, players):
    """Compare identity keys only. Pre-ID reports cannot establish a baseline."""
    if any('nba_id' not in row for row in previous):
        return None
    keys = {(int(row['season']), int(row['nba_id'])) for row in previous if row['kind']=='player'}
    return [row for row in players if (row['season'], row['nba_id']) not in keys]


def copy_art(db,folder,table):
    if table not in ('nba_media','college_logo'):
        raise ValueError(table)
    art = {}
    for path,digest in db.execute('SELECT DISTINCT path,digest FROM '+table):
        image = dev.ROOT/path
        content = image.read_bytes()
        if hashlib.sha256(content).hexdigest()!=digest:
            raise ValueError('Media changed; review and import again: '+path)
        name = 'art-'+digest[:24]+image.suffix
        (folder/name).write_bytes(content)
        art[path] = name
    return art


def game_aliases(games, espn):
    """Only unique home-side matches in both directions can replace a link."""
    from collections import Counter
    from current import CODES

    def unique(rows):
        pairs = [(str(gid), (str(day), CODES.get(team,team), CODES.get(opp,opp), pts, allowed))
                 for gid,team,day,opp,home,pts,allowed in rows if home]
        ids = Counter(gid for gid,_ in pairs)
        keys = Counter(key for _,key in pairs)
        return {key:gid for gid,key in pairs if ids[gid] == keys[key] == 1}

    targets = unique(games)
    existing = {gid for gid,*_ in games}
    return {old:targets[key] for key,old in unique(espn).items()
            if key in targets and old not in existing}


def covered_players(lab, year):
    # Base and advanced are joined on player, team and GP in current.nba.
    # An uncounted supplement adds appearances and totals, but not possessions.
    return [player for player, in lab.execute("""
        SELECT p.nba_id FROM nba_players p JOIN nba_logs l USING(season,nba_id)
        JOIN possession_games a ON a.player_id=p.nba_id AND a.gp=p.games
        WHERE p.season=? AND p.poss>0 GROUP BY p.nba_id,p.games
        HAVING count(*)=p.games AND count(DISTINCT l.game_id)=p.games
        ORDER BY p.nba_id""", [year]).fetchall()]


def add_box_fields(lab,folder,year):
    """Keep positional appearance columns stable for the Lab and offline exports."""
    from nba_box_extras import extras
    from college_game_boxes import pregame,periods
    import current
    fields=extras(lab,year)
    if year==current.SEASON:
        file=folder/f'nba-{year}.js'
        prefix,raw=file.read_text(encoding='utf8').split('=',1)
        payload=json.loads(raw.rstrip(';\n'))
        payload['extras']=fields
        games=payload['games']
        espn=lab.execute("""SELECT game_id,team_abbreviation,game_date,opponent_team_abbreviation,
            team_home_away='home',team_score,opponent_team_score FROM read_parquet(?)
            WHERE season=? AND season_type=2 ORDER BY game_id""",
            [str(current.RAW/'nba-team_box.parquet'),year]).fetchall()
        payload['aliases']=game_aliases(games,espn)
        lab.execute("""CREATE OR REPLACE TEMP TABLE possession_games AS SELECT player_id,gp FROM read_parquet(?)
            WHERE season=? AND season_type='Regular Season' AND league_id='00' AND per_mode='Totals'""",
            [str(current.RAW/'nba-stats-player_stats_advanced.parquet'),year])
        payload['per100']=covered_players(lab,year)
        rates=pregame((gid,day,code,p,a) for gid,code,day,_,_,p,a in games)
        context={f'{gid}:{code}':{'pregame':rate} for (gid,code),rate in rates.items()}
        scores={(gid,code):(p,a) for gid,code,_,_,_,p,a in games}
        for _,gid,side,other,team,_ in current.finals('nba'):
            abbr=side['team']['abbreviation']
            code=current.CODES.get(abbr,abbr)
            if scores[gid,code]!=(int(side['score']),int(other['score'])):
                raise ValueError(f'NBA game context mismatch: {gid}/{code}')
            stats={s['name']:s['displayValue'] for s in team['statistics']}
            entry=context[f'{gid}:{code}']
            entry['periods']=periods(side)
            if 'pointsInPaint' in stats:
                entry['paint']=int(stats['pointsInPaint'])
        payload['context']=context
        encoded=json.dumps(payload,ensure_ascii=False,allow_nan=False,separators=(',',':')).replace('<',r'\u003c')
        file.write_text(f'{prefix}={encoded};\n',encoding='utf8')


def unplayed(db):
    """Clubs in the latest season's reviewed team marks that have no game yet, with their most recent name.

    ESPN's feed supplied the marks under NBA codes; NBA Stats named the same codes in earlier seasons.
    """
    rows=db.execute('''SELECT m.season,m.team,
            (SELECT name FROM nba_team p WHERE p.team=m.team ORDER BY p.season DESC LIMIT 1),m.path,
            EXISTS(SELECT 1 FROM nba_game g WHERE g.season=m.season AND g.team=m.team)
        FROM nba_media m WHERE m.nba_id=0 AND m.season=(SELECT max(season) FROM nba_team)
          AND NOT EXISTS(SELECT 1 FROM nba_team t WHERE t.season=m.season AND t.team=m.team) ORDER BY 2''').fetchall()
    for season,team,name,_,played in rows:
        if not name or played:
            raise ValueError(f'Review NBA club without season totals: {season} {team}')
    return [row[:4] for row in rows]


def build(db,folder):
    art = copy_art(db,folder,'nba_media')
    result = {}
    for name in ('players','teams'):
        cur = db.execute('SELECT * FROM v_nba_'+name+' ORDER BY season DESC, points DESC')
        head = [c[0] for c in cur.description]
        rows = [[art[v] if k in ('photo','logo') and v else round(v,4) if isinstance(v,float) else v
                 for k,v in zip(head,row)] for row in cur]
        if name=='teams':
            # Only games and wins are known. Every other figure stays missing, so averages and ranks ignore these clubs.
            rows += [[dict(season=season,team=team,name=club,games=0,wins=0,logo=art[path]).get(k) for k in head]
                     for season,team,club,path in unplayed(db)]
        result[name] = [head,rows]
    for season, in db.execute('SELECT DISTINCT season FROM nba ORDER BY season'):
        payload = {name:db.execute('SELECT '+q+' WHERE season=?',(season,)).fetchall() for name,q in SLICES.items()}
        encoded = json.dumps(payload,ensure_ascii=False,allow_nan=False,separators=(',',':')).replace('<',r'\u003c')
        (folder/f'nba-{season}.js').write_text(f'window.nbaSeasons[{season}]='+encoded+';\n',encoding='utf8')
    return result
