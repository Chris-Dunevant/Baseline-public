"""Rules for the typical range of a five-game margin change (sql/margin_range.sql)."""
from datetime import date, timedelta
import unittest

import duckdb

import dev

QUERY = (dev.ROOT/'sql/margin_range.sql').read_text(encoding='utf8')


class MarginRange(unittest.TestCase):
    def setUp(self):
        self.db = duckdb.connect()
        self.addCleanup(self.db.close)
        self.db.execute('''CREATE TABLE nba_game(season INT,game_id VARCHAR,team VARCHAR,game_date DATE,points INT,allowed INT);
            CREATE TABLE team_boxes(season INT,game_id INT,team_id INT,game_date DATE,season_type INT);
            CREATE TABLE team_context(season INT,game_id INT,team_id INT,team_score INT,allowed INT);
            CREATE TABLE registry(season INT,team_id INT,affiliations INT)''')

    def nba(self, season, margins, team='AAA'):
        for i, m in enumerate(margins):
            self.db.execute('INSERT INTO nba_game VALUES (?,?,?,?,?,100)',
                            [season, f'{season}{i:03}', team, date(season-1, 11, 1)+timedelta(i), 100+m])

    def college(self, season, margins, team=1, phase=2, listed=1, first=0):
        if not first:
            self.db.execute('INSERT INTO registry VALUES (?,?,?)', [season, team, listed])
        for i, m in enumerate(margins, first):
            self.db.execute('INSERT INTO team_boxes VALUES (?,?,?,?,?)', [season, i, team, date(season-1, 11, 1)+timedelta(i), phase])
            self.db.execute('INSERT INTO team_context VALUES (?,?,?,?,100)', [season, i, team, 100+m])

    def ranges(self, completed=2026):
        return self.db.execute(QUERY, {'completed': completed}).fetchall()

    def test_blocks_skip_a_rotating_start(self):
        """The only team of 2026 starts after (1 + 2026) % 10 = 7 games, then compares five with the next five."""
        self.nba(2026, [50]*7 + [0]*5 + [8]*5 + [90]*9)
        self.assertEqual(self.ranges(), [('nba', 10, 8.0, 2026, 2026, 1)])

    def test_ten_completed_seasons_only(self):
        for season in (2016, 2017, 2026, 2027):
            self.nba(season, [0]*22)
        self.assertEqual(self.ranges()[0][3:], (2017, 2026, 2))

    def test_windows_never_cross_seasons(self):
        self.nba(2025, [0]*9)
        self.nba(2026, [30]*9)
        self.assertEqual(self.ranges(), [])

    def test_college_uses_listed_teams_and_the_regular_season(self):
        self.college(2026, [0]*17, listed=None)
        self.college(2025, [0]*11)
        self.college(2025, [40]*10, team=1, phase=3, first=11)
        self.assertEqual(self.ranges(), [])

    def test_college_splits_after_twenty_games(self):
        """Team 1 of 2026 has blocks ending at games 17 and 27."""
        self.college(2026, [0]*7 + [0]*5 + [14]*5 + [0]*5 + [-6]*5)
        self.assertEqual(self.ranges(), [('college', 10, 14.0, 2026, 2026, 1), ('college', 21, 6.0, 2026, 2026, 1)])

    def test_direction_is_ignored_and_the_eightieth_percentile_kept(self):
        for i, size in enumerate((1, -2, 3, -4, 5, 6)):
            self.nba(2026, [0]*19, team=f'T{i}')
            self.db.execute("UPDATE nba_game SET points=points+? WHERE team=? AND game_date>=?",
                            [size, f'T{i}', date(2025, 11, 1)+timedelta((i+7) % 10+5)])
        self.assertEqual(self.ranges()[0][2], 5.0)


if __name__ == '__main__':
    unittest.main()
