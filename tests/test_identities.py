"""Reviewed player corrections, the same-day check and conference labels."""
from contextlib import closing
from pathlib import Path
import shutil
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import duckdb
import current
import dev
import pipeline
import research

# Old number, its remaining schools, corrected number, its schools, ESPN number of the moved seasons.
MOVED = [
    (66063, 'South Carolina', 48780, 'North Texas,McNeese St.,Texas Southern', 4897771),
    (72134, 'Denver,New Orleans', 75808, 'Mississippi Valley St.', 4597906),
    (37020, 'Hofstra', 10005426, 'Loyola MD', 3130568),
    (49716, 'Winston Salem St.', 10005427, 'Mississippi Valley St.', 37647),
    (66268, 'N.C. State,North Carolina A&T', 10005428, 'Furman', 5107367),
    (34620, 'Arizona St.,LIU', 10005429, 'The Citadel', 3137157),
    (15883, 'Oklahoma', 10005430, 'UAB', 66781),
    (42069, 'Columbia', 10005431, 'Tennessee Martin', 3138566),
    (16925, 'Memphis', 10005432, 'Oral Roberts', 3913222),
    (31475, 'Florida,South Dakota St.', 10005433, 'Weber St.', 42804),
    (67572, "Mount St. Mary's,UT Rio Grande Valley,Southern Illinois,New Mexico St.", 10005434, 'Kansas,Stephen F. Austin', 4397015),
    (18997, 'Murray St.', 10005435, 'Green Bay', 51138),
    (104, 'Maryland Eastern Shore', 10005436, 'Jackson St.', 34719),
    (12422, 'Boston University,Norfolk St.', 10005437, 'Memphis', 46965),
    (22505, 'Texas Southern', 10005438, 'N.C. State', 61008),
    (38006, 'Delaware', 10005439, 'East Tennessee St.', 3151457),
    (2615, 'Lafayette', 10005440, 'Southeastern Louisiana', 40651),
]
TOUCHED = {i for old, _, new, *_ in MOVED for i in (old, new)}


@unittest.skipUnless(dev.SOURCE.is_file(), 'Source database is not in this repository')
class Corrections(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        root = Path(folder.name)
        path = root/'dev.sqlite'
        dev.clone(path)
        # Stop at version 7 and link one box season, as the working database has them.
        (root/'migrations').mkdir()
        for file in sorted((dev.ROOT/'migrations').glob('00[2-7]_*.sql')):
            shutil.copy(file, root/'migrations')
        with patch.object(dev, 'ROOT', root):
            pipeline.migrate(path)
        with closing(sqlite3.connect(path)) as db:
            source = db.execute('SELECT min(source_id) FROM source').fetchone()[0]
            db.execute("INSERT INTO box_file VALUES(2022,'fixture',?,58)", (source,))
            db.executemany("INSERT INTO box_season VALUES(2022,?,?,?,29,177,623,66063)",
                           [(4897771, 'Texas Southern', 'AJ Lawson')])
            db.commit()
            cls.before = cls.read(db)
        cls.old = root/'version7.sqlite'
        shutil.copy(path, cls.old)
        pipeline.migrate(path)
        cls.path = path
        cls.db = dev.readonly(path)
        cls.addClassCleanup(cls.db.close)
        cls.after = cls.read(cls.db)

    @staticmethod
    def read(db):
        tables = [t for t, in db.execute("SELECT name FROM sqlite_schema WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        return {t: ([c[1] for c in db.execute(f'PRAGMA table_info({t})')], db.execute(f'SELECT * FROM {t}').fetchall()) for t in tables}

    def schools(self, pid):
        return ','.join(dict.fromkeys(s for s, in self.db.execute(
            'SELECT school FROM college WHERE player_id=? ORDER BY season', (pid,))))

    def test_each_person_has_only_their_schools(self):
        for old, kept, new, moved, _ in MOVED:
            with self.subTest(player=old):
                self.assertEqual(self.schools(old), kept)
                self.assertEqual(self.schools(new), moved)
                for pid in (old, new):
                    self.assertFalse(self.db.execute('''SELECT 1 FROM college_roster r WHERE player_id=? AND games>0 AND NOT EXISTS
                        (SELECT 1 FROM college c WHERE c.player_id=r.player_id AND c.school=r.school)''', (pid,)).fetchone())

    def test_nba_career_follows_the_south_carolina_player(self):
        self.assertEqual(self.db.execute('SELECT player_id FROM nba_identity WHERE nba_id=1630639').fetchall(), [(66063,)])
        for table in ('nba', 'combine'):
            ids = [i for i, in self.db.execute(f'SELECT DISTINCT player_id FROM {table} WHERE player_id IN (48780,66063)')]
            self.assertEqual(ids, [66063], table)

    def test_box_link_moves_with_its_season(self):
        self.assertEqual(self.db.execute('SELECT player_id FROM box_season').fetchall(), [(48780,)])

    def test_every_correction_has_sourced_evidence(self):
        expected = {('hoopR', str(espn), old, 'rejected') for old, _, _, _, espn in MOVED}
        expected |= {('NBA', '1630639', 48780, 'rejected'), ('NBA', '1630639', 66063, 'confirmed')}
        rows = self.db.execute('SELECT provider,external_id,player_id,verdict,note FROM identity_review').fetchall()
        self.assertEqual({r[:4] for r in rows}, expected)
        for *_, note in rows:
            self.assertRegex(note, r'https://')

    def test_only_reviewed_players_change(self):
        self.assertEqual(self.before.keys(), self.after.keys())
        for table, (columns, rows) in self.before.items():
            if table in ('migration', 'identity_review'):
                continue
            _, now = self.after[table]
            if 'player_id' not in columns:
                self.assertEqual(rows, now, table)
                continue
            i = columns.index('player_id')
            self.assertCountEqual([r for r in rows if r[i] not in TOUCHED], [r for r in now if r[i] not in TOUCHED], table)
            if table != 'player':
                # The same facts, under a corrected number.
                self.assertCountEqual([r[:i]+r[i+1:] for r in rows], [r[:i]+r[i+1:] for r in now], table)
        self.assertEqual(len(self.after['player'][1]), len(self.before['player'][1])+15)


    def test_a_build_refuses_corrected_players_beside_an_uncorrected_archive(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(dev, 'LOCAL', self.old), \
                patch.object(current, 'DB', self.path), patch.object(current, 'build', return_value={}), \
                patch.object(current, 'PINS', self.path), patch.object(current, 'RAW', Path(folder)):
            (Path(folder)/'mbb-player_box.parquet').touch()
            with self.assertRaisesRegex(ValueError, 'Migrate first'):
                research.build(Path(folder))


class SameDay(unittest.TestCase):
    """People: 1 joins two players, 2 is one player, 3 and 4 share one mixed ESPN number."""
    COLLEGE = [(1, 2015, 'Hofstra', 10), (1, 2018, 'Loyola MD', 20), (2, 2015, 'Hofstra', 10), (2, 2016, 'Loyola MD', 20),
               (3, 2020, 'McNeese St.', 30), (4, 2020, 'South Carolina', 40)]
    NAMES = {1: 'Andre Walker', 2: 'José Díaz', 3: 'A.J. Lawson', 4: 'AJ Lawson'}
    GAMES = [(2015, 10, 501, 'Andre Walker', '2014-11-14'), (2015, 20, 502, 'Andre Walker', '2014-11-14'),
             (2018, 20, 502, 'Andre Walker', '2017-11-10'),
             (2015, 10, 503, 'Jose Diaz', '2014-11-14'), (2016, 20, 503, 'Jose Diaz', '2015-11-14'),
             (2020, 30, 504, 'A.J. Lawson', '2019-11-06'), (2020, 40, 504, 'A.J. Lawson', '2019-11-06')]

    def lab(self, skip=None):
        lab = duckdb.connect()
        self.addCleanup(lab.close)
        lab.execute('CREATE TABLE college_media(player_id BIGINT,season BIGINT,school VARCHAR,team_id BIGINT)')
        lab.execute('CREATE TABLE players(player_id BIGINT,name VARCHAR)')
        lab.execute('CREATE TABLE games(season BIGINT,team_id BIGINT,athlete_id BIGINT,athlete_display_name VARCHAR,game_date DATE)')
        lab.executemany('INSERT INTO college_media VALUES(?,?,?,?)', [r for r in self.COLLEGE if r[0] != skip])
        lab.executemany('INSERT INTO players VALUES(?,?)', list(self.NAMES.items()))
        lab.executemany('INSERT INTO games VALUES(?,?,?,?,?)', self.GAMES)
        return lab

    def test_two_schools_on_one_date_stop_the_build(self):
        with self.assertRaisesRegex(ValueError, r'two schools on one date.*1 Andre Walker'):
            research.check_same_day(self.lab())

    def test_a_transfer_and_a_shared_espn_number_pass_and_are_reported(self):
        self.assertEqual(research.check_same_day(self.lab(skip=1)), [(504, 'A.J. Lawson', 1)])

    def test_espn_ids_name_one_career(self):
        """One career can have several numbers. A number two careers share needs a season only one of them has."""
        import dashboard_data
        rows = [(pid,) for pid in self.NAMES]
        lab = self.lab()
        # 1 played as 501 and 502, and 2 as 503. 3 and 4 share 504 in one season, so neither has it.
        self.assertEqual(dashboard_data.career_ids(lab, rows), '501 1,1,,')
        # A second career on 502, in another season, needs the season as well.
        lab.execute("INSERT INTO players VALUES(5,'Andre Walker')")
        lab.execute("INSERT INTO college_media VALUES(5,2019,'Loyola MD',20)")
        lab.execute("INSERT INTO games VALUES(2019,20,502,'Andre Walker','2018-11-10')")
        self.assertEqual(dashboard_data.career_ids(lab, rows+[(5,), (5,)]), '501 1:2018,1,,,-1:2019')
        # Two numbers with one name at one school that season: neither is verified.
        lab.execute("INSERT INTO games VALUES(2019,20,505,'Andre Walker','2018-11-12')")
        self.assertEqual(dashboard_data.career_ids(lab, rows+[(5,)]), '501 1:2018,1,,,')


class Conferences(unittest.TestCase):
    def test_an_event_listing_is_not_a_second_conference(self):
        lab = duckdb.connect()
        self.addCleanup(lab.close)
        lab.execute('CREATE TABLE games(season INT,team_id INT,team_location VARCHAR,team_display_name VARCHAR)')
        lab.execute('CREATE TABLE standings(season INT,team_id INT,group_name VARCHAR,team_location VARCHAR,team_display_name VARCHAR)')
        lab.execute('CREATE TABLE schedules(season INT,game_id INT,conference_competition BOOL)')
        lab.execute('ALTER TABLE games ADD COLUMN game_id INT')
        lab.execute('ALTER TABLE games ADD COLUMN opponent_team_id INT')
        # 1-2 are Big East, 3-4 Big 12, 5-6 have two groups that their games cannot separate, 7 has not played.
        groups = {'Big East': (1, 2), 'Big 12': (3, 4, 7), 'Crown': (1, 3), 'Old': (5, 6), 'New': (5, 6)}
        lab.executemany("INSERT INTO standings VALUES(2026,?,?,'','')", [(t, g) for g, teams in groups.items() for t in teams])
        for game, (a, b, league) in enumerate([(1, 2, True), (3, 4, True), (1, 3, False), (5, 6, True)]):
            lab.execute('INSERT INTO schedules VALUES(2026,?,?)', (game, league))
            lab.executemany("INSERT INTO games VALUES(2026,?,'','',?,?)", [(a, game, b), (b, game, a)])
        lab.execute((dev.ROOT/'sql/scout.sql').read_text().split('CREATE TABLE team_context')[0])
        self.assertEqual(lab.execute('SELECT team_id,conference,affiliations FROM registry ORDER BY 1').fetchall(),
                         [(1, 'Big East', 1), (2, 'Big East', 1), (3, 'Big 12', 1), (4, 'Big 12', 1),
                          (5, None, 2), (6, None, 2), (7, 'Big 12', 1)])


if __name__ == '__main__':
    unittest.main()
