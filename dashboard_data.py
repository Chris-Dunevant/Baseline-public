"""Separate on-demand research assets from the team-first offline dashboard."""
from collections import defaultdict
import gzip
import json

import dev


def template(root):
    html = (root / 'dashboard.html').read_text(encoding='utf8')
    for name in ('dashboard.js', 'page_links.js', 'transfer_list.js', 'site_search.js', 'scout_board.js', 'team_layout.js', 'nba_games.js', 'nba_metrics.js', 'ledger_views.js', 'nba.html', 'nba.js', 'nba.css', 'home.html', 'game_boxes.js', 'team_rankings.js', 'standings.js', 'home.js', 'home.css'):
        key = 'SCRIPT' if name == 'dashboard.js' else name
        html = html.replace(f'@{key}@', (root / name).read_text(encoding='utf8'))
    # Outside links per NBA club; the check dates and notes stay in the repository.
    links = json.loads((root / 'team_links.json').read_text(encoding='utf8'))['teams']
    return html.replace('@team_links.json@', encode({code: [[x['kind'], x['label'], x['url']] for x in entries]
                                                     for code, entries in links.items()}))


def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(',', ':')).replace('<', r'\u003c')


def career_art(players, year):
    """Historical artwork only; never load the full stats bundle for a logo."""
    fields, rows = players
    season, pid, photo, logo = map(fields.index, ('season','player_id','photo','logo'))
    paths, marks = {}, {}
    for row in rows:
        if row[season] == year:
            continue
        key = f'{row[season]}:{row[pid]}'
        marks[key] = [paths.setdefault(row[i],len(paths)) if row[i] else None for i in (photo,logo)]
    return {'paths':list(paths), 'marks':marks}


def compressed(folder, name):
    # The offline script and served data must describe exactly the same rows.
    prefix, _, body = (folder / f'{name}.js').read_bytes().partition(b'=')
    if not prefix.startswith(b'window.') or not body.endswith(b';\n'):
        raise ValueError('Invalid bundle: ' + name)
    return gzip.compress(body[:-2], compresslevel=6, mtime=0)


def recruit_members(archive, root, totals):
    """Fail closed if the private detail and released cohorts disagree."""
    from collections import Counter
    members = archive.execute((root/'sql/recruit_members.sql').read_text(encoding='utf8')).fetchall()
    counts, drafted, played = Counter(), Counter(), Counter()
    for row in members:
        key = row[:3]
        counts[key] += 1
        drafted[key] += row[7] is not None
        played[key] += row[8] > 0
    expected = {tuple(r[:3]):tuple(r[3:6]) for r in totals}
    if expected != {k:(n,drafted[k],played[k]) for k,n in counts.items()}:
        raise ValueError('Recruit detail does not match the completed cohorts')
    return members


def write_bundle(folder, key, records):
    name = f'bundle-{key}.js'
    (folder/name).write_text(f'window.researchData[{json.dumps(key)}]={encode(records)};\n',encoding='utf8')
    return name


# Appended to each scouting row in this order. Attempts are per appearance and stay empty
# when any appearance lacks a count; round(rate * gp) recovers the exact season total.
SCOUT_FIELDS = ['position', 'ast_to', 'tpa_g', 'fta_g', 'minutes']


def scout_extras(lab):
    return {row[:3]:(row[3],row[4:]) for row in lab.execute('''
        SELECT season,team_id,athlete_id,count(*),
          CASE WHEN count(DISTINCT nullif(athlete_position_abbreviation,'NA'))=1
               THEN min(nullif(athlete_position_abbreviation,'NA')) END,
          CASE WHEN count(assists)=count(*) AND count(turnovers)=count(*)
               THEN round(sum(assists)/nullif(sum(turnovers),0),2) END,
          CASE WHEN count(three_point_field_goals_attempted)=count(*)
               THEN round(avg(three_point_field_goals_attempted),2) END,
          CASE WHEN count(free_throws_attempted)=count(*)
               THEN round(avg(free_throws_attempted),2) END,
          round(sum(minutes))::int
        FROM games GROUP BY season,team_id,athlete_id''').fetchall()}


def extend_scout(rows,extras):
    for row in rows:
        gp,more=extras[row[3],row[22],row[21]]
        if gp!=row[4]:
            raise ValueError('Scouting appearance mismatch')
        yield [*row[:23],*more]


def search_directory(lab, rows):
    latest, names = {}, defaultdict(set)
    for pid,name,year,level,team,*_ in rows:
        names[pid].add(name)
        if pid not in latest or year>latest[pid][1]:
            latest[pid] = (name,year,level,team)
    schools, groups = {}, {}
    for year,tid,label,conf in lab.execute('''SELECT season,team_id,labels,conference FROM registry
            WHERE conference IS NOT NULL AND affiliations=1 ORDER BY season,team_id''').fetchall():
        label_id = schools.setdefault((tid,label),len(schools))
        groups.setdefault(conf,{}).setdefault(year,[]).append(label_id)
    # A player who has changed names is listed under the latest, followed by the earlier one.
    return dict(players=[[pid,*latest[pid],*sorted(names[pid]-{latest[pid][0]})] for pid in sorted(latest)],schools=list(schools),groups=groups)


def career_ids(lab, rows):
    """ESPN numbers for each career, in the order careers first appear. Each number is written as the step from the
    one before, which compresses better, and a shared number adds ':season'."""
    numbers, last = defaultdict(list), 0
    for pid, athlete, season in lab.execute((dev.ROOT/'sql/espn_ids.sql').read_text(encoding='utf8')).fetchall():
        numbers[pid].append((athlete, season))
    entries = []
    for pid in dict.fromkeys(row[0] for row in rows):
        steps = []
        for athlete, season in numbers[pid]:
            steps.append(f'{athlete-last}:{season}' if season else str(athlete-last))
            last = athlete
        entries.append(' '.join(steps))
    return ','.join(entries)


def transfer_files(archive, folder):
    # Keep the same eligible stayers as v_move_comparison; never export class.
    rows = archive.execute("""WITH eligible AS (
        SELECT * FROM v_move_pairs WHERE games_before>=10 AND games_after>=10 AND delta_ppg IS NOT NULL),
        peers AS (SELECT DISTINCT season,class,scoring_band,games_band FROM eligible WHERE NOT moved),
        boxes AS (SELECT player_id,season,team,games,points,minutes/games mpg FROM box_season
                  WHERE player_id IS NOT NULL GROUP BY player_id,season HAVING count(*)=1)
        SELECT e.season,e.player_id,name,origin,destination,games_before,games_after,before_ppg,after_ppg,
               delta_ppg,delta_rpg,delta_apg,a.mpg,b.mpg,p.season IS NOT NULL
        FROM eligible e LEFT JOIN peers p USING(season,class,scoring_band,games_band)
        JOIN player USING(player_id)
        LEFT JOIN boxes a ON a.player_id=e.player_id AND a.season=e.season AND a.team=origin
            AND a.games=games_before AND a.points=round(before_ppg*games_before)
        LEFT JOIN boxes b ON b.player_id=e.player_id AND b.season=e.season+1 AND b.team=destination
            AND b.games=games_after AND b.points=round(after_ppg*games_after)
        WHERE moved ORDER BY e.season,e.player_id""")
    seasons = defaultdict(list)
    for year, *row in rows:
        seasons[year].append(row)
    return [write_bundle(folder, f'moves-{year}', records) for year, records in seasons.items()]


def split(data, folder, archive):
    year = data['release']['year']
    data['release']['schema'] = 2
    assets = transfer_files(archive, folder)

    def bundle(key, records):
        assets.append(write_bundle(folder,key,records))

    bundle('directory',data.pop('directory'))
    bundle('recruits',data.pop('recruitMembers'))

    careers = data.pop('players')
    names = {row[0]: row[1] for row in careers[1]}
    bundle('careers', [*careers, career_art(data['nba']['players'], year), data.pop('careerIds')])
    gaps = data.pop('nbaGaps', [])
    data['nbaGapSeasons'] = sorted({g['season'] for g in gaps}, reverse=True)
    bundle('gaps', gaps)
    logos = data.pop('collegeLogos', [])
    data['collegeLogos'] = [r for r in logos if r[0] == year]
    bundle('logos', [r for r in logos if r[0] != year])
    marks = {(y, t): path for y, t, path in logos}
    seasons, rosters = defaultdict(list), defaultdict(list)
    cols = data['scoutColumns']
    season, team = cols.index('season'), cols.index('team_id')
    for row in data.pop('scout'):
        seasons[row[season]].append(row)
        if row[season] == year:
            rosters[row[team]].append(row)
    data['scoutYears'] = sorted(seasons, reverse=True)
    for y, rows in seasons.items():
        bundle(f'scout-{y}', rows)

    # Keep roster and transfer labels local to the selected team.
    for tid, _ in data['home']['schools']:
        file = folder / f'program-{tid}.js'
        prefix, raw = file.read_text(encoding='utf8').split('=', 1)
        item = json.loads(raw.rstrip(';\n'))
        item['roster'] = rosters[tid]
        for move in item['moves']:
            move.extend((names[move[0]], marks.get((move[1], move[3]))))
        file.write_text(f'{prefix}={encode(item)};\n', encoding='utf8')

    history = {}
    for key, (fields, rows) in data['nba'].items():
        index = fields.index('season')
        history[key] = [row for row in rows if row[index] != year]
        data['nba'][key] = [fields, [row for row in rows if row[index] == year]]
    bundle('pro', history)
    for name in ('bundle-careers', 'bundle-pro', f'nba-{year}'):
        (folder / f'{name}.bin').write_bytes(compressed(folder, name))
        assets.append(name + '.bin')
    data['release']['bundles'] = sorted(assets)
    (folder / 'release.json').write_text(json.dumps(data['release'], indent=2), encoding='utf8')
