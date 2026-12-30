import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
import dev


@unittest.skipUnless(dev.SOURCE.is_file(), 'Source database is not in this repository')
class Pipeline(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'dev.sqlite'
        dev.clone(self.path)

    def test_import(self):
        import pipeline as p
        self.assertTrue(hasattr(p, 'ingest'))
        p.migrate(self.path)
        file = self.path.with_name('timeline.csv')
        header = 'player_id,season,kind,event_date,detail,source_title,source_url\n'
        row = '52111,2025,commitment,2025-01-01,test,Fixture,https://example.org/test\n'
        file.write_text(header + row, encoding='utf8')
        p.ingest(self.path, file, False)
        with closing(dev.readonly(self.path)) as db:
            self.assertEqual(db.execute('select count(*) from timeline').fetchone(), (0,))
        p.ingest(self.path, file, True)
        with self.assertRaises(ValueError):
            p.ingest(self.path, file, True)
        file.write_text(header + row.replace('01-01','01-02') + row, encoding='utf8')
        with self.assertRaises(sqlite3.IntegrityError):
            p.ingest(self.path, file, True)
        with closing(dev.readonly(self.path)) as db:
            self.assertEqual(db.execute('select count(*) from timeline').fetchone(), (1,))
            self.assertEqual(db.execute('select count(*) from import_log').fetchone(), (1,))

    def test_upgrade(self):
        self.assertTrue((dev.ROOT / 'pipeline.py').exists(), 'missing migration runner')
        import pipeline as p
        backup = p.migrate(self.path)
        self.assertIsNone(p.migrate(self.path))
        with closing(dev.readonly(self.path)) as db:
            self.assertEqual(db.execute('pragma user_version').fetchone(), (8,))
            # Without the hint SQLite can scan every box season for each college row.
            plan = ' '.join(row[3] for row in db.execute('EXPLAIN QUERY PLAN SELECT * FROM v_reconcile'))
            self.assertIn('INDEX box_candidate', plan)
            self.assertEqual(db.execute('SELECT count(*) FROM v_box_candidates').fetchone(), (0,))
            self.assertEqual(db.execute('SELECT count(*),sum(flagged) FROM v_reconcile').fetchone(), (90739,29043))
            self.assertEqual(db.execute('SELECT count(*) FROM v_shooting').fetchone(), (105308,))
            self.assertFalse(db.execute('SELECT 1 FROM v_shooting WHERE fga=0 AND efg_pct IS NOT NULL').fetchone())
            self.assertFalse(db.execute('SELECT 1 FROM v_recruit_results WHERE drafted_5y>recruits OR nba_5y>recruits').fetchone())
            self.assertEqual(db.execute('SELECT count(*) FROM v_move_pairs WHERE moved=1').fetchone(), db.execute('SELECT count(*) FROM college c JOIN college n ON n.player_id=c.player_id AND n.season=c.season+1 WHERE c.school<>n.school').fetchone())
            self.assertEqual(db.execute('select count(*) from v_player_ids where provider=\'NBA\'').fetchone(), db.execute('select count(*) from nba_identity').fetchone())
            self.assertEqual(db.execute('select count(*) from v_college_team').fetchone(), (90739,))
            self.assertEqual(db.execute("select count(*) from v_events where kind='degree'").fetchone(), (39,))
            self.assertTrue(db.execute('select * from v_quality limit 1').fetchone())
        dest = self.path.with_name('restore.sqlite')
        p.recover(backup, dest)
        with closing(dev.readonly(dest)) as db:
            self.assertEqual(db.execute('pragma user_version').fetchone(), (1,))
        with self.assertRaises(FileExistsError):
            p.recover(backup, dest)
