"""Portable team layouts on the assembled dashboard (REVIEW_URL)."""
import json

from qa_review import DashboardCase


class LayoutExchange(DashboardCase):
    def setUp(self):
        super().setUp()
        p = self.page
        p.set_viewport_size(dict(width=320, height=700))
        p.click('#customizeTeam summary')
        p.uncheck('#show-form')
        p.check('#wide-collegeLeaders')
        p.click('#up-collegeLeaders')
        p.fill('#layoutName', 'Roster')
        p.click('#saveLayout')

    def test_duplicate(self):
        p = self.page
        button = p.get_by_role('button', name='Duplicate', exact=True)
        self.assertEqual(button.count(), 1)
        button.press('Enter')
        self.assertEqual(p.input_value('#teamLayouts'), 'Roster copy')
        self.assertFalse(p.is_visible('#form'))
        p.check('#show-form')
        p.click('#saveLayout')
        p.fill('#layoutName', 'Roster')
        p.click('#saveLayout')
        self.assertEqual(p.input_value('#teamLayouts'), 'Roster copy')
        p.select_option('#teamLayouts', 'Roster')
        self.assertFalse(p.is_visible('#form'))
    def export(self):
        p = self.page
        button = p.get_by_role('button', name='Export JSON')
        self.assertEqual(button.count(), 1)
        with p.expect_download() as result:
            button.click()
        return json.loads(result.value.path().read_bytes())

    def upload(self, raw):
        p = self.page
        with p.expect_file_chooser() as chooser:
            p.get_by_role('button', name='Import JSON').press('Enter')
        chooser.value.set_files(dict(name='layout.json', mimeType='application/json', buffer=raw))
        p.wait_for_function("document.querySelector('#layoutStatus').textContent !== 'Reading layout…'")

    def test_round_trip(self):
        p = self.page
        doc = self.export()
        self.assertEqual(set(doc), {'version', 'league', 'name', 'cards'})
        self.assertEqual((doc['version'], doc['league'], doc['name']), (1, 'college', 'Roster'))
        self.assertEqual(doc['cards'][0], ['collegeLeaders', True, True])
        self.assertIn(['form', False, False], doc['cards'])
        p.check('#show-form')
        p.click('#saveLayout')
        self.upload(json.dumps(doc).encode())
        self.assertEqual(p.input_value('#teamLayouts'), 'Roster copy')
        p.reload()
        p.wait_for_selector('#collegeLeaders.layoutWide')
        self.assertFalse(p.is_visible('#form'))
        p.click('#customizeTeam summary')
        p.select_option('#teamLayouts', 'Roster')
        self.assertTrue(p.is_visible('#form'))
        self.assertTrue(p.evaluate('document.documentElement.scrollWidth <= innerWidth'))
    def test_reject_without_mutation(self):
        p = self.page
        doc = self.export()
        rows = doc['cards']
        state = "localStorage.getItem('baseline.layout.v1.college')"
        before = p.evaluate(state)
        invalid = [dict(version=True), dict(version=2), dict(league='nba'), dict(sql='SELECT 1'),
                   dict(name='Standard'), dict(name='<img onerror=alert(1)>'), dict(name='x'*41),
                   dict(cards=rows[:-1]), dict(cards=[rows[1], *rows[1:]]),
                   dict(cards=[[key, False, wide] for key, _, wide in rows])]
        for row in [['unknown', True, False], ['form', 1, False], [*rows[0], 'extra'], None]:
            invalid.append(dict(cards=[row, *rows[1:]]))
        for raw in [b'{', b' '*9000 + json.dumps(doc).encode(),
                    *(json.dumps(doc | change).encode() for change in invalid)]:
            with self.subTest(data=raw[:100]):
                self.upload(raw)
                self.assertIn('Cannot import', p.inner_text('#layoutStatus'))
                self.assertEqual(p.evaluate(state), before)
                self.assertEqual(p.input_value('#teamLayouts'), 'Roster')
    def test_nba_copy_at_name_limit(self):
        p = self.page
        p.click('#homePro')
        p.wait_for_selector('#shotLoad')
        p.click('#customizeTeam summary')
        self.assertTrue(p.is_disabled('#exportLayout'))
        p.fill('#layoutName', 'A'*34 + '🏀 NBA')
        p.click('#saveLayout')
        p.click('#duplicateLayout')
        self.assertEqual(p.input_value('#teamLayouts'), 'A'*34 + ' copy')
        doc = self.export()
        self.assertEqual(doc['league'], 'nba')
        self.assertTrue(p.evaluate('document.documentElement.scrollWidth <= innerWidth'))
        self.assertTrue(p.locator('#customizeTeam button').evaluate_all(
            'buttons => buttons.every(b => b.offsetHeight >= 44 && b.offsetWidth >= 44)'))
        p.click('#homeSchool')
        p.wait_for_selector('#collegeLeaders')
        p.click('#customizeTeam summary')
        self.upload(json.dumps(doc).encode())
        self.assertIn('Cannot import', p.inner_text('#layoutStatus'))
        self.assertEqual(p.input_value('#teamLayouts'), 'Roster')
