import hashlib
import sqlite3
import unittest
from contextlib import closing

import dev


class Feed(unittest.TestCase):
    def test_pinned_seasons(self):
        self.assertTrue((dev.ROOT / 'nba_feed.py').exists(), 'missing NBA feed')
        import nba_feed
        sources = nba_feed.sources()
        self.assertEqual(len(sources), 90)
        self.assertEqual({(r['season'], r['kind']) for r in sources},
                         {(y, k) for y in range(1997, 2027)
                          for k in ('team_base', 'team_advanced', 'player_advanced')})
        self.assertEqual(len({r['url'] for r in sources}), 90)
        for r in sources:
            self.assertRegex(r['digest'], r'^[0-9a-f]{64}$')
            self.assertIn('/634d595f3742ea6d8d8960be14af75dc7bc1418d/', r['url'])
            filename = r['url'].rsplit('/', 1)[1]
            self.assertEqual(filename, r['kind'].replace('_', '_stats_') + f"_{r['season']}.parquet")
            file = dev.LOCAL.parent / 'raw' / filename
            if file.exists():
                self.assertEqual(hashlib.sha256(file.read_bytes()).hexdigest(), r['digest'])


class CachedFeed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import nba_feed
        raw = dev.LOCAL.parent / 'raw'
        if not dev.LOCAL.exists() or not all((raw / s['url'].split('/')[-1]).exists()
                                            for s in nba_feed.sources()):
            raise unittest.SkipTest('Run nba_feed.py with a local development database first')
        with closing(dev.readonly(dev.LOCAL)) as db:
            cls.data = nba_feed.load(db)
            cls.reference = set(db.execute('''SELECT season,nba_id,reported_team,games,team_count
                FROM nba JOIN nba_identity USING(player_id) WHERE season BETWEEN 1997 AND 2026'''))

    def test_players(self):
        players = self.data['players']
        self.assertEqual(len(players), 14569)
        self.assertEqual({(p['season'], p['nba_id'], p['team'], p['games'], p['team_count'])
                          for p in players}, self.reference)
        lookup = {(p['season'], p['nba_id']): p for p in players}
        self.assertEqual(len(lookup), len(players))
        jordan = lookup[1997, 893]
        self.assertEqual([jordan[k] for k in ('name', 'team', 'off_rating', 'def_rating',
                         'net_rating', 'pace', 'usage_pct', 'poss', 'ast_pct', 'reb_pct')],
                         ['Michael Jordan', 'CHI', 113.9, 100.1, 13.7, 91.48, 32.8, 5928, 20.8, 7.8])
        self.assertEqual(lookup[2026, 2544]['usage_pct'], 26.2)
        self.assertEqual(lookup[1997, 920]['team_count'], 2)
        self.assertEqual(lookup[2010, 201191]['poss'], 0)
        self.assertIsNone(lookup[2010, 201191]['off_rating'])
        self.assertTrue(all(p[k] is None or 0 <= p[k] <= 100 for p in players
                            for k in ('usage_pct', 'ast_pct', 'reb_pct', 'oreb_pct', 'dreb_pct')))

    def test_repeatable_with_sqlite_rows(self):
        import nba_feed
        with closing(dev.readonly(dev.LOCAL)) as db:
            db.row_factory = sqlite3.Row
            self.assertEqual(nba_feed.load(db), self.data)
            self.assertEqual(db.total_changes, 0)

    def test_independent_teams(self):
        import nba_feed
        self.assertEqual(self.data['sources'], nba_feed.sources())
        teams = self.data['teams']
        self.assertEqual(len(teams), 892)
        lookup = {(r['season'], r['team']): r for r in teams}
        self.assertEqual(len(lookup), len(teams))
        self.assertEqual(set(lookup), {(season, team) for season, _, team, *_ in self.reference})
        self.assertEqual(lookup[2006, 'NOK']['name'], 'New Orleans/Oklahoma City Hornets')
        keys = ('name', 'games', 'wins', 'points', 'rebounds', 'assists', 'steals', 'blocks',
                'turnovers', 'fgm', 'fga', 'three_pm', 'three_pa', 'ftm', 'fta', 'off_rating',
                'def_rating', 'net_rating', 'pace', 'poss', 'ast_pct', 'reb_pct')
        self.assertEqual([lookup[1997, 'CHI'][k] for k in keys],
                         ['Chicago Bulls', 82, 69, 8458, 3696, 2142, 717, 332, 1109, 3277, 6923,
                          523, 1403, 1381, 1848, 112.4, 100.7, 11.8, 91.5, 7522, 65.4, 52.4])
        for t in teams:
            self.assertNotIn('nba_id', t)
            self.assertEqual(t['points'], 2*t['fgm'] + t['three_pm'] + t['ftm'])
            self.assertTrue(0 <= t['wins'] <= t['games'])
        for year in range(1997, 2027):
            self.assertEqual(sum(t['games'] - 2*t['wins'] for t in teams if t['season'] == year), 0)
