import unittest

import duckdb


class CollegeBoxes(unittest.TestCase):
    def test_pregame_record_never_uses_same_day(self):
        import college_game_boxes as boxes
        self.assertTrue(hasattr(boxes,'pregame'))
        rows=[('01','2026-11-01',1,70,60),('02','2026-11-02',1,50,65),
              ('03','2026-11-02',1,70,60),('04','2026-11-03',1,61,62)]
        rates=boxes.pregame(rows)
        self.assertIsNone(rates['01',1])
        self.assertEqual(rates['02',1],1)
        self.assertEqual(rates['03',1],1)
        self.assertEqual(rates['04',1],2/3)
        self.assertEqual(boxes.pregame(rows[:-1])['03',1],1)

    def test_pairs_without_cache(self):
        with duckdb.connect() as lab:
            lab.execute("""
                create view registry as select 2026 season, 1 team_id, 'Home' as labels;
                create view team_boxes as select *, '2025-11-17' game_date, 2 season_type, null field_goals_made,
                    20 field_goals_attempted, 0 free_throws_attempted, null total_turnovers,
                    null offensive_rebounds, null total_rebounds from (values
                    (2026,7,1,2,60),(2026,7,2,1,58),(2026,8,1,2,55),
                    (2025,9,1,2,33),(2025,9,2,1,22)) t(season,game_id,team_id,opponent_team_id,team_score);
                create view games as select 2026 season,7 game_id,1 team_id,2 opponent_team_id,
                    11 athlete_id,'Player' athlete_display_name,'Home' team_display_name,
                    'Visitors' opponent_team_display_name,'home' home_away, null starter,
                    1.5 as minutes,2 points,0 rebounds,null assists,0 steals,1 blocks,2 turnovers,
                    1 field_goals_made,3 field_goals_attempted,0 three_point_field_goals_made,
                    1 three_point_field_goals_attempted,0 free_throws_made,0 free_throws_attempted;
            """)
            teams = {1: {}, 2: {}, 3: {}}
            from college_game_boxes import attach
            attach(lab, 2026, teams)
            self.assertEqual(list(teams[1]['boxes']), ['7'])
            home, away = teams[1]['boxes']['7']
            self.assertEqual(teams[2]['boxes']['7'], [away, home])
            self.assertEqual(teams[3]['boxes'], {})
            self.assertEqual(away['players'], [])
            self.assertEqual(away['name'], 'Visitors')
            self.assertEqual(home['totals'], {'pts': 60, 'fga': 20, 'fta': 0})
            self.assertEqual(home['players'], [[11, 'Player', 90, 2, 0, None, 0, 1, 2,
                1, 3, 0, 1, 0, 0, None, None, None, None, None, False]])
