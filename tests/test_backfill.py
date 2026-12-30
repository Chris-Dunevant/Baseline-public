import unittest
from contextlib import closing
import dev


@unittest.skipUnless((dev.LOCAL.parent/'current.sqlite').is_file(), 'Current-season database is not in this repository')
class Backfill(unittest.TestCase):
    def test_college_archive(self):
        with closing(dev.readonly(dev.LOCAL.parent/'current.sqlite')) as db:
            self.assertIn('college_standings',dev.schema(db))
            for table,last in [('college_standings',2026),('college_results',2004),('college_leaders',2007)]:
                self.assertEqual(db.execute('SELECT DISTINCT season FROM '+table+' ORDER BY season').fetchall(),[(y,) for y in range(1950,last+1)])
            self.assertTrue(db.execute("SELECT 1 FROM college_standings WHERE season=1950 AND team_id=153").fetchone())
            self.assertTrue(db.execute("SELECT 1 FROM college_leaders WHERE season=1950 AND name='Paul Arizin' AND metric='pts' AND value=735").fetchone())
            self.assertFalse(db.execute('SELECT 1 FROM college_results WHERE score1=score2 OR team1=team2').fetchone())

    def test_nba_archive(self):
        with closing(dev.readonly(dev.LOCAL.parent/'current.sqlite')) as db:
            def q(s): return db.execute(s).fetchall()
            self.assertEqual(q('SELECT DISTINCT season FROM nba ORDER BY season'),[(y,) for y in range(1950,2028)])
            self.assertEqual(q('SELECT count(*) FROM nba WHERE season<1997'),[(10750,)])
            self.assertEqual(q('SELECT count(distinct game_id) FROM nba_game WHERE season<1997'),[(32093,)])
            self.assertEqual(q('SELECT count(*) FROM nba_team WHERE season<1997'),[(800,)])
            self.assertEqual(q('SELECT count(*) FROM nba WHERE season=1950 AND (minutes IS NOT NULL OR rebounds IS NOT NULL)'),[(0,)])
            self.assertEqual(q('SELECT count(*) FROM nba_game g JOIN nba_team t USING(season,team) WHERE g.season<1997 GROUP BY season,team HAVING count(*)<>t.games'),[])
            self.assertEqual(q("SELECT count(distinct player_id),sum(points) FROM v_nba_players WHERE name='Michael Jordan' AND season in (1996,1997)"),[(1,4922)])
            self.assertEqual(q('SELECT count(*) FROM nba_appearance WHERE season=1973 AND nba_id=76054'),[(80,)])
            self.assertEqual(q('SELECT min(season) FROM v_nba_players WHERE nba_id=221'),[(1993,)])
            self.assertEqual(q('PRAGMA foreign_key_check'),[])
