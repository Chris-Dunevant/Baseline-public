import unittest
from nba_bundle import new_gaps


class GapReport(unittest.TestCase):
    def test_new_keys(self):
        old = [dict(season='2027', nba_id='12', kind='player')]
        rows = [dict(season=2027, nba_id=12, kind='player'),
                dict(season=2027, nba_id=34, kind='player')]
        self.assertEqual(new_gaps(old, rows), rows[1:])
        self.assertEqual(new_gaps([{'name': 'legacy'}], rows), None)
