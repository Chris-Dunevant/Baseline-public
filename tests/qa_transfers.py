"""Completed transfer seasons, including the offline and failed-download paths."""
import csv
from qa_review import DashboardCase, OUT, lab


class Transfers(DashboardCase):
    def open_list(self):
        p = self.page
        self.seasons = lab('SELECT season,paired_movers,matched_movers FROM moves ORDER BY season DESC')
        self.requests = []
        p.on('request', lambda req: self.requests.append(req.url) if 'bundle-moves-' in req.url else None)
        p.evaluate("location.hash='view=transfers'")
        p.wait_for_selector('#lines tbody')
        self.assertEqual(self.requests, [])
        self.assertEqual(p.locator('#transferList summary').count(), 1)
        p.click('#transferList summary')
        self.rows = p.locator('#transferRows tbody tr')
        return p

    def test_filters_sort_csv(self):
        p = self.open_list()
        year, count, matched = self.seasons[0]
        self.rows.first.wait_for()
        self.assertEqual(self.rows.count(), count)
        self.assertEqual(self.rows.get_by_text('Unmatched', exact=True).count(), count-matched)
        self.assertEqual(p.input_value('#transferYear'), str(year))
        self.assertEqual(len(self.requests), 1)
        year, count, _ = self.seasons[1]
        p.select_option('#transferYear', str(year))
        p.wait_for_selector(f'#transferRows table[data-year="{year}"]')
        self.assertEqual(self.rows.count(), count)
        pairs = lab("""SELECT origin,destination,delta_ppg FROM pairs WHERE moved AND season=?
                    AND games_before>=10 AND games_after>=10 AND delta_ppg IS NOT NULL""", year)
        school = max(sorted(set(a for a,b,d in pairs) & set(b for a,b,d in pairs)),
                     key=lambda s: sum(s==b and d>=0 for a,b,d in pairs))
        p.select_option('#transferSchool', school)
        for side in ('either', 'from', 'to'):
            p.select_option('#transferSide', side)
            self.assertEqual(self.rows.count(), sum(school in {'either':(a,b),'from':(a,),'to':(b,)}[side]
                                                    for a,b,d in pairs))
        p.fill('#transferMin', '0')
        p.get_by_role('button', name='PPG Δ', exact=True).click()
        expected = sorted(d for a,b,d in pairs if b==school and d>=0)
        self.assertGreater(len(expected), 1)
        self.assertEqual(self.rows.count(), len(expected))
        with p.expect_download() as download:
            p.click('#transferCSV')
        with download.value.path().open(encoding='utf-8-sig') as f:
            headers, *rows = csv.reader(f)
        self.assertEqual([float(r[7]) for r in rows], expected)
        visible = self.rows.evaluate_all('rs=>rs.map(r=>Array.from(r.cells,c=>c.textContent))')
        self.assertEqual(visible, [r[:5]+[f'{float(x):.2f}' if x else '—' for x in r[5:-1]]+[r[-1]] for r in rows])
        p.fill('#transferMin', '999')
        p.get_by_text('No transfers match these filters.', exact=True).wait_for()
        self.assertTrue(p.is_disabled('#transferCSV'))

    def test_offline_links_back(self):
        self.page.goto((OUT/'index.html').as_uri())
        self.page.wait_for_selector('#historyList')
        p = self.open_list()
        self.rows.first.wait_for()
        row = self.rows.filter(has=p.locator('a.evidenceLink')).first
        player = row.locator('button').inner_text()
        row.locator('button').click()
        p.wait_for_selector('#profile[open]')
        self.assertEqual(p.inner_text('#profileTitle'), player)
        p.keyboard.press('Escape')
        link = row.locator('a').first
        school = link.inner_text()
        p.select_option('#transferSchool', school)
        link = self.rows.get_by_text(school, exact=True).first
        target = link.get_attribute('href')
        self.assertTrue(target.startswith('#team=college:'))
        link.click()
        p.wait_for_url('**/'+ 'index.html'+target)
        p.wait_for_selector('#historyList')
        p.go_back()
        self.rows.first.wait_for()
        self.assertEqual(p.input_value('#transferSchool'), school)

    def test_retry(self):
        if self.page.url.startswith('file:'):
            self.skipTest('Request interruption requires HTTP')
        self.page.route('**/bundle-moves-*.js*', lambda route: route.abort(), times=1)
        p = self.open_list()
        p.locator('#transferList').get_by_role('button', name='Retry').click()
        self.rows.first.wait_for()
        self.assertEqual(self.rows.count(), self.seasons[0][1])
        self.assertEqual(len(self.requests), 2)
