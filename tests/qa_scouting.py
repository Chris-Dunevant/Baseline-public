"""Scouting workflow: results first, readable leaders, season labels and shooting volume."""
import csv
import json
import unittest

from qa_review import DashboardCase, lab, payload, release, scout_minimum, show

DESKTOP = {'width': 1440, 'height': 900}
PHONE = {'width': 390, 'height': 844}


# Independent of the export code: straight from the game log, one row per guard-season.
GUARDS = """
    WITH g AS (SELECT athlete_id,team_id,count(*) gp,sum(minutes) AS minutes,
        sum(three_point_field_goals_attempted) tpa,sum(free_throws_attempted) fta,
        count(*) FILTER(three_point_field_goals_attempted IS NULL) no3,count(*) FILTER(free_throws_attempted IS NULL) noft,
        list_distinct(list(athlete_position_abbreviation) FILTER(athlete_position_abbreviation<>'NA')) pos
      FROM games WHERE season=? GROUP BY ALL),
    b AS (SELECT g.*,round(tpa/gp,2) tpa_g,round(fta/gp,2) fta_g FROM g JOIN registry r USING(team_id)
      WHERE r.season=? AND gp>=? AND (gp>=10 OR r.conference IS NOT NULL)
        AND len(pos)=1 AND pos[1] IN ('G','PG','SG'))
"""


class ScoutVolume(unittest.TestCase):
    def test_missing_attempts_are_not_zero(self):
        import duckdb
        from dashboard_data import SCOUT_FIELDS, extend_scout, scout_extras
        with duckdb.connect() as db:
            db.execute("""CREATE TABLE games AS SELECT * FROM (VALUES
                (2027,1,7,'G',4,2,30.0,6,2),(2027,1,7,'G',4,2,25.0,7,0),
                (2027,1,8,'G',4,2,30.0,NULL,3),(2027,1,8,'G',4,2,20.0,9,4)
              ) t(season,team_id,athlete_id,athlete_position_abbreviation,assists,turnovers,minutes,
                  three_point_field_goals_attempted,free_throws_attempted)""")
            rows = [[None] * 3 + [2027, 2] + [None] * 16 + [pid, 1] for pid in (7, 8)]
            full, partial = [dict(zip(SCOUT_FIELDS, r[23:])) for r in extend_scout(rows, scout_extras(db))]
        self.assertEqual(full, dict(position='G', ast_to=2.0, tpa_g=6.5, fta_g=1.0, minutes=55))
        self.assertEqual(partial, dict(position='G', ast_to=2.0, tpa_g=None, fta_g=3.5, minutes=50))


class Scouting(DashboardCase):
    def open(self, size=DESKTOP):
        self.page.set_viewport_size(size)
        self.page.click('#scout')
        self.page.fill('#minimum', str(scout_minimum()))
        self.page.wait_for_selector('#lines tbody button')
        return self.page

    def top(self, selector):
        return self.page.locator(selector).bounding_box()['y']

    def test_results_come_before_the_chart(self):
        p = self.open()
        row = p.locator('#lines tbody tr').nth(7).bounding_box()
        self.assertLess(row['y'] + row['height'], DESKTOP['height'])
        for size in (DESKTOP, PHONE):
            p.set_viewport_size(size)
            if size == PHONE:
                p.click('#moreFilters')
            for control in ('#find', '#season', '#conf', '#minimum', '#scoutRole', '#surge', '#saveScout',
                            '#restoreScout', '#scoutCount', '#plotBuilder summary', '#scoutMinRatio',
                            '#scoutMinMinutes', '#scoutMinAssists', '#scoutMinUsage'):
                self.assertTrue(p.is_visible(control), control)
                self.assertLess(self.top(control), self.top('#lines'), control)
            self.assertGreater(self.top('#chart'), self.top('#lines'))
            self.assertFalse(p.evaluate('document.documentElement.scrollWidth > innerWidth'))
        # One phone screen of filters at most, then results.
        self.assertLess(self.top('#lines'), PHONE['height'] * 1.1)
        self.assertTrue(p.evaluate('''!!($('lines').compareDocumentPosition($('chart'))&4)'''), 'Focus order')

    def test_phones_tuck_away_minimums(self):
        extra = ['#scoutMinRatio', '#scoutMinMinutes', '#scoutMinAssists', '#scoutMinUsage', '#scoutMinThrees', '#scoutMinFreeThrows']
        p = self.open()
        self.assertFalse(p.is_visible('#moreFilters'))
        self.assertTrue(all(map(p.is_visible, extra)))
        p.set_viewport_size(PHONE)
        more = p.locator('#moreFilters')
        self.assertFalse(any(map(p.is_visible, extra)))
        self.assertEqual((more.inner_text(), more.get_attribute('aria-expanded')), ('More filters', 'false'))
        # At least two whole rows, and room for a third, before scrolling.
        self.assertLess(self.top('#lines tbody tr:first-child') + 3*44, PHONE['height'])
        total = p.evaluate('rows.length')
        more.press('Enter')
        self.assertEqual(more.get_attribute('aria-expanded'), 'true')
        self.assertTrue(all(map(p.is_visible, extra)))
        self.assertTrue(all(p.locator(i).bounding_box()['height'] >= 44 for i in ['#moreFilters', *extra]))
        p.fill('#scoutMinMinutes', '20')
        p.fill('#scoutMinThrees', '1')
        more.click()
        # A hidden filter that is on must say so.
        self.assertFalse(p.is_visible('#scoutMinMinutes'))
        self.assertEqual(more.inner_text(), 'More filters · 2 on')
        self.assertLess(p.evaluate('rows.length'), total)
        p.click('#saveScout')
        p.evaluate("for(const id of ['scoutMinMinutes','scoutMinThrees']){$(id).value='';$(id).oninput()}")
        self.assertEqual(more.inner_text(), 'More filters')
        p.click('#restoreScout')
        self.assertEqual(more.inner_text(), 'More filters · 2 on')
        for width in (320, 390):
            p.set_viewport_size({'width': width, 'height': 844})
            self.assertFalse(p.evaluate('document.documentElement.scrollWidth>innerWidth'))
            self.assertTrue(more.evaluate('el=>el.scrollWidth<=el.clientWidth'))

    def test_open_panels_use_the_full_width(self):
        for size in (DESKTOP, PHONE):
            p = self.open(size)
            for panel in ('#scoutList', '#plotBuilder'):
                p.click(panel + ' > summary')
                self.assertGreater(p.locator(panel).bounding_box()['width'], .9 * p.locator('#board').bounding_box()['width'])
                p.click(panel + ' > summary')

    def test_other_views_keep_the_chart_first(self):
        p = self.open()
        show(p, 'recruiting')
        p.wait_for_selector('#recruits')
        self.assertLess(self.top('#chart'), self.top('#lines'))

    def test_leaders_are_named(self):
        for size in (DESKTOP, PHONE, {'width': 320, 'height': 740}):
            p = self.open(size)
            leaders = p.evaluate('board.filter(r=>r[SC.gp]>=+$("minimum").value).slice(0,6).map(r=>[r[SC.name],r[SC.school],r[SC.ppg]])')
            self.assertEqual(len(leaders), min(6, p.evaluate('rows.length')))
            texts = p.locator('#chart svg text').all_text_contents()
            label = p.locator('#chart svg').get_attribute('aria-label')
            for name, school, ppg in leaders:
                self.assertIn(name, texts)
                self.assertIn(f'{name}, {school}, {ppg:g}', label)
            # Readable: at least 11 CSS pixels tall, on screen, clear of its bar and of other names.
            self.assertEqual(p.evaluate('''() => {
                const names=[...document.querySelectorAll('#chart .leader')].map(t=>t.getBoundingClientRect());
                const bars=[...document.querySelectorAll('#chart rect')].map(t=>t.getBoundingClientRect());
                return names.map((b,i)=>b.height>=11&&b.left>=0&&b.right<=bars[i].left&&bars[i].right<=innerWidth&&(!i||names[i-1].bottom<=b.top));
            }'''), [True] * len(leaders))

    def test_leaders_survive_sorting_and_resize(self):
        p = self.open()
        before = p.locator('#chart .leader').all_text_contents()
        p.locator('#lines th button').first.click()
        p.set_viewport_size({'width': 900, 'height': 700})
        p.evaluate('new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(()=>ok(true))))')
        self.assertEqual(p.locator('#chart .leader').all_text_contents(), before)
        p.fill('#find', 'no-such-player-zz')
        self.assertIn('No chart values', p.inner_text('#chart'))

    def export(self):
        with self.page.expect_download() as out:
            self.page.click('#export')
        with out.value.path().open(encoding='utf-8-sig', newline='') as stream:
            return list(csv.DictReader(stream))

    def test_seasons_read_as_a_range_and_store_the_ending_year(self):
        p = self.open()
        year = release()['year']
        label = f'{year - 1}–{year % 100:02d}'
        self.assertEqual(p.input_value('#season'), str(year))
        self.assertEqual(p.locator('#season option:checked').inner_text(), label)
        self.assertEqual(p.evaluate('[...$("season").options].every(o=>o.text===seasonLabel(+o.value))'), True)
        column = p.locator('#lines th').all_inner_texts().index('Season')
        self.assertEqual(p.locator('#lines tbody tr').first.locator('td').nth(column).inner_text(), label)
        p.click('#saveScout')
        saved = json.loads(p.evaluate('localStorage.getItem("baseline.scout.v1")'))['saved']
        self.assertEqual(saved['season'], str(year))
        # Exports keep the project's ending-year number.
        self.assertEqual({r['Year'] for r in self.export()}, {str(year)})
        p.locator('#lines tbody button').first.click()
        self.assertIn(label, p.inner_text('#school'))
        self.assertNotIn(str(year), p.inner_text('#school'))
        p.keyboard.press('Escape')
        # A search saved before this change stores the same value.
        p.select_option('#season', str(year - 1))
        p.wait_for_function('y=>data.scout[0][SC.season]===y', arg=year - 1)
        p.click('#restoreScout')
        p.wait_for_function('y=>data.scout[0][SC.season]===y', arg=year)
        self.assertEqual(p.input_value('#season'), str(year))

    def guard_screen(self):
        """Thresholds from the data, so the screen always keeps some guards and drops others."""
        p, year = self.page, release()['year']
        gp = int(p.input_value('#minimum'))
        threes, throws = map(float, lab(GUARDS + 'SELECT quantile_disc(tpa_g,.7),quantile_disc(fta_g,.4) FROM b', year, year, gp)[0])
        p.select_option('#scoutRole', 'G')
        p.fill('#scoutMinThrees', str(threes))
        p.fill('#scoutMinFreeThrows', str(throws))
        return lab(GUARDS + """SELECT athlete_id,team_id,gp,minutes::int,tpa::int,fta::int,tpa_g,fta_g FROM b
            WHERE no3=0 AND noft=0 AND tpa/gp>=? AND fta/gp>=? ORDER BY 1,2""", year, year, gp, threes, throws)

    def test_guard_volume_matches_the_game_log(self):
        p = self.open()
        everyone = p.evaluate('rows.length')
        expected = self.guard_screen()
        self.assertTrue(0 < len(expected) < everyone)
        self.assertEqual(p.inner_text('#count'), f'{len(expected):,} rows')
        self.assertIn('per appearance', p.inner_text('#volumeNote'))
        headings = p.locator('#lines th').all_inner_texts()
        self.assertIn('3PA/G', headings)
        self.assertIn('FTA/G', headings)
        # The full filtered export, not just the 30 rows on screen.
        rows = self.export()
        by_id = sorted(p.evaluate('rows.map(r=>[r[SC.athlete_id],r[SC.team_id]])'))
        self.assertEqual([tuple(i) for i in by_id], [r[:2] for r in expected])
        self.assertCountEqual([(int(r['GP']), int(r['Minutes']), int(r['3PA']), int(r['FTA']), float(r['3PA/G']), float(r['FTA/G']))
                               for r in rows], [r[2:] for r in expected])

    def test_minimums_use_exact_attempts(self):
        p, year = self.open(), release()['year']
        listed = {tuple(i) for i in p.evaluate('rows.map(r=>[r[SC.athlete_id],r[SC.team_id]])')}
        exact = {r[:2]: r[2] for r in lab("""SELECT athlete_id,team_id,sum(three_point_field_goals_attempted)/count(*)
            FROM games WHERE season=? GROUP BY ALL HAVING count(three_point_field_goals_attempted)=count(*)""", year) if r[:2] in listed}
        # A rounded average that sits above the real one must not get its player in.
        floor = min((round(v, 2) for v in exact.values() if round(v, 2) > v and v > 1), default=None)
        if floor is None:
            self.skipTest('No attempts average rounds up across a threshold')
        p.fill('#scoutMinThrees', str(floor))
        shown = {tuple(i) for i in p.evaluate('rows.map(r=>[r[SC.athlete_id],r[SC.team_id]])')}
        self.assertEqual(shown, {i for i, v in exact.items() if v >= floor})

    def test_zero_minimum_still_excludes_missing_attempts(self):
        p = self.open()
        name = p.evaluate('rows[0][SC.tpa_g]=null,rows[0][SC.name]')
        p.fill('#find', name)
        p.fill('#scoutMinThrees', '0')
        self.assertEqual(p.evaluate('rows.filter(r=>r[SC.tpa_g]==null).length'), 0)
        self.assertIn('excluded', p.inner_text('#volumeNote'))

    def test_player_detail_states_its_windows(self):
        p = self.open()
        p.fill('#minimum', '0')
        i, games = p.evaluate('[rows.slice(0,30).findIndex(r=>r[SC.prior10]!=null),rows.slice(0,30).map(r=>r[SC.gp])]')
        if max(games) > 5:
            self.assertGreaterEqual(i, 0, 'No player has an average before the last five games')
        i = max(0, i)
        gp = games[i]
        p.locator('#lines tbody button').nth(i).click()
        self.assertIn(f"Previous {min(10, gp-5) if gp>5 else 'ten'} PPG", p.inner_text('#detail'))
        self.assertIn('positive-minute appearances', p.inner_text('#detail'))

    def test_sorting_keeps_keyboard_focus(self):
        p = self.open()
        p.fill('#scoutMinThrees', '1')
        for heading in ('3PA/G', 'Player'):
            p.locator('#lines thead button').filter(has_text=heading).press('Enter')
            self.assertIn(heading, p.evaluate("document.activeElement.closest('thead')?document.activeElement.textContent:''"))

    def test_volume_search_restores(self):
        p = self.open()
        self.guard_screen()
        kept, values = p.evaluate('rows.length'), [p.input_value(i) for i in ('#scoutMinThrees', '#scoutMinFreeThrows')]
        p.click('#saveScout')
        p.reload()
        p.wait_for_selector('#board')
        # Reload now restores the address. Clear it before testing the separate browser save.
        self.assertEqual([p.input_value(i) for i in ('#scoutMinThrees', '#scoutMinFreeThrows')], values)
        p.fill('#scoutMinThrees', '')
        p.fill('#scoutMinFreeThrows', '')
        self.assertEqual(p.input_value('#scoutMinThrees'), '')
        p.click('#restoreScout')
        self.assertEqual([p.input_value(i) for i in ('#scoutMinThrees', '#scoutMinFreeThrows')], values)
        self.assertEqual(p.evaluate('rows.length'), kept)
        # Searches saved before these filters existed must not inherit whatever is typed now.
        p.evaluate("""() => {const s=JSON.parse(localStorage.getItem('baseline.scout.v1'));
            delete s.saved.scoutMinThrees;delete s.saved.scoutMinFreeThrows;
            localStorage.setItem('baseline.scout.v1',JSON.stringify(s))}""")
        p.reload()
        p.wait_for_selector('#board')
        p.fill('#scoutMinThrees', values[0])
        p.click('#restoreScout')
        self.assertEqual(p.input_value('#scoutMinThrees'), '')
        self.assertGreater(p.evaluate('rows.length'), kept)

    def test_missing_attempts_are_excluded_and_counted(self):
        p = self.open()
        name = p.evaluate('rows[0][SC.fta_g]??=1,rows[0][SC.tpa_g]=null,rows[0][SC.name]')
        p.fill('#find', name)
        self.assertIn(name, p.inner_text('#lines'))
        self.assertEqual(p.inner_text('#volumeNote'), '')
        listed = p.evaluate('rows.length')
        no_threes, no_throws = p.evaluate('[SC.tpa_g,SC.fta_g].map(i=>rows.filter(r=>r[i]==null).length)')
        excluded = lambda n: f"{n} player{'' if n == 1 else 's'} excluded"
        p.fill('#scoutMinThrees', '0.01')
        self.assertEqual(p.evaluate('rows.filter(r=>r[SC.tpa_g]==null).length'), 0)
        self.assertLess(p.evaluate('rows.length'), listed)
        self.assertIn(excluded(no_threes), p.inner_text('#volumeNote'))
        # Missing free throws are a different gap; three-point gaps do not affect that filter.
        p.fill('#scoutMinThrees', '')
        p.fill('#scoutMinFreeThrows', '0.01')
        self.assertIn(name, p.inner_text('#lines'))
        self.assertIn(excluded(no_throws), p.inner_text('#volumeNote'))

    def test_shortlist_names_and_actions_are_readable(self):
        for size in (DESKTOP, PHONE):
            p = self.open(size)
            if size is DESKTOP:
                p.locator('#lines tbody button').first.click()
                p.click('#scoutPin')
                p.keyboard.press('Escape')
                p.click('#scoutCount')
            cell = p.locator('#scoutCompare tbody td').first
            self.assertGreater(cell.bounding_box()['width'], 90)
            remove, review = [p.locator('#scoutCompare tbody button').nth(i).bounding_box() for i in (0, 1)]
            self.assertGreaterEqual(review['x'] - remove['x'] - remove['width'], 8)

    def test_brief_states_the_real_form_window(self):
        p = self.open()
        # A short season has fewer than ten prior games; the printed brief must not claim ten.
        games = p.evaluate('''() => {
            const r=rows.find(r=>r[SC.gp]>5&&r[SC.gp]<15&&data.home.schools.some(([id])=>id===r[SC.team_id]))
              ??rows.find(r=>data.home.schools.some(([id])=>id===r[SC.team_id]));
            detail(r);return r[SC.gp];
        }''')
        p.click('#filmLog summary')
        p.wait_for_selector('#filmLog tbody tr')
        p.click('#makeBrief')
        self.assertIn(f'last {min(5, games)} games', p.inner_text('#filmBrief'))
        self.assertIn(f'prior {max(0, min(10, games - 5))} games', p.inner_text('#filmBrief'))
