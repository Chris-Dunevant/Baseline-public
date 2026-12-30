"""Optional NBA box fields from the pinned current-season traditional boxes."""
import hashlib
import json

import current


def extras(lab, year):
    """Bulk boxes by NBA ID, plus the supplement games current.py already matched to NBA players."""
    path = current.RAW / 'player_boxscores.parquet'
    if year != current.SEASON or not path.is_file():
        return {}
    pin = json.loads(current.PINS.read_text()).get(path.name)
    if not pin:
        return {}
    if hashlib.sha256(path.read_bytes()).hexdigest() != pin[1]:
        raise ValueError('Snapshot changed: ' + path.name)

    # Position denotes a start only in this feed. Require five on the source side
    # before interpreting a blank position as a bench appearance.
    rows = lab.execute('''
        WITH boxes AS (
            SELECT *, countif(position IN ('C','F','G')) OVER
                (PARTITION BY season,game_id,team_tricode) AS starters
            FROM read_parquet(?)
            WHERE season=? AND season_type_id='2' AND minutes<>''
        )
        SELECT l.game_id,l.team,l.nba_id,b.rebounds_offensive,b.rebounds_defensive,
               b.fouls_personal,CASE WHEN starters=5 THEN
                   CASE WHEN position IN ('C','F','G') THEN true WHEN position='' THEN false END
               END
        FROM nba_logs l JOIN boxes b ON l.season=b.season AND l.game_id=b.game_id
            AND l.team=b.team_tricode AND l.nba_id=b.person_id
        ORDER BY l.game_id,l.team,l.nba_id
    ''', [str(path), year]).fetchall()
    found = {f'{game}:{team}:{player}': fields for game, team, player, *fields in rows}
    supplement = current.RAW / 'final-nba_extras.json'
    if not supplement.is_file():
        return found
    logged = {':'.join(map(str, key)) for key in lab.execute('SELECT game_id,team,nba_id FROM nba_logs WHERE season=?', [year]).fetchall()}
    return {key: fields for key, fields in json.loads(supplement.read_text()).items() if key in logged} | found
