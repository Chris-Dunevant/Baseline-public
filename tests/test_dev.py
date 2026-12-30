import sqlite3
import tempfile
import unittest
import dev
from contextlib import closing
from pathlib import Path


class Workspace(unittest.TestCase):
    @unittest.skipUnless(dev.SOURCE.is_file(), 'Source database is not in this repository')
    def test_check_rejects_extra_destination(self):
        import dev
        self.assertTrue(hasattr(dev, 'check'))
        with closing(sqlite3.connect(':memory:')) as db, closing(dev.readonly(dev.SOURCE)) as src:
            src.backup(db)
            dev.check(db)
            db.execute("INSERT INTO portal_move SELECT player_id,season,origin,'Other',source_id FROM portal_move LIMIT 1")
            with self.assertRaisesRegex(ValueError, 'destination'):
                dev.check(db)

    @unittest.skipUnless(dev.SOURCE.is_file(), 'Source database is not in this repository')
    def test_clone_protects_existing_work(self):
        self.assertTrue(Path('dev.py').exists(), 'Missing workspace tool')
        import dev
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'local.sqlite'
            dev.clone(path)
            with closing(sqlite3.connect(path)) as db:
                self.assertEqual(db.execute('SELECT count(*) FROM college').fetchone(), (90739,))
                db.execute('CREATE TABLE experiment(x)')
            with self.assertRaises(FileExistsError):
                dev.clone(path)
            with closing(sqlite3.connect(path)) as db:
                db.execute('SELECT * FROM experiment')
