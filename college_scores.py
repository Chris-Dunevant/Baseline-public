"""Private, content-addressed college finals for same-cutoff release review."""
from datetime import date
import hashlib
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory


NAME='college-scores.json'


def index(rows,release):
    games={}
    for game,day,team,opponent,points in rows:
        if (not isinstance(game,str) or not game or not isinstance(day,str)
                or date.fromisoformat(day).isoformat()!=day or team==opponent
                or any(type(i) is not int or i<=0 for i in (team,opponent))
                or type(points) is not int or points<0):
            raise ValueError(f'Invalid college side: {game}')
        sides=games.setdefault(game,{})
        if team in sides:
            raise ValueError(f'Invalid college duplicate: {game} / {team}')
        sides[team]=(day,opponent,points)
    for game,sides in games.items():
        team=next(iter(sides))
        day,other,points=sides[team]
        if (len(sides)!=2 or other not in sides or sides[other][:2]!=(day,team)
                or sides[other][2]==points):
            raise ValueError(f'Unreconciled college final: {game}')
    if not games or max(row[1] for row in rows)!=release['collegeThrough']:
        raise ValueError('College scores differ from cutoff')
    return games


def snapshot(lab,release):
    year=release['active']
    rows=lab.execute('''SELECT game_id::VARCHAR,game_date::VARCHAR,team_id,opponent_team_id,team_score
        FROM team_boxes WHERE season=? ORDER BY 1,3''',[year]).fetchall()
    index(rows,release)
    return json.dumps(dict(season=year,rows=rows),separators=(',',':')).encode()


def write(lab,folder,release):
    body=snapshot(lab,release)
    (folder/NAME).write_bytes(body)
    return hashlib.sha256(body).hexdigest()


def key(release):
    digest=release.get('collegeScores')
    if not isinstance(digest,str) or not re.fullmatch('[a-f0-9]{64}',digest):
        raise ValueError('Missing or invalid college score digest')
    return digest


def load(path,release):
    expected=key(release)
    if path.is_symlink() or not path.is_file():
        raise ValueError('Missing private college scores: '+path.name)
    body=path.read_bytes()
    if hashlib.sha256(body).hexdigest()!=expected:
        raise ValueError('Changed private college scores')
    record=json.loads(body)
    if record['season']!=release['active']:
        raise ValueError('Wrong college score season')
    return index(record['rows'],release)


def retain(folder,release,archive):
    """Only the live index selects a baseline; rollback selects the prior one."""
    target=archive/(key(release)+'.json')
    archive.mkdir(exist_ok=True,mode=0o700)
    if not target.exists():
        with TemporaryDirectory(dir=archive) as tmp:
            staged=Path(tmp)/NAME
            staged.write_bytes((folder/NAME).read_bytes())
            load(staged,release)
            staged.replace(target)
    load(target,release)
