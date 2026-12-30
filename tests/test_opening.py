"""The first days of a season: listed teams without a game, and photos of players who have not appeared."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import duckdb

import current
import dev
import nba_bundle
import team_home

DIGEST = 'a'*64


class Photos(unittest.TestCase):
    def test_player_without_a_season_row(self):
        """The photo waits for the player's first game. It never stops the build or borrows another club."""
        with TemporaryDirectory() as temp, closing(sqlite3.connect(':memory:')) as db:
            folder = Path(temp)/'media/2027'
            folder.mkdir(parents=True)
            (folder/'index.json').write_text(json.dumps({key: ['url', DIGEST] for key in ('face-1', 'face-2', 'face-3', 'nba-DEN', 'college-153')}))
            db.executescript('''CREATE TABLE nba_identity(nba_id INTEGER,player_id INTEGER);
                CREATE TABLE nba(player_id INTEGER,season INTEGER,reported_team TEXT);
                CREATE TABLE nba_media(season,team,nba_id,path,source_url,digest);
                CREATE TABLE college_logo(season,team_id,source_label,source_url,year_url,path,digest);
                INSERT INTO nba_identity VALUES(1,11),(2,12);
                INSERT INTO nba VALUES(11,2027,'DEN'),(12,2026,'BOS')''')  # 2 played last season only. 3 is unknown.
            with patch.object(dev, 'ROOT', Path(temp)):
                waiting = current.media(db)
            self.assertEqual(db.execute('SELECT team,nba_id FROM nba_media ORDER BY nba_id').fetchall(), [('DEN', 0), ('DEN', 1)])
            self.assertEqual(waiting, [2, 3])


class ListedTeams(unittest.TestCase):
    def test_registry_adds_only_the_latest_listed_teams(self):
        with duckdb.connect() as lab:
            lab.execute("""CREATE TABLE games AS SELECT * FROM (VALUES
                (2026,1,'Duke','Duke Blue Devils'),(2026,2,'Iowa','Iowa Hawkeyes'),(2027,1,'Duke','Duke Blue Devils'),(2027,9,'Lees','Lees College'))
                t(season,team_id,team_location,team_display_name)""")
            lab.execute("""CREATE TABLE standings AS SELECT * FROM (VALUES
                (2026,1,'ACC','Duke','Duke Blue Devils'),(2026,2,'Big Ten','Iowa','Iowa Hawkeyes'),(2026,3,'Ivy','Yale','Yale Bulldogs'),
                (2027,1,'ACC','Duke','Duke Blue Devils'),(2027,2,'Big 12','Iowa','Iowa Hawkeyes'))
                t(season,team_id,group_name,team_location,team_display_name)""")
            lab.execute('ALTER TABLE games ADD COLUMN game_id INT')
            lab.execute('ALTER TABLE games ADD COLUMN opponent_team_id INT')
            lab.execute('CREATE TABLE schedules(season INT,game_id INT,conference_competition BOOL)')
            lab.execute((dev.ROOT/'sql/scout.sql').read_text(encoding='utf8').split(';')[0])
            rows = lab.execute('SELECT season,team_id,school,labels,conference,previous_observed_conference FROM registry ORDER BY 1,2').fetchall()
        self.assertEqual(rows, [
            (2026, 1, 'Duke', 'Duke Blue Devils', 'ACC', None), (2026, 2, 'Iowa', 'Iowa Hawkeyes', 'Big Ten', None),  # Yale sat 2026 out.
            (2027, 1, 'Duke', 'Duke Blue Devils', 'ACC', 'ACC'), (2027, 2, 'Iowa', 'Iowa Hawkeyes', 'Big 12', 'Big Ten'),
            (2027, 9, 'Lees', 'Lees College', None, None)])

    def test_only_teams_without_any_record_are_unplayed(self):
        with duckdb.connect() as lab:
            lab.execute("CREATE TABLE programs AS SELECT unnest([1,2,3,4,5]) team_id")
            lab.execute("CREATE TABLE games AS SELECT * FROM (VALUES (2027,1),(2026,3)) t(season,team_id)")
            lab.execute("CREATE TABLE team_boxes AS SELECT * FROM (VALUES (2027,1),(2027,2),(2026,3)) t(season,team_id)")
            lab.execute("CREATE TABLE published_records AS SELECT * FROM (VALUES (3,'0-0','0-0'),(4,'1-0','1-0')) t(team_id,record,conference_record)")
            result = team_home.unplayed(lab, 2027)
        self.assertEqual(set(result), {3, 4, 5})  # 2 has a score without player rows, so it must still reconcile.
        self.assertEqual(team_home.peer_metrics(result[3]), [0, 0, None, None, None, None, None, 0, 0, 0, 0, None])
        # ESPN can list a result before its box score reaches the feed.
        self.assertEqual([result[i].get('listed') for i in (3, 4, 5)], [None, '1–0', None])


class Clubs(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.executescript('''CREATE TABLE nba_team(season,team,name,games,wins);
            CREATE TABLE nba_game(season,team);
            CREATE TABLE nba_media(season,team,nba_id,path);
            INSERT INTO nba_team VALUES(2025,'LAC','Los Angeles Clippers',82,40),(2026,'LAC','LA Clippers',82,41),(2026,'DEN','Denver Nuggets',82,50),
              (2027,'DEN','Denver Nuggets',1,1);
            INSERT INTO nba_game VALUES(2027,'DEN');
            INSERT INTO nba_media VALUES(2027,'DEN',0,'den'),(2027,'LAC',0,'lac'),(2027,'DEN',7,'face'),(2026,'SEA',0,'old')''')

    def test_listed_club_without_a_game(self):
        self.assertEqual(nba_bundle.unplayed(self.db), [(2027, 'LAC', 'LA Clippers', 'lac')])

    def test_unverified_club_stops_the_build(self):
        self.db.execute("INSERT INTO nba_media VALUES(2027,'XXX',0,'x')")
        with self.assertRaisesRegex(ValueError, 'XXX'):
            nba_bundle.unplayed(self.db)

    def test_club_with_scores_but_no_totals_is_not_unplayed(self):
        self.db.execute("INSERT INTO nba_game VALUES(2027,'LAC')")
        with self.assertRaisesRegex(ValueError, 'LAC'):
            nba_bundle.unplayed(self.db)


if __name__ == '__main__':
    unittest.main()
