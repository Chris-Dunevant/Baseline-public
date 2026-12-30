import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import duckdb

import current
from nba_box_extras import extras


class BoxExtrasTest(unittest.TestCase):
    @unittest.skipUnless((current.RAW / 'player_boxscores.parquet').is_file(), 'No NBA box cache')
    def test_exact_appearance_keys(self):
        with duckdb.connect() as lab:
            lab.execute('''CREATE VIEW nba_logs AS SELECT * FROM (VALUES
                (2027,'0022600399','DEN',203999), (2027,'0022600399','DEN',201942),
                (2027,'0022600399','DEN',1643813), (2027,'0022600399','BOS',203999),
                (2026,'0022600399','DEN',1629661), (2027,'401910159','DEN',203999)
            ) AS logs(season,game_id,team,nba_id)''')
            self.assertEqual(extras(lab, 2027), {
                '0022600399:DEN:203999': [0, 4, 5, True],
                '0022600399:DEN:201942': [0, 4, 2, False],
            })

    @unittest.skipUnless((current.RAW / 'player_boxscores.parquet').is_file(), 'No NBA box cache')
    def test_supplement_fills_only_logged_gaps(self):
        with tempfile.TemporaryDirectory() as folder, duckdb.connect() as lab:
            raw = Path(folder)
            (raw / 'player_boxscores.parquet').symlink_to((current.RAW / 'player_boxscores.parquet').resolve())
            (raw / 'final-nba_extras.json').write_text(json.dumps({
                '401910159:DEN:203999': [1, 2, 3, True],  # Logged from ESPN.
                '401910150:DEN:203999': [9, 9, 9, True],  # Left over from another snapshot.
                '0022600399:DEN:203999': [9, 9, 9, False]}))  # The bulk box wins.
            lab.execute("""CREATE VIEW nba_logs AS SELECT * FROM (VALUES (2027,'0022600399','DEN',203999),
                (2027,'401910159','DEN',203999)) AS logs(season,game_id,team,nba_id)""")
            with patch.object(current, 'RAW', raw):
                self.assertEqual(extras(lab, 2027), {'0022600399:DEN:203999': [0, 4, 5, True], '401910159:DEN:203999': [1, 2, 3, True]})

    def test_unavailable(self):
        self.assertEqual(extras(None, 2026), {})
        with patch.object(current, 'RAW', current.RAW / 'absent'):
            self.assertEqual(extras(None, 2027), {})
