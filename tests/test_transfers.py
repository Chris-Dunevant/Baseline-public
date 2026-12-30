import json
import statistics
import tempfile
import unittest
from pathlib import Path

import dashboard_data
import dev
from publish_nba import files


class Transfers(unittest.TestCase):
    @unittest.skipUnless(dev.LOCAL.is_file(), 'Working database is not in this repository')
    def test_season_exports(self):
        with dev.readonly(dev.LOCAL) as db, tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            seasons = db.execute('SELECT * FROM v_move_comparison').fetchall()
            exported = dashboard_data.transfer_files(db, folder)
            self.assertEqual(set(exported), {f'bundle-moves-{s[0]}.js' for s in seasons})
            for year, count, matched, raw, _, rebounds, assists in seasons:
                with self.subTest(year=year):
                    text = (folder/f'bundle-moves-{year}.js').read_text()
                    rows = json.loads(text.split('=', 1)[1].rstrip(';\n'))
                    self.assertEqual(len(rows), count)
                    self.assertEqual(sum(r[-1] for r in rows), matched)
                    for col, mean in [(8, raw), (9, rebounds), (10, assists)]:
                        self.assertEqual(round(statistics.mean(r[col] for r in rows if r[col] is not None), 3), mean)
                    expected = db.execute("""SELECT a.player_id,p.name,a.school,b.school,a.games,b.games,a.ppg,b.ppg
                        FROM college a JOIN college b ON a.player_id=b.player_id AND b.season=a.season+1
                        JOIN player p ON p.player_id=a.player_id WHERE a.season=? AND a.school<>b.school
                        AND min(a.games,b.games)>=10 AND a.ppg IS NOT NULL AND b.ppg IS NOT NULL
                        ORDER BY a.player_id""", (year,)).fetchall()
                    self.assertEqual([tuple(r[:8]) for r in rows], expected)

    def test_transfer_allowlist(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for name in ('bundle-moves-2025.js', 'bundle-moves-20.js', 'bundle-moves-2025.bin'):
                (folder/name).touch()
            self.assertEqual([p.name for p in files(folder)], ['bundle-moves-2025.js'])
