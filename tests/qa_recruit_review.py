"""Reproduce the recruiting memo against the completed archive only."""
from collections import Counter, defaultdict
from pathlib import Path
import unittest

import dev

ROOT = dev.ROOT


class RecruitReview(unittest.TestCase):
    def setUp(self):
        self.db = dev.readonly(dev.LOCAL)
        self.addCleanup(self.db.close)

    def test_archive(self):
        query = ROOT / 'sql/recruit_review.sql'
        self.assertTrue(query.exists(), 'missing cohort query')
        rows = self.db.execute(query.read_text()).fetchall()
        baseline = self.db.execute('''SELECT class_year, band, recruits, nba_5y
            FROM v_recruit_results WHERE provider='247Sports Composite'
            AND class_year BETWEEN 2006 AND 2020 ORDER BY class_year, band''').fetchall()
        self.assertEqual(len(baseline), 60)
        self.assertEqual([row[:4] for row in rows], baseline)
        totals = defaultdict(Counter)
        for year, band, n, appeared, sustained in rows:
            self.assertTrue(0 <= sustained <= appeared <= n)
            totals[band].update(n=n, appeared=appeared, sustained=sustained)
        chart = []
        for band, counts in totals.items():
            n, any_game, sustained = (counts[k] for k in ('n', 'appeared', 'sustained'))
            pct = 100 * sustained / n
            bar = '█' * round(pct / 2)
            chart.append(f'{band:6}  {bar:37} {pct:4.1f}%  {sustained:3}/{n}  {any_game:3}/{n}')
        print('\n'.join(chart))
        memo = ROOT / 'docs/RECRUIT_REVIEW.md'
        self.assertTrue(memo.exists(), 'missing decision memo')
        self.assertIn('\n'.join(chart), memo.read_text())

    def test_window_and_threshold(self):
        members = self.db.execute('''SELECT player_id, class_year, national_rank FROM v_rankings
            WHERE provider='247Sports Composite' AND class_year BETWEEN 2006 AND 2020
            AND national_rank BETWEEN 1 AND 100''').fetchall()
        self.assertEqual(len(members), 1486)
        self.assertEqual(len({r[0] for r in members}), len(members))
        games = defaultdict(dict)
        years = set()
        for player, end, gp in self.db.execute('''SELECT player_id, season, games FROM nba
                WHERE season BETWEEN 2008 AND 2026 AND games > 0'''):
            self.assertNotIn(end, games[player])
            games[player][end] = gp
            years.add(end)
        self.assertEqual(years, set(range(2008, 2027)))
        blocks = Counter()
        by_band = Counter()
        for player, year, rank in members:
            if sum(games[player].get(y, 0) for y in range(year + 2, year + 7)) >= 100:
                blocks[(year - 2006) // 5, rank > 50] += 1
                by_band[next(k for k in (10, 25, 50, 100) if rank <= k)] += 1
        self.assertEqual(by_band, {10: 110, 25: 90, 50: 63, 100: 51})
        self.assertEqual([blocks[k] for k in sorted(blocks)], [86, 12, 76, 14, 101, 25])
        rows = self.db.execute((ROOT / 'sql/recruit_review.sql').read_text()).fetchall()
        for ceiling, expected in by_band.items():
            self.assertEqual(sum(row[4] for row in rows if int(row[1].split('-')[1]) == ceiling),
                             expected)
        any_game = sum(row[3] for row in rows)
        outside = sum(row[3] for row in rows if row[1] == '51-100')
        memo = (ROOT / 'docs/RECRUIT_REVIEW.md').read_text()
        total = sum(by_band.values())
        self.assertIn(f'{by_band[100]} of {total}** ({100 * by_band[100] / total:.1f}%)', memo)
        self.assertIn(f'{100 * outside / any_game:.1f}%', memo)


if __name__ == '__main__':
    unittest.main()
