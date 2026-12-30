"""Pinned hoopR NBA regular-season feed; no SQLite writes."""
import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

import duckdb

import dev
import history

REVISION = '634d595f3742ea6d8d8960be14af75dc7bc1418d'
ROOT = ('https://raw.githubusercontent.com/sportsdataverse/hoopR-nba-stats-data/'
        f'{REVISION}/nba_stats/leaguedash/parquet/')
SEASONS = range(1997, 2027)
KINDS = ('player_advanced', 'team_advanced', 'team_base')


def sources():
    """Enumerate the reviewed files without contacting GitHub."""
    pins = json.loads((dev.ROOT / 'nba_feed.json').read_text(encoding='utf8'))
    rows = []
    for season in SEASONS:
        for kind in KINDS:
            filename = f"{kind.replace('_', '_stats_')}_{season}.parquet"
            rows.append(dict(season=season, kind=kind, url=ROOT + filename, digest=pins[filename]))
    return rows


def _cached(source):
    url = source['url']
    return str(history.cached(url.rsplit('/', 1)[1], url, source['digest']))


def _regular(lab, paths):
    return lab.read_parquet(paths).filter(
        "league_id='00' AND season_type='Regular Season' AND per_mode='Totals'")


def _records(relation):
    columns = relation.columns
    return [dict(zip(columns, row)) for row in relation.fetchall()]


# Use published ratings (not the estimated alternatives or differences of rounded values).
ADVANCED = '''off_rating, def_rating, net_rating, pace, poss,
    round(100*ast_pct, 3) AS ast_pct, round(100*reb_pct, 3) AS reb_pct,
    round(100*oreb_pct, 3) AS oreb_pct, round(100*dreb_pct, 3) AS dreb_pct'''


def load(db):
    """Fetch/verify the pinned Parquets and reconcile against a read-only SQLite connection."""
    files = sources()
    paths = {kind: [] for kind in KINDS}
    with ThreadPoolExecutor(max_workers=6) as pool:
        for source, path in zip(files, pool.map(_cached, files)):
            paths[source['kind']].append(path)

    with duckdb.connect() as lab:
        raw_players = _regular(lab, paths['player_advanced'])
        players = _records(lab.sql(f'''SELECT season, player_id AS nba_id, player_name AS name,
            team_id, team_abbreviation AS team, team_count, gp AS games, fgm, fga,
            round(100*usg_pct, 3) AS usage_pct, {ADVANCED}
            FROM raw_players ORDER BY season, nba_id'''))
        reference = db.execute('''SELECT season, nba_id, reported_team, team_count, games, fgm, fga
            FROM nba LEFT JOIN nba_identity USING(player_id) WHERE season BETWEEN ? AND ?''',
            (SEASONS[0], SEASONS[-1]))
        expected = {tuple(row) for row in reference}
        actual = {(p['season'], p['nba_id'], p['team'], p['team_count'], p['games'], p['fgm'], p['fga'])
                  for p in players}
        if actual != expected or len({(p['season'], p['nba_id']) for p in players}) != len(players):
            raise ValueError(f'Player season mismatch: {len(expected - actual)} missing, '
                             f'{len(actual - expected)} unexpected; check duplicate NBA IDs')
        for p in players:
            if p['poss'] == 0:
                for key in ('off_rating', 'def_rating', 'net_rating', 'pace', 'usage_pct',
                            'ast_pct', 'reb_pct', 'oreb_pct', 'dreb_pct'):
                    p[key] = None

        # Team files have IDs and names, but not abbreviations. Only extract the
        # season-specific ID -> code dictionary from players, never their totals.
        base = _regular(lab, paths['team_base'])
        advanced = _regular(lab, paths['team_advanced'])
        teams = _records(lab.sql(f'''WITH codes AS (
                SELECT DISTINCT season, team_id, team_abbreviation AS team FROM raw_players
            ) SELECT season, team, team_id, team_name AS name, gp AS games, w AS wins,
                pts AS points, reb AS rebounds, ast AS assists, stl AS steals, blk AS blocks,
                CAST(tov AS INTEGER) AS turnovers, fgm, fga, fg3_m AS three_pm, fg3_a AS three_pa,
                ftm, fta, {ADVANCED}
            FROM base JOIN advanced USING (season, team_id, team_name, gp, w, l)
            JOIN codes USING (season, team_id) ORDER BY season, team'''))
        codes = {(t['season'], t['team']) for t in teams}
        if (codes != {(p['season'], p['team']) for p in players}
                or not len(codes) == len(teams) == len(base) == len(advanced)
                or len({(t['season'], t['team_id']) for t in teams}) != len(teams)):
            raise ValueError('Missing, conflicting or duplicate season/team keys')
    return dict(players=players, teams=teams, sources=files)


if __name__ == '__main__':
    with closing(dev.readonly(dev.LOCAL)) as db:
        for label, rows in load(db).items():
            print(f'{label}: {len(rows)}')
