"""Offline checks for the college school → hoopR team crosswalk."""
import csv
import unittest
from contextlib import closing

import dev


CROSSWALK = dev.ROOT / 'media/college_teams.csv'
LAB = dev.LOCAL.parent / 'research/lab.duckdb'


@unittest.skipUnless(CROSSWALK.is_file(), 'Team crosswalk is not in this repository')
class CollegeTeams(unittest.TestCase):
    def setUp(self):
        self.assertTrue(CROSSWALK.is_file(), 'Missing college team crosswalk')
        with CROSSWALK.open(encoding='utf-8', newline='') as f:
            rows = csv.reader(f)
            self.assertEqual(next(rows), ['school', 'team_id', 'labels'])
            self.rows = list(rows)

    @unittest.skipUnless(dev.LOCAL.is_file(), 'No development DB')
    def test_exact_pathway_coverage(self):
        with closing(dev.readonly(dev.LOCAL)) as db:
            expected = [s for s, in db.execute('SELECT DISTINCT school FROM college')]
        self.assertCountEqual([s for s, _, _ in self.rows if s], expected)

    @unittest.skipUnless(LAB.is_file(), 'No scouting lab')
    def test_scout_coverage_and_registry_labels(self):
        import duckdb
        with duckdb.connect(str(LAB), read_only=True) as db:
            scouts = {i for i, in db.execute('SELECT DISTINCT team_id FROM scouting WHERE gp >= 10').fetchall()}
            labels = set(db.execute('SELECT DISTINCT team_id, labels FROM registry').fetchall())
        pathways = {int(i) for s, i, _ in self.rows if s}
        self.assertCountEqual([int(i) for _, i, _ in self.rows], scouts | pathways)
        for _, i, label in self.rows:
            self.assertIn((int(i), label), labels)

    def test_unambiguous_keys(self):
        ids, schools = set(), set()
        for school, team_id, label in self.rows:
            self.assertRegex(team_id, r'^[1-9][0-9]*$')
            self.assertNotIn(team_id, ids)
            ids.add(team_id)
            self.assertTrue(label.strip())
            if school:
                self.assertNotIn(school.casefold(), schools)
                schools.add(school.casefold())
        self.assertEqual(len(schools), 370)

    def test_similar_names_and_historical_programs(self):
        by_school = {s: int(i) for s, i, _ in self.rows if s}
        for school, expected in {
            'Miami FL': 2390, 'Miami OH': 193, 'Penn': 219, 'Penn St.': 213,
            'Saint Francis': 2598, 'St. Francis NY': 2597, 'St. Thomas': 2900,
            'Loyola Chicago': 2350, 'Loyola Marymount': 2351, 'Loyola MD': 2352,
            'USC': 30, 'USC Upstate': 2908, 'South Carolina': 2579,
            'IU Indy': 85, 'Purdue Fort Wayne': 2870, 'UMKC': 140, 'LIU': 112358,
            'East Texas A&M': 2837, 'Texas A&M Corpus Chris': 357, 'Texas A&M': 245,
            'Queens': 2511, 'Centenary': 2113, 'Winston Salem St.': 2736,
            'Savannah St.': 2542, 'Hartford': 42,
        }.items():
            with self.subTest(school=school):
                self.assertEqual(by_school.get(school), expected)
        by_id = {int(i): (s, label) for s, i, label in self.rows}
        for team_id in (3117, 111946):
            self.assertEqual(by_id[team_id], ('', 'Carver College Cougars'))
        self.assertEqual(by_id[2598][1], 'St. Francis (PA) Red Flash')
        self.assertEqual(by_id[3249][1], 'University of Saint Katherine Firebirds')
