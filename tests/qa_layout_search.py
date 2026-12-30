"""Local layout results in the global dashboard search (REVIEW_URL)."""
from qa_review import DashboardCase


class LayoutSearch(DashboardCase):
    title = 'Privaté #Desk &game=abc'

    def save(self):
        p = self.page
        p.click('#customizeTeam summary')
        p.uncheck('#show-form')
        p.fill('#layoutName', self.title)
        p.click('#saveLayout')
        p.click('#resetLayout')

    def test_removed_while_results_open(self):
        p = self.page
        self.save()
        p.click('#compare')
        p.fill('#siteSearch', 'private')
        p.wait_for_function('!!bundles.directory')
        hit = p.locator('#siteHits [role=option]').filter(has_text=self.title)
        self.assertEqual(hit.count(), 1)
        before = p.url
        p.evaluate("localStorage.removeItem('baseline.layout.v1.college')")
        hit.click()
        self.assertIn('no longer available', p.inner_text('#siteStatus'))
        self.assertEqual(p.url, before)
        self.assertIsNone(p.evaluate("localStorage.getItem('baseline.layout.v1.college')"))
        p.fill('#siteSearch', 'private desk')
        self.assertEqual(hit.count(), 0)

    def test_current_team_without_directory(self):
        p = self.page
        self.save()
        before = p.url
        # Block new scripts, including file: sidecars that route.abort cannot intercept.
        p.evaluate('''() => {
            const meta = document.createElement('meta');
            meta.httpEquiv = 'Content-Security-Policy';
            meta.content = "script-src 'none'";
            document.head.append(meta);
        }''')
        p.fill('#siteSearch', 'private')
        p.wait_for_selector('#siteStatus button')
        p.press('#siteSearch', 'Enter')
        p.wait_for_function("name => document.querySelector('#teamLayouts').value === name", arg=self.title)
        self.assertEqual(p.url, before)
        self.assertFalse(p.is_visible('#form'))

    def test_league_and_private_links(self):
        p = self.page
        self.save()
        p.click('#homePro')
        p.select_option('#homeNBA', 'DEN')
        self.save()
        p.click('#compare')
        p.fill('#siteSearch', 'private')
        p.wait_for_function('!!bundles.directory')
        hits = p.locator('#siteHits [role=option]').filter(has_text=self.title)
        self.assertEqual(hits.count(), 2)
        hits.filter(has_text='NBA').click()
        p.wait_for_selector('#customizeTeam')
        self.assertEqual(p.input_value('#teamLayouts'), self.title)
        self.assertFalse(p.is_visible('#form'))
        self.assertTrue(p.url.endswith('#team=nba:DEN'))
        self.assertEqual(p.input_value('#siteSearch'), '')
        p.click('#copyTeam')
        self.assertTrue(p.input_value('#teamLink').endswith('#team=nba:DEN'))
        self.assertNotIn('Privat', p.input_value('#teamLink'))
        p.go_back()
        p.wait_for_selector('#profile-127998')
        self.assertEqual(p.evaluate('document.activeElement.id'), 'siteSearch')
        p.fill('#siteSearch', 'private')
        self.assertIn('College', hits.first.inner_text())
        p.press('#siteSearch', 'Enter')
        p.wait_for_selector('#historyList')
        self.assertTrue(p.url.endswith('#team=college:153'))
        self.assertEqual(p.input_value('#teamLayouts'), self.title)
        self.assertFalse(p.is_visible('#form'))
