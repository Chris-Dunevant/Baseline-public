from qa_review import DashboardCase, payload, release


class NBALinks(DashboardCase):
    def test_replaced_game(self):
        year = release()['active']
        if not year:
            self.skipTest('No provisional season')
        data = payload(f'nba-{year}.js')
        if not data['aliases']:
            self.skipTest('No bulk replacements yet')
        old, game = next(iter(data['aliases'].items()))
        team = next(row[1] for row in data['games'] if row[0] == game)
        p = self.page
        start = p.url
        base = start.split('#')[0] + '#team=nba:' + team + '&game='
        p.goto(base + old)
        p.wait_for_selector('#linkedGame')
        self.assertEqual(p.url, base + game)
        self.assertIn('Game ' + game, p.inner_text('#linkedGame'))
        p.go_back()
        self.assertEqual(p.url, start)
        p.goto(base + 'unknown')
        p.get_by_text('Game unavailable for this team and season.', exact=True).wait_for()
