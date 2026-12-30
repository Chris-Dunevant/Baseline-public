"""Scouting form comparisons against the release's private program sidecars."""
from qa_review import DashboardCase, payload, scout_minimum
from qa_team_page import tenths


class ScoutForm(DashboardCase):
    def test_choose_pair_and_retry(self):
        p = self.page
        p.set_viewport_size({'width': 1280, 'height': 900})
        p.click('#scout')
        p.fill('#minimum', str(scout_minimum()))
        p.wait_for_selector('#lines tbody button')
        for i in range(4):
            p.locator('#lines tbody button').nth(i).click()
            p.click('#scoutPin')
            p.keyboard.press('Escape')
        p.click('#scoutCount')
        p.click('#scoutForm > summary')
        checks = p.locator('#scoutForm input')
        checks.first.check()
        compare = p.get_by_role('button', name='Compare selected')
        self.assertTrue(compare.is_disabled())
        checks.nth(1).check()
        checks.nth(2).check()
        self.assertTrue(checks.nth(3).is_disabled())
        checks.first.uncheck()
        p.evaluate('''() => {
          const load=homePage.load;
          homePage.load=()=>{homePage.load=load;return Promise.reject(new Error('offline'))};
        }''')
        compare.click()
        cards = p.locator('#scoutForm article')
        cards.nth(1).locator('summary').wait_for()
        cards.first.get_by_role('button', name='Retry', exact=False).click()
        cards.first.locator('summary').wait_for()
        self.assertEqual(cards.count(), 2)
        self.assertEqual(cards.first.bounding_box()['y'], cards.nth(1).bounding_box()['y'])

    def test_shortlist_windows(self):
        p = self.page
        p.click('#scout')
        p.fill('#minimum', str(scout_minimum()))
        p.wait_for_selector('#lines tbody button')
        players = p.evaluate('''rows.slice(0,3).map(r=>[r[SC.name],r[SC.team_id],r[SC.athlete_id]])''')
        for i in range(3):
            p.locator('#lines tbody button').nth(i).click()
            p.click('#scoutPin')
            p.keyboard.press('Escape')
        p.click('#scoutCount')
        self.assertTrue(p.is_visible('#scoutForm > summary'))
        scripts = p.locator('script[src*="program-"]')
        self.assertEqual(scripts.count(), 1)
        p.locator('#scoutForm > summary').press('Enter')
        cards = p.locator('#scoutForm article')
        for i, (name, team, athlete) in enumerate(players):
            games = payload(f'program-{team}.js')['logs'][str(athlete)][:15]
            card = cards.nth(i)
            card.locator('summary').click()
            text = card.inner_text()
            self.assertIn(name, text)
            for label, window in [(f'Last {len(games[:5])}', games[:5]), (f'Prior {len(games[5:])}', games[5:])]:
                mean = tenths(sum(g[4] for g in window) / len(window)) if window else '—'
                unit = 'game' if len(window) == 1 else 'games'
                self.assertIn(f'{label}: {mean} PPG · {len(window)} {unit}', text)
            self.assertEqual('Short sample' in text, len(games) < 15)
            self.assertEqual(card.locator('li').all_inner_texts(),
                             [f'{g[1]} · {g[2]} · {g[4]} PTS' for g in games])
        self.assertFalse(p.evaluate('document.documentElement.scrollWidth > innerWidth'))


if __name__ == '__main__':
    import os
    from pathlib import Path
    import tempfile
    import unittest
    from dashboard_data import template
    from qa_review import OUT

    with tempfile.TemporaryDirectory() as tmp:
        data = (OUT / 'index.html').read_text().split('const data=', 1)[1].split(';\nconst release=', 1)[0]
        preview = Path(tmp) / 'index.html'
        html = template(Path.cwd()).replace('@DATA@', data)
        preview.write_text(html.replace('<title>', f'<base href="{OUT.as_uri()}/"><title>', 1))
        os.environ['REVIEW_URL'] = preview.as_uri()
        unittest.main(module=None, defaultTest='qa_scout_form')
