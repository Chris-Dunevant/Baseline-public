"""Conference records and last-ten form, on a small hand-checked season."""
import unittest

import duckdb

from team_home import conference_totals, leaders, peer_metrics, recent_and_conference


class ConferenceRecords(unittest.TestCase):
    def test_rules(self):
        with duckdb.connect() as lab:
            lab.execute("CREATE TABLE team_context(season INT,game_id INT,team_id INT,won BOOLEAN,team_score INT)")
            lab.execute("CREATE TABLE team_boxes(season INT,game_id INT,team_id INT,game_date DATE)")
            lab.execute("CREATE TABLE schedules(season INT,game_id INT,conference_competition BOOLEAN,neutral_site BOOLEAN,notes_headline VARCHAR)")
            lab.execute("CREATE TABLE published_records(team_id INT,conference_record VARCHAR)")
            # Team 1: eleven games. The oldest is a win that must drop out of the last ten.
            for game in range(1, 12):
                lab.execute('INSERT INTO team_context VALUES (2027,?,1,?,?)', [game, game in (1, 9, 10), 60+game])
                lab.execute('INSERT INTO team_boxes VALUES (2027,?,1,?::DATE)', [game, f'2026-12-{game:02}'])
            lab.execute("""INSERT INTO schedules VALUES (2027,9,true,false,''),(2027,10,true,true,'Players Era 8'),
                (2027,11,true,false,NULL),(2027,8,false,false,''),
                (2027,7,true,true,''),(2027,6,true,false,'America East Playoffs - Final'),(2027,5,true,false,'SEC Tournament - 1st Round')""")
            # Team 2: another season's games must not leak in, and an unscheduled game still counts as form.
            lab.execute("INSERT INTO team_context VALUES (2027,20,2,true,70),(2026,21,2,true,99)")
            lab.execute("INSERT INTO team_boxes VALUES (2027,20,2,'2026-12-01'),(2026,21,2,'2025-12-01')")
            lab.execute("INSERT INTO published_records VALUES (1,'1-2'),(2,'1-0')")
            result = recent_and_conference(lab, 2027)
        self.assertEqual(result[1], dict(scored=66, conf_wins=1, conf_losses=2, last_wins=2, last_games=10, published=None))
        self.assertEqual(result[2], dict(scored=70, conf_wins=0, conf_losses=0, last_wins=1, last_games=1, published='1–0'))
        self.assertEqual(peer_metrics(result[1])[6:], [66, 1, 2, 2, 10, None])

    def test_conference_totals(self):
        """Same games as the record. Rates use only games with possessions, for both sides."""
        with duckdb.connect() as lab:
            lab.execute("""CREATE TABLE schedules AS SELECT 2027 season,* FROM (VALUES (1,true,false,''),(2,true,false,NULL),(3,true,true,''),
                (4,true,true,'Players Era 8'),(5,true,false,'SEC Tournament - 1st Round'),(6,false,false,''),(7,true,false,''))
                t(game_id,conference_competition,neutral_site,notes_headline)""")
            lab.execute("""CREATE TABLE team_context AS SELECT * REPLACE(poss::DOUBLE AS poss,pace::DOUBLE AS pace) FROM (VALUES
                (2027,1,1,true,80,70,64.0125,62.0,41.0),(2027,2,1,false,60,75,70.5,70.5,40.0),
                (2027,3,1,true,90,50,NULL,NULL,NULL),(2027,7,1,true,71,70,60.0,99.0,20.0),  -- no box; a box with short minutes
                (2027,4,1,true,99,1,70.0,70.0,40.0),(2027,5,1,true,99,1,70.0,70.0,40.0),(2027,6,1,true,99,1,70.0,70.0,40.0),
                (2027,8,1,true,99,1,70.0,70.0,40.0),(2026,1,1,true,99,1,70.0,70.0,40.0),
                (2027,3,2,false,50,90,NULL,NULL,NULL),(2027,6,3,false,1,99,70.0,70.0,40.0),
                (2027,7,4,NULL,NULL,71,60.0,60.0,40.0))
                t(season,game_id,team_id,won,team_score,allowed,poss,pace,duration)""")
            # Points, allowed, rated games, their points, allowed and possessions, paced games, pace.
            self.assertEqual(conference_totals(lab, 2027), {1: (301, 265, 3, 211, 215, 194.5125, 2, 66.25), 2: (50, 90, 0, None, None, None, 0, None)})
            self.assertEqual(conference_totals(lab, 2028), {})

    def test_leaders_keep_team_stints_apart(self):
        with duckdb.connect() as lab:
            lab.execute("CREATE TABLE registry(season INT,team_id INT,conference VARCHAR)")
            lab.execute("INSERT INTO registry VALUES (2027,1,'A'),(2027,2,'A'),(2027,3,NULL),(2026,1,'A')")
            lab.execute("""CREATE TABLE appearances AS SELECT * FROM (VALUES
                (2027,1,9,1,'Old Name',DATE '2026-11-01',30.0,10,5,1,1,0,false),(2027,1,9,2,'New Name',DATE '2026-11-05',20.0,20,5,1,0,2,NULL),
                (2027,2,9,3,'New Name',DATE '2026-12-05',10.0,4,1,1,0,0,false),(2027,3,8,4,'Unlisted',DATE '2026-12-05',10.0,4,1,1,0,0,false),
                (2026,1,9,5,'Last Year',DATE '2025-12-05',10.0,99,1,1,0,0,false),
                -- ESPN shows a brief appearance as 0 minutes. Only did_not_play means absent.
                (2027,1,7,1,'Brief',DATE '2026-11-01',0.0,2,0,0,0,0,false),(2027,1,7,2,'Brief',DATE '2026-11-05',NULL,NULL,NULL,NULL,NULL,NULL,true),
                (2027,1,6,1,'Bench',DATE '2026-11-01',NULL,NULL,NULL,NULL,NULL,NULL,true))
                t(season,team_id,athlete_id,game_id,athlete_display_name,game_date,minutes,points,rebounds,assists,steals,blocks,did_not_play)""")
            self.assertEqual(leaders(lab, 2027), [(1, 7, 'Brief', 1, 0, 2, 0, 0, 0, 0), (1, 9, 'New Name', 2, 50, 30, 10, 2, 1, 2), (2, 9, 'New Name', 1, 10, 4, 1, 1, 0, 0)])


if __name__ == '__main__':
    unittest.main()
