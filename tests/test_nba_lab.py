import sqlite3
import unittest
from contextlib import closing
from tempfile import TemporaryDirectory
from pathlib import Path
import dev
import pipeline


@unittest.skipUnless(dev.SOURCE.is_file(), 'Source database is not in this repository')
class Lab(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.path = Path(temp.name) / 'dev.sqlite'
        dev.clone(cls.path)
        pipeline.migrate(cls.path)

    def test_context(self):
        try:
            import duckdb
        except ImportError:
            self.skipTest('analytics interpreter required')
        import nba_lab
        with closing(sqlite3.connect(self.path)) as db, duckdb.connect() as engine:
            db.execute('PRAGMA foreign_keys=ON')
            inputs = nba_lab.context_files([2026])
            nba_lab.context(db,engine,inputs)
            self.assertEqual(db.execute('SELECT count(*) FROM nba_game').fetchone(), (2460,))
            self.assertFalse(db.execute('SELECT game_id FROM nba_game GROUP BY game_id HAVING sum(home)<>1').fetchone())
            self.assertEqual(db.execute('SELECT count(*),sum(points) FROM v_nba_logs WHERE nba_id=1642843').fetchone(), (70,1473))
            self.assertEqual(db.execute('SELECT count(*) FROM nba_lineup WHERE size=5').fetchone(), (2000,))
            self.assertTrue(db.execute('SELECT count(*) FROM nba_zone WHERE nba_id=1642843').fetchone()[0] >= 4)
            self.assertGreater(db.execute('SELECT touches FROM v_nba_players WHERE nba_id=1642843').fetchone()[0], 100)
            db.rollback()
        with closing(sqlite3.connect(self.path)) as db, duckdb.connect() as engine:
            nba_lab.context(db,engine,nba_lab.context_files([1997,2021]))
            self.assertFalse(db.execute('SELECT 1 FROM nba_profile WHERE season=1997 AND pull_fga IS NOT NULL').fetchone())
            self.assertEqual(db.execute('SELECT count(*) FROM nba_lineup WHERE season=2021').fetchone(),(8000,))
            self.assertFalse(db.execute('SELECT game_id FROM nba_game GROUP BY game_id HAVING sum(home)<>1').fetchone())
            db.rollback()

    def test_invalid_media(self):
        try:
            import duckdb
        except ImportError:
            self.skipTest('analytics interpreter required')
        import nba_lab
        with closing(sqlite3.connect(self.path)) as db:
            for season,team,path in [(2025,'DAL','media/players/a.png'),(2026,'NYK','media/players/a.png'),(2026,'DAL','../photo.png')]:
                with self.assertRaises(ValueError):
                    nba_lab.media_row(db, season, team, 1642843, path, 'https://example.org/photo.png')

    def test_unmatched_feed_rejected(self):
        try:
            import duckdb
        except ImportError:
            self.skipTest('analytics interpreter required')
        import nba_lab
        with closing(sqlite3.connect(self.path)) as db:
            with self.assertRaisesRegex(ValueError,'player'):
                nba_lab.import_feed(db,{'players':[], 'teams':[], 'sources':[]})

    def test_explorer(self):
        with closing(dev.readonly(self.path)) as db:
            self.assertIn('v_nba_players',dev.schema(db))
            self.assertEqual(db.execute('SELECT count(*) FROM v_nba_players').fetchone(),
                             db.execute('SELECT count(*) FROM nba').fetchone())
            self.assertEqual(db.execute('SELECT name,team,points,season FROM v_nba_players WHERE nba_id=1642843').fetchone(),
                             ('Cooper Flagg','DAL',1473,2026))
            self.assertFalse(db.execute('SELECT 1 FROM v_nba_players WHERE three_pa=0 AND three_pct IS NOT NULL').fetchone())
            self.assertFalse(db.execute('SELECT 1 FROM v_nba_players WHERE fga>0 AND abs(efg_pct-100.0*(fgm+0.5*three_pm)/fga)>0.01').fetchone())
