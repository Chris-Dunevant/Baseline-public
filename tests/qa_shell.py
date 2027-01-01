"""Shared shell checks against the selected review build."""
from qa_review import DashboardCase, release, show


class Shell(DashboardCase):
    def test_titles_follow_navigation(self):
        p = self.page
        team = p.locator('h1').inner_text()
        self.assertEqual(p.title(), team + ' · Second Break')
        p.locator('#homeConf a').first.press('Enter')
        p.wait_for_selector('#standings tbody tr')
        standings = p.locator('h1').inner_text() + ' · Second Break'
        self.assertEqual(p.title(), standings)
        for button in p.locator('nav button:visible:not(#home)').all():
            button.click()
            view = {'Pathways': 'Recruiting'}.get(button.inner_text(), button.inner_text())
            self.assertEqual(p.title(), view + ' · Second Break')
            p.go_back()
            p.wait_for_selector('#standings tbody tr')
            self.assertEqual(p.title(), standings)
        p.reload()
        p.wait_for_selector('#standings tbody tr')
        self.assertEqual(p.title(), standings)

    def test_finals_stamp(self):
        p = self.page
        meta = release()
        stamp = p.locator('#stamp')
        self.assertNotIn('Built', stamp.inner_text())
        for day in (meta['collegeThrough'], meta['nbaThrough']):
            if day:
                self.assertIn(day, stamp.inner_text())
        for width in (320, 390, 1024, 1280, 1440, 1920):
            p.set_viewport_size({'width': width, 'height': 844})
            self.assertTrue(p.locator('.bar').evaluate('e => e.scrollWidth <= e.clientWidth'), width)
            if width >= 1024:
                self.assertLess(p.locator('#theme').bounding_box()['y'], 36, width)
        show(p, 'quality')
        self.assertIn(meta['built'][:16].replace('T', ' '), p.inner_text('#sourceDates'))

    def test_methods_deep_link(self):
        p = self.page
        link = p.get_by_role('link', name='Methods and definitions')
        self.assertEqual(link.count(), 1)
        self.assertEqual(p.is_visible('footer a[href="report.md"]'), p.url.startswith('file:'))
        previous = p.url
        link.press('Enter')
        p.wait_for_selector('#definitions')
        self.assertEqual(p.title(), 'Methods and definitions · Second Break')
        self.assertTrue(p.locator('h1').evaluate('el => el === document.activeElement'))
        self.assertTrue(p.url.endswith(link.get_attribute('href')))
        p.reload()
        p.wait_for_selector('#definitions')
        for term in ('Net rating', 'TS%', 'USG%', 'AST%', 'Opponent win %', 'percentiles', 'Provisional', 'OREB%', 'FT rate', 'typical range'):
            self.assertIn(term, p.inner_text('#definitions'))
        p.go_back()
        p.wait_for_selector('#historyList')
        self.assertEqual(p.url, previous)
        self.assertFalse(p.is_visible('#definitions'))
        self.assertTrue(link.evaluate('el => el === document.activeElement'))
        link.click()
        p.wait_for_selector('#definitions')

    def test_control_contrast(self):
        p = self.page
        p.click('#compare')
        p.wait_for_selector('#profiles button')
        for theme in ('light', 'dark'):
            if p.evaluate('document.documentElement.dataset.theme') != theme:
                p.click('#theme')
            p.locator('#search').press('Tab')
            p.keyboard.press('Shift+Tab')
            for selector in ('#search', '#archiveFind', '#nbaSearch'):
                ratios = p.locator(selector).evaluate("""el => {
                    const luminance = color => .05 + color.match(/[0-9.]+/g).slice(0,3)
                        .map(v => v/255).map(v => v <= .04045 ? v/12.92 : ((v+.055)/1.055)**2.4)
                        .reduce((s,v,i) => s + v * [.2126,.7152,.0722][i],0);
                    const style = getComputedStyle(el);
                    const contrast = (color, bg=style.backgroundColor) => {
                        const ratio = luminance(color)/luminance(bg);
                        return Math.max(ratio, 1/ratio);
                    };
                    return [contrast(getComputedStyle(el,'::placeholder').color), contrast(style.borderColor),
                            contrast(style.outlineColor, getComputedStyle(document.body).backgroundColor)];
                }""")
                self.assertGreaterEqual(ratios[0], 4.5, (theme, selector))
                self.assertGreaterEqual(ratios[1], 3, (theme, selector))
                if selector == '#search':
                    self.assertTrue(p.locator(selector).evaluate("e => e.matches(':focus-visible')"))
                    self.assertGreaterEqual(ratios[2], 3, theme)

    def test_narrow_reflow(self):
        p = self.page
        # Equivalent layout viewport to 320px at 200% browser zoom.
        p.set_viewport_size({'width': 160, 'height': 410})
        for view in ('compare', 'recruiting', 'archive', 'transfers', 'quality', 'nba'):
            show(p, view)
            p.wait_for_selector('#nbaLab .filters' if view == 'nba' else '#lines tbody tr')
            self.assertTrue(p.evaluate('document.documentElement.scrollWidth <= innerWidth'), view)
            self.assertTrue(p.locator('nav button:visible').evaluate_all(
                'buttons => buttons.every(b => b.scrollWidth <= b.clientWidth + 1)'), view)

    def test_dialog_names_and_focus(self):
        p = self.page
        for view, selector in (('compare', '#profiles button'), ('nba', '#nbaTable tbody button')):
            p.click('#' + view)
            if view == 'nba':
                p.fill('#nbaMin', '0')  # Include early-season rows.
            trigger = p.locator(selector).first
            trigger.press('Enter')
            box = p.locator('dialog[open]')
            box.wait_for()
            self.assertTrue(box.evaluate('el => el.contains(document.activeElement)'))
            p.keyboard.press('Escape')
            self.assertTrue(trigger.evaluate('el => document.activeElement === el'))
        self.assertEqual(p.locator('dialog:not([aria-labelledby]):not([aria-label])').count(), 0)
