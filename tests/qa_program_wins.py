"""Observed NCAA wins in the program history window (offline or HTTP)."""
import csv
from qa_review import DashboardCase


class ProgramWins(DashboardCase):
    def duke(self, end, span=1):
        p = self.page
        p.goto(p.url.split('#')[0] + f'#team=college:150&through={end}&span={span}')
        p.wait_for_selector('#tournamentWins')
        self.assertTrue(p.is_visible('#winOrder'), 'Missing NCAA win sorting')
        return p

    def test_evidence(self):
        p = self.duke(2001, 2)
        names = p.locator('#tournamentWins .teamLine b')
        self.assertEqual(names.first.inner_text(), 'Arizona')
        p.select_option('#winOrder', 'margin')
        self.assertEqual(names.first.inner_text(), 'Monmouth')
        p.fill('#winMargin', '11')
        p.fill('#winFrom', '2001-03-17')
        p.fill('#winTo', '2001-03-31')
        self.assertEqual(names.all_text_contents(), ['Missouri', 'UCLA', 'Maryland'])
        with p.expect_download() as download:
            p.click('#winCSV')
        with download.value.path().open(encoding='utf-8-sig', newline='') as f:
            rows = list(csv.reader(f))
        self.assertEqual(rows[1:], [
            ['150', '2001', '2001-03-17', 'Missouri', '94', '81', '13'],
            ['150', '2001', '2001-03-22', 'UCLA', '76', '63', '13'],
            ['150', '2001', '2001-03-31', 'Maryland', '95', '84', '11'],
        ])
        p.select_option('#recordEnd', '2026')
        self.assertIn('Outside NCAA archive', p.inner_text('#programRecord'))
        self.assertEqual(p.locator('#winCSV').count(), 0)

    def test_missing_dates_and_partial_window(self):
        p = self.duke(1978)
        self.assertIn('4 undated', p.inner_text('#programRecord'))
        p.fill('#winFrom', '1977-01-01')
        self.assertTrue(p.is_disabled('#winCSV'))
        p.fill('#winFrom', '')
        self.assertEqual(p.locator('#tournamentWins .teamLine').count(), 4)
        p.select_option('#recordEnd', '2005')
        p.fill('#recordSpan', '2')
        self.assertIn('1/2 seasons within', p.inner_text('#programRecord'))
        self.assertEqual(p.locator('#tournamentWins .teamLine').count(), 4)
        self.assertTrue(p.evaluate('document.documentElement.scrollWidth <= innerWidth'))
