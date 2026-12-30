import unittest

import nba_bundle


class CurrentNBA(unittest.TestCase):
    def test_possession_coverage(self):
        import duckdb
        with duckdb.connect() as lab:
            lab.execute("""CREATE TABLE nba_players AS SELECT * FROM (VALUES
                (1,2,90),(2,2,80),(3,2,70),(4,2,0)) p(nba_id,games,poss);
                CREATE TABLE nba_logs AS SELECT * FROM (VALUES
                (1,'a'),(1,'b'),(2,'a'),(2,'b'),(3,'a'),(3,'a'),(4,'a'),(4,'b')) l(nba_id,game_id)""")
            # Player 2 has a supplemental game, player 3 a repeated game.
            lab.execute("""ALTER TABLE nba_players ADD season INT DEFAULT 2027;
                ALTER TABLE nba_logs ADD season INT DEFAULT 2027;
                CREATE TABLE possession_games AS SELECT * FROM (VALUES
                (1,2),(2,1),(3,2),(4,2)) a(player_id,gp)""")
            self.assertEqual(nba_bundle.covered_players(lab, 2027), [1])

    def test_exact_unique_aliases(self):
        game = ['002', 'NYK', 'day', 'BOS', 1, 90, 89]
        old = ['401', 'NY', 'day', 'BOS', 1, 90, 89]
        aliases = nba_bundle.game_aliases
        self.assertEqual(aliases([game], [old]), {'401': '002'})
        for i, value in enumerate(['002', 'DEN', 'other', 'DEN', 0, 88, 88]):
            wrong = old.copy()
            wrong[i] = value
            self.assertEqual(aliases([game], [wrong]), {})
        self.assertEqual(aliases([game, ['003', *game[1:]]], [old]), {})
        self.assertEqual(aliases([game], [old, ['402', *old[1:]]]), {})
        self.assertEqual(aliases([game], [old, [*old[:-1], 88]]), {})
