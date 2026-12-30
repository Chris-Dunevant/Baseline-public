"""Private game annotations on the current Scouting board."""
from urllib.parse import unquote

from qa_review import DashboardCase, scorer, scout_minimum


class FilmNotes(DashboardCase):
    def test_private_game_notes(self):
        p = self.page
        p.click('#scout')
        if scout_minimum() < 2:
            self.skipTest('Two distinct games are needed to test note isolation')
        p.fill('#minimum', str(scout_minimum()))
        p.wait_for_selector('#lines tbody button')
        name, _, _, rival = scorer()
        p.fill('#find', name)
        p.locator('#lines tbody button').first.click()
        p.click('#filmLog summary')
        shared_url = p.url
        queue = p.locator('#filmLog tbody input')
        queue.nth(1).check()
        queue.first.check()
        games = p.locator('#filmLog .gameNote')
        self.assertEqual(games.count(), 2)
        self.assertIn(rival, games.first.inner_text())
        values = {'Observation': 'Private <cut> & recovery', 'Tags': 'weakside-93',
                  'Question': 'Switch-82?', 'Video timestamp': '1:23:49'}
        for label, value in values.items():
            games.first.get_by_label(label).fill(value)
        games.nth(1).get_by_label('Question').fill('Help-76?')
        today = p.evaluate("new Date().toLocaleDateString('sv-SE')")
        self.assertEqual(p.url, shared_url)
        p.emulate_media(media='print')
        self.assertFalse(p.is_visible('#filmLog'))
        p.emulate_media(media='screen')
        p.keyboard.press('Escape')
        p.reload()
        p.click('#scoutList summary')
        p.click('#scoutCompare .reviewFilm')
        p.click('#filmLog summary')
        games.first.wait_for()
        self.assertIn(today, games.first.inner_text())
        for label, value in values.items():
            self.assertEqual(games.first.get_by_label(label).input_value(), value)
        self.assertEqual(games.nth(1).get_by_label('Question').input_value(), 'Help-76?')
        self.assertEqual(games.nth(1).get_by_label('Video timestamp').input_value(), '')
        self.assertEqual(p.url, shared_url)
        queue.first.uncheck()
        self.assertEqual(games.count(), 1)
        self.assertEqual(games.first.get_by_label('Question').input_value(), 'Help-76?')
        queue.first.check()
        p.click('#makeBrief')
        private = [*values.values(), 'Help-76?']
        for value in private:
            self.assertNotIn(value, p.inner_text('#filmBrief'))
        p.check('#includeFilmNote')
        for value in [*values.values(), today]:
            self.assertIn(value, p.locator('#filmBrief li').first.inner_text())
        self.assertIn('Help-76?', p.locator('#filmBrief li').nth(1).inner_text())
        p.keyboard.press('Escape')
        p.click('#makeBrief')
        for value in private:
            self.assertNotIn(value, p.inner_text('#filmBrief'))
            self.assertNotIn(value, unquote(p.url))
        p.keyboard.press('Escape')
        p.keyboard.press('Escape')
        with p.expect_download() as download:
            p.click('#export')
        csv = download.value.path().read_text(encoding='utf8')
        self.assertIn(name, csv)
        for value in private:
            self.assertNotIn(value, csv)
        p.click('#scoutCompare .reviewFilm')
        p.click('#filmLog summary')
        games.first.wait_for()
        p.get_by_role('button', name='Clear note and queue').click()
        self.assertEqual(games.count(), 0)
        queue.first.check()
        self.assertEqual(games.first.get_by_label('Question').input_value(), '')
