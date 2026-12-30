"""Two-sided college finals, scoped to the selected lab season."""
from collections import defaultdict
from itertools import groupby
import hashlib
import json


PLAYER = """athlete_id, athlete_display_name, round(minutes*60)::integer, points, rebounds,
    assists, steals, blocks, turnovers, field_goals_made, field_goals_attempted,
    three_point_field_goals_made, three_point_field_goals_attempted,
    free_throws_made, free_throws_attempted"""


def pregame(rows):
    """Win fractions for paired, dated game sides, frozen before each date."""
    records=defaultdict(lambda:[0,0])
    result={}
    dated=[row for row in rows if row[1] and row[3] is not None and row[4] is not None]
    for _,group in groupby(sorted(dated,key=lambda r:r[1]),key=lambda r:r[1]):
        games=list(group)
        for gid,_,tid,_,_ in games:
            w,n=records[tid]
            result[gid,tid]=w/n if n else None
        for _,_,tid,pts,allowed in games:
            records[tid][0]+=pts>allowed
            records[tid][1]+=1
    return result


def periods(team):
    scores=[p.get('displayValue') for p in team.get('linescores',[])]
    if scores and all(isinstance(v,str) and v.isdigit() for v in scores):
        values=list(map(int,scores))
        if sum(values)==int(team['score']):
            return values
    return None


def _enrich(lab, year, sides, players):
    """Use only pinned source rows for matching finals. Never infer DNP from minutes."""
    import current
    pins = json.loads(current.PINS.read_bytes())

    def checked(name):
        path = current.RAW / name
        if hashlib.sha256(path.read_bytes()).hexdigest() != pins[name][1]:
            raise ValueError(f'Changed college pin: {name}')
        return str(path)

    def rows(sql, name):
        return lab.execute(sql, [checked(name), year]).fetchall()

    active = {key for key, pid in players}
    seen = set()

    def add(key, line):
        # Some score-only boxes mark the entire roster DNP. No evidence of participation.
        if key not in active:
            return
        identity = key, line[0]
        if identity in seen:
            raise ValueError(f'Duplicate cached player: {identity}')
        seen.add(identity)
        if line[20]:
            line[2:19] = [None] * 17
        if identity in players and line[2:15] != players[identity][2:15]:
            raise ValueError(f'Conflicting player line: {identity}')
        players[identity] = line

    for game, tid, opp, score, venue, *stats in rows("""
        SELECT game_id, team_id, opponent_team_id, team_score, team_home_away,
               assists, steals, blocks, three_point_field_goals_made,
               three_point_field_goals_attempted, free_throws_made, defensive_rebounds, fouls, points_in_paint
        FROM read_parquet(?) WHERE season=?""", 'mbb-team_box.parquet'):
        side = sides.get((game, tid, opp))
        if side is None:
            continue
        if score != side['pts']:
            raise ValueError(f'Conflicting team score: {game}/{tid}')
        if venue in ('home', 'away'):
            side['venue'] = venue
        for k, v in zip(('ast','stl','blk','tpm','tpa','ftm','drb','pf','paint'), stats, strict=True):
            if v is not None:
                side['totals'][k] = v
    for game, a, b in rows("""
        SELECT game_id, home_id, away_id FROM read_parquet(?) WHERE season=? AND neutral_site
        """, 'mbb-mbb_schedule.parquet'):
        if (game, a, b) in sides:
            sides[game, a, b]['venue'] = sides[game, b, a]['venue'] = 'neutral'
    for game, tid, opp, *line in rows(f"""
        SELECT game_id, team_id, opponent_team_id, {PLAYER}, NULL, offensive_rebounds,
               defensive_rebounds, fouls, starter::boolean, did_not_play::boolean
        FROM read_parquet(?) WHERE season=?""", 'mbb-player_box.parquet'):
        add((game, tid, opp), line)

    for game in sorted({g for g, _, _ in sides}):
        name = f'cbb-{game}.json'
        if name not in pins:
            continue
        with open(checked(name), 'rb') as source:
            detail = json.load(source)
        comp = detail['header']['competitions'][0]
        if int(comp['id']) != game or not comp['status']['type']['completed']:
            raise ValueError(f'Invalid final: {game}')
        box = detail['boxscore']
        for team, other in (comp['competitors'], comp['competitors'][::-1]):
            key = game, int(team['id']), int(other['id'])
            side = sides[key]
            if int(team['score']) != side['pts']:
                raise ValueError(f'Conflicting final: {key}')
            side['venue'] = 'neutral' if comp.get('neutralSite') else team.get('homeAway')
            side['periods']=periods(team)
            report = next(t for t in box['teams'] if t['team']['id'] == team['id'])
            stats = {r['name']: r['displayValue'] for r in report['statistics']}
            for k, label in [('ast','assists'), ('stl','steals'), ('blk','blocks'),
                             ('pf','fouls'), ('drb','defensiveRebounds'), ('paint','pointsInPaint')]:
                if label in stats:
                    side['totals'][k] = int(stats[label])
            for label, made, tried in [('threePointFieldGoals','tpm','tpa'), ('freeThrows','ftm','fta')]:
                shot = stats.get(f'{label}Made-{label}Attempted')
                if shot:
                    side['totals'][made], side['totals'][tried] = map(int, shot.split('-'))
            group = next(p for p in box['players'] if p['team']['id'] == team['id'])['statistics'][0]
            for row in group['athletes']:
                athlete = row['athlete']
                if not athlete.get('id'):
                    continue
                line = [int(athlete['id']), athlete['displayName']]
                if not row['didNotPlay']:
                    s = dict(zip(group['labels'], row['stats'], strict=True))
                    line.append(None if s['MIN'] == '-' else int(s['MIN']) * 60)
                    line.extend(int(s[k]) for k in ('PTS','REB','AST','STL','BLK','TO'))
                    line.extend(int(v) for k in ('FG','3PT','FT') for v in s[k].split('-'))
                    line.extend(int(s[k]) if k in s else None for k in ('+/-','OREB','DREB','PF'))
                else:
                    line.extend([None] * 17)
                add(key, line + [row.get('starter'), row['didNotPlay']])
    if players.keys() - seen:
        raise ValueError('College logs outside pinned coverage')


def attach(lab, year, teams):
    names = dict(lab.execute('SELECT team_id, labels FROM registry WHERE season=?', [year]).fetchall())
    pairs = defaultdict(dict)
    for game, tid, opp, phase, *stats in lab.execute("""
        SELECT game_id, team_id, opponent_team_id, season_type, team_score, field_goals_made,
               field_goals_attempted, free_throws_attempted, total_turnovers, offensive_rebounds,
               total_rebounds FROM team_boxes WHERE season=? ORDER BY game_id, team_id
    """, [year]).fetchall():
        if tid in pairs[game]:
            raise ValueError(f'Duplicate side: {game}/{tid}')
        totals = dict(zip(('pts','fgm','fga','fta','tov','orb','reb'), stats, strict=True))
        side = dict(id=tid, name=names.get(tid), pts=stats[0], venue=None,
                    phase={2: 'Regular season', 3: 'Postseason'}.get(phase), players=[],
                    totals={k: v for k, v in totals.items() if v is not None})
        pairs[game][tid] = (opp, side)

    sides = {}
    for game, pair in pairs.items():
        if len(pair) != 2:
            continue
        for tid, (opp, side) in pair.items():
            if opp != tid and opp in pair and pair[opp][0] == tid:
                sides[game, tid, opp] = side

    records=pregame(lab.execute('''SELECT a.game_id,a.game_date,a.team_id,a.team_score,b.team_score
        FROM team_boxes a JOIN team_boxes b ON a.season=b.season AND a.game_id=b.game_id
        AND a.team_id=b.opponent_team_id AND a.opponent_team_id=b.team_id WHERE a.season=?''',[year]).fetchall())
    players = {}
    for game, tid, opp, name, other, venue, *line in lab.execute(f"""
        SELECT game_id, team_id, opponent_team_id, team_display_name, opponent_team_display_name,
               home_away, {PLAYER}, NULL, NULL, NULL, NULL, starter::boolean, false
        FROM games WHERE season=? ORDER BY game_id, team_id, athlete_id
    """, [year]).fetchall():
        key = game, tid, opp
        if key not in sides:
            continue
        names.setdefault(tid, name)
        names.setdefault(opp, other)
        if venue in ('home', 'away', 'neutral'):
            sides[key]['venue'] = venue
        if (key, line[0]) in players:
            raise ValueError(f'Duplicate player: {key}/{line[0]}')
        players[key, line[0]] = line

    import current
    if year == current.SEASON:
        _enrich(lab, year, sides, players)
    for (key, pid), line in players.items():
        sides[key]['players'].append(line)
    for team in teams.values():
        team['boxes'] = {}
    for (game, tid, opp), side in sides.items():
        side['name'] = names.get(tid) or f'Team #{tid}'
        side['pregame']=records.get((game,tid))
        side['players'].sort(key=lambda p: (p[20] is True, p[19] is not True, p[0]))
        if tid in teams:
            teams[tid]['boxes'][str(game)] = [side, sides[game, opp, tid]]
