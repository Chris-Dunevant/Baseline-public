"""Shape of the reviewed 'Follow this team' list. Never opens an outside site."""
import json
import re
import unittest
from datetime import date
from urllib.parse import urlsplit

import dashboard_data
import dev

CLUBS = set('''ATL BKN BOS CHA CHI CLE DAL DEN DET GSW HOU IND LAC LAL MEM MIA MIL MIN NOP NYK OKC ORL
               PHI PHX POR SAC SAS TOR UTA WAS'''.split())
KINDS = ['instagram', 'reddit', 'publication']
REFUSED = re.compile(r'(^|\.)(facebook\.com|bit\.ly|t\.co|tinyurl\.com|fanatics\.com|draftkings\.com|fanduel\.com)$')


class TeamLinks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((dev.ROOT/'team_links.json').read_text(encoding='utf8'))
        cls.links = [(code, link) for code, links in cls.data['teams'].items() for link in links]

    def test_every_club_is_covered_or_listed_as_missing(self):
        covered, missing = set(self.data['teams']), set(self.data['missing'])
        self.assertEqual(covered | missing, CLUBS)
        self.assertFalse(covered & missing)

    def test_entry_shape(self):
        for code, link in self.links:
            with self.subTest(code=code, url=link.get('url')):
                self.assertEqual(set(link), {'kind', 'label', 'url', 'checked', 'how'})
                self.assertTrue(all(isinstance(v, str) and v.strip() for v in link.values()))
                date.fromisoformat(link['checked'])
        for code, links in self.data['teams'].items():
            kinds = [link['kind'] for link in links]
            self.assertTrue(links, code)
            self.assertEqual(kinds, [k for k in KINDS if k in kinds], f'{code}: one of each kind, in order')

    def test_addresses_are_plain_https(self):
        for code, link in self.links:
            with self.subTest(code=code, url=link['url']):
                url = urlsplit(link['url'])
                self.assertEqual(url.scheme, 'https')
                self.assertEqual((url.query, url.fragment, url.username, url.port), ('', '', None, None))
                self.assertIsNone(REFUSED.search(url.hostname))
                if link['kind'] == 'instagram':
                    self.assertRegex(link['url'], r'^https://www\.instagram\.com/[a-z0-9_.]+/$')
                if link['kind'] == 'reddit':
                    self.assertRegex(link['url'], r'^https://www\.reddit\.com/r/\w+/$')

    def test_no_duplicate_addresses(self):
        urls = [link['url'].lower().rstrip('/') for _, link in self.links]
        self.assertEqual(len(urls), len(set(urls)))

    def test_page_carries_only_what_it_shows(self):
        page = dashboard_data.template(dev.ROOT)
        self.assertNotIn('@team_links.json@', page)
        embedded = json.loads(page.split('const teamLinks=', 1)[1].split(';\n', 1)[0])
        self.assertEqual(embedded, {code: [[x['kind'], x['label'], x['url']] for x in links]
                                    for code, links in self.data['teams'].items()})


if __name__ == '__main__':
    unittest.main()
