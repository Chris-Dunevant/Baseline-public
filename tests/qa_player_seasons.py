"""Player-season handoff against the local dashboard or REVIEW_URL."""
from qa_review import DashboardCase, lab, payload, release, show

YEAR = release()['year']


class Seasons(DashboardCase):
    def test_schedule(self):
        p = self.denver()
        p.click('#nbaCard [data-games]')
        p.wait_for_selector('#nbaGames tbody tr')
        self.assertEqual(p.locator('#scheduleMargin').count(), 1)
        self.assertIn('82 of 82', p.inner_text('#scheduleMargin'))
        self.assertIn('5.18', p.inner_text('#scheduleMargin'))
        self.assertIn('5.15', p.inner_text('#scheduleMargin'))
        p.locator('#nbaGames select').first.select_option('5')
        self.assertIn('5 of 5', p.inner_text('#scheduleMargin'))

    def denver(self):
        p = self.page
        p.click('#nba')
        p.select_option('#nbaMode', 'teams')
        p.select_option('#nbaYear', '2026')
        p.select_option('#nbaTeam', 'DEN')
        p.click('#nbaTable tbody button')
        return p

    def test_lineup_heatmap(self):
        p = self.denver()
        self.assertEqual(p.locator('#unitHeat').count(), 1)
        p.click('#unitHeat summary')
        p.wait_for_selector('#unitHeat tbody tr')
        values = p.locator('#unitHeat tbody tr').evaluate_all('rows=>rows.map(r=>[+r.cells[1].textContent,+r.cells[4].textContent])')
        self.assertEqual(len(values), 38)
        self.assertEqual(sum(v[0] for v in values), 4436)
        self.assertEqual(max(v[1] for v in values), 63.5)
        self.assertEqual(min(v[1] for v in values), -36.4)
        self.assertTrue(p.eval_on_selector('#nbaCard', 'e=>e.scrollWidth<=e.clientWidth'))

    def test_cohort(self):
        p = self.page
        p.click('#compare')
        p.click('[data-season-link="127998:2026"]')
        p.wait_for_selector('#nbaCard[open]')
        self.assertEqual(p.locator('#peerStats').count(), 1)
        p.click('#peerStats summary')
        row = p.locator('#peerStats tbody tr').filter(has_text='TS%')
        self.assertEqual(row.locator('td').all_inner_texts(), ['TS%', '54.78', '57.3', '452'])

    def test_rolling(self):
        p = self.page
        p.click('#compare')
        p.click('[data-season-link="127998:2026"]')
        p.click('#nbaCard [data-games]')
        p.wait_for_selector('#nbaGames tbody tr')
        self.assertEqual(p.locator('#rolling').count(), 1)
        p.click('#rolling summary')
        p.wait_for_selector('#rolling tbody tr')
        self.assertIn('24.8', p.inner_text('#rolling'))
        self.assertIn('25.6', p.inner_text('#rolling'))
        self.assertEqual(p.locator('#rolling svg polyline').count(), 2)
        self.assertEqual(p.locator('#rolling tbody tr').count(), 70)
        p.locator('#nbaGames select').first.select_option('5')
        self.assertEqual(p.locator('#rolling tbody tr').count(), 5)
        self.assertNotIn('25.6', p.inner_text('#rolling'))

    def test_gap_drilldown(self):
        p = self.page
        gaps = lab(f"SELECT name,pts::int FROM nba_gaps WHERE season={YEAR} AND kind='player' ORDER BY name")
        if not gaps:
            self.skipTest('No NBA log gaps this season')
        show(p, 'quality')
        p.select_option('#gapSeason', str(YEAR))
        row = p.locator('#lines tbody tr').filter(has_text=gaps[0][0])
        row.wait_for()
        self.assertEqual(row.locator('button').count(), 1)
        row.locator('button').click()
        p.wait_for_selector('#nbaCard[open]')
        self.assertIn(gaps[0][0], p.inner_text('#nbaCardTitle'))
        self.assertIn(f'{gaps[0][1]:,} PTS', p.inner_text('#nbaCard'))
        p.get_by_text('Back to coverage', exact=True).click()
        self.assertEqual(p.input_value('#gapSeason'), str(YEAR))
        self.assertTrue(row.locator('button').evaluate('e=>e===document.activeElement'))

    def test_timeline(self):
        p = self.page
        p.click('#compare')
        p.wait_for_selector('#lines tbody tr')
        p.select_option('#level','NBA')
        profile = p.get_by_role('button', name='Profile: Cooper Flagg')
        self.assertEqual(profile.count(), 1)
        profile.click()
        dialog = p.locator('#profile[open]')
        self.assertIn('127998', dialog.inner_text())
        self.assertIn('2024–25 · College · Duke', dialog.inner_text())
        self.assertFalse(p.evaluate('!!researchData.pro'))
        dialog.get_by_role('button', name='Open in NBA Lab: Cooper Flagg · 2025–26').click()
        p.get_by_text('Back to comparison', exact=True).click()
        self.assertTrue(profile.evaluate('e=>e===document.activeElement'))
        self.pick(71003)
        p.get_by_role('button', name='Profile: Rashaun Agee').click()
        self.assertIn('USC → Texas A&M', dialog.inner_text())
        self.assertTrue(dialog.evaluate('e=>e.scrollWidth<=e.clientWidth'))

    def test_coverage(self):
        p = self.page
        p.set_viewport_size({'width': 1280, 'height': 800})
        p.click('#compare')
        p.wait_for_selector('#lines tbody tr')
        panel = p.locator('#seasonDetail[open]')
        # The source corrects its gaps, so take any that is still open.
        gaps = [(pid, YEAR, 'Log gap') for pid, in lab(f"""SELECT player_id FROM nba_gaps JOIN nba_players USING(season,nba_id)
            WHERE season={YEAR} AND kind='player' ORDER BY 1 LIMIT 1""")]
        for pid, year, expected in [(70000001, 1952, '1951–52'), (70000054, 1950, '1949–50'), *gaps, (51469, 2026, 'All 2 teams combined')]:
            self.pick(pid)
            p.click(f'[data-advanced="{pid}:{year}"]')
            self.assertIn(expected, panel.inner_text())
            if year == 1952:
                panel.get_by_text('Per 36 minutes').click()
                self.assertEqual(panel.get_by_text('STL/36').locator('..').locator('b').inner_text(), '—')
            if year == 1950:
                self.assertIn('—', panel.inner_text())
            if pid != 51469:
                p.keyboard.press('Escape')
        panel.get_by_text('Open in NBA Lab', exact=True).click()
        self.assertEqual(p.input_value('#nbaMin'), '0')
        self.assertIn('15 games', p.inner_text('#nbaCard'))
        count = p.evaluate('nbaLab.players.filter(r=>r.season===2026).length')
        self.assertIn(f'{count} qualifiers', p.inner_text('#nbaCard'))

    def test_missing_and_ambiguous(self):
        p = self.page
        p.click('#compare')
        p.wait_for_selector('#lines tbody tr')
        p.evaluate("""async()=>{
          await Promise.all(labBundles.map(fetchBundle));
          const history=researchData.pro.players, col=data.nba.players[0].indexOf('player_id');
          history.push(history.find(r=>r[col]===127998).slice());
          researchData.pro.players=history.filter(r=>r[col]!==71877);
        }""")
        for key in ['127998:2026', '71877:2026']:
            p.click(f'[data-season-link="{key}"]')
            self.assertIn('No unique NBA link', p.inner_text('#lines'))
            self.assertFalse(p.is_visible('#nbaCard'))

    def test_late_success_does_not_navigate(self):
        p = self.page
        p.click('#compare')
        p.wait_for_selector('#lines tbody tr')
        p.evaluate("""()=>{
          const original=fetchBundle;
          fetchBundle=async key=>{await original(key);await new Promise(done=>window.releaseLoad=done)};
        }""")
        p.click('[data-season-link="127998:2026"]')
        p.wait_for_function('!!window.releaseLoad')
        p.click('#home')
        p.evaluate('releaseLoad()')
        p.wait_for_selector('#historyList')
        self.assertFalse(p.is_visible('#nbaCard'))
        self.assertFalse(p.evaluate('proReady'))

    def test_http_retry_and_interrupted_load(self):
        p = self.page
        if not p.url.startswith('http'):
            self.skipTest('Requires an isolated HTTP preview')
        held = []
        files = '**/bundle-pro.*'  # Compressed first, then the uncompressed fallback.
        p.route(files, lambda r: held.append(r), times=1)
        p.click('#compare')
        link = p.locator('[data-season-link="127998:2026"]')
        link.wait_for()
        self.assertFalse(held)
        with p.expect_request(files):
            link.click()
        p.click('#home')
        p.route(files, lambda r: r.abort())
        held.pop().abort()
        p.wait_for_function("!pending.has('pro')")
        self.assertFalse(p.is_visible('#nbaCard'))
        p.click('#compare')
        link.click()
        retry = p.locator('#lines').get_by_text('Retry', exact=True)
        retry.wait_for()
        p.unroute(files)
        retry.click()
        p.wait_for_selector('#nbaCard[open]')
        self.assertIn('2025–26', p.inner_text('#nbaCard'))

    def test_advanced(self):
        p = self.page
        requests = []
        p.on('request', lambda r: requests.append(r.url) if 'bundle-pro.' in r.url else None)
        p.set_viewport_size({'width': 402, 'height': 850})
        p.click('#compare')
        p.wait_for_selector('#lines tbody tr')
        self.assertFalse(p.evaluate('!!window.researchData.pro'))
        action = p.get_by_role('button', name='Advanced stats: Cooper Flagg · 2025–26')
        self.assertEqual(action.count(), 1)
        action.press('Enter')
        panel = p.locator('#seasonDetail[open]')
        panel.wait_for()
        self.assertTrue(panel.evaluate('e=>e.scrollWidth<=e.clientWidth'))
        stats = panel.locator('.labStats div').evaluate_all('els=>Object.fromEntries(els.map(e=>[e.firstChild.textContent,e.lastChild.textContent]))')
        self.assertEqual(stats['TS%'], '54.78')
        self.assertEqual(stats['USG%'], '26.4')
        self.assertEqual(stats['MIN'], '2,343.86')
        self.assertEqual(stats['PTS/100'], '29.31')
        panel.get_by_text('Open in NBA Lab', exact=True).click()
        self.assertIn(stats['TS%'], p.inner_text('#nbaCard'))
        p.get_by_text('Back to comparison', exact=True).click()
        self.assertTrue(action.evaluate('e=>e===document.activeElement'))
        year = release()['active']
        current = p.locator(f'#lines button[data-advanced$=":{year}"]').first
        local_id = int(current.get_attribute('data-advanced').split(':')[0])
        current.click()
        for field in ('nbaThrough', 'ratingsThrough', 'contextThrough'):
            self.assertIn(release()[field], panel.inner_text())
        panel.get_by_text('Per 100 possessions', exact=True).click()
        from playwright.sync_api import expect
        player, points, poss = lab("""SELECT nba_id,points,poss FROM nba_players
            WHERE season=? AND player_id=?""", year, local_id)[0]
        covered = player in payload(f'nba-{year}.js')['per100']
        expected = p.evaluate('n=>n.toLocaleString("en-US",{maximumFractionDigits:2})',
                              100 * points / poss) if covered else '—'
        expect(panel.locator('div').filter(has_text='PTS/100').last.locator('b')).to_have_text(expected)
        if not covered:
            panel.get_by_text('Per 100 unavailable:', exact=False).wait_for()
        self.assertEqual(len(requests), 1)

    def test_alumni_and_native_lab(self):
        p = self.page
        p.locator('#alumni button').first.click()
        p.wait_for_selector('#lines tbody tr')
        self.assertEqual(p.evaluate('ids.length'), 1)
        p.click('#nba')
        p.fill('#nbaMin', '0')
        p.click('#nbaTable tbody button')
        self.assertNotIn('Back to comparison', p.inner_text('#nbaCard'))
        p.get_by_text('Compare season +', exact=True).click()
        pinned = p.inner_text('#nbaPins')
        self.assertTrue(pinned)
        p.click('#nbaTable tbody button')
        p.get_by_text('Career chart', exact=True).click()
        self.assertEqual(p.input_value('#level'), 'NBA')
        p.locator('[data-season-link]').first.click()
        p.get_by_text('Back to comparison', exact=True).click()
        p.click('#nba')
        self.assertEqual(p.inner_text('#nbaPins'), pinned)

    def pick(self, pid):
        self.page.fill('#search', str(pid))
        self.page.click('#hits button')

    def test_return(self):
        p = self.page
        p.click('#compare')
        p.wait_for_selector('#lines tbody tr')
        self.pick(10000961)
        self.pick(10001571)
        p.select_option('#metric', 'apg')
        p.select_option('#level', 'NBA')
        p.fill('#games', '5')
        p.click('#lines th:nth-child(2) button')
        p.click('#next')
        link = p.locator('#lines button[aria-label^="Open in NBA Lab"]').last
        link.focus()
        state = '() => [ids,sort,dir,page,scrollY,lines.scrollTop,lines.scrollLeft,document.activeElement.ariaLabel,metric.value,level.value,document.getElementById("games").value]'
        before = p.evaluate(state)
        link.press('Enter')
        p.wait_for_selector('#nbaCard[open]')
        back = p.get_by_role('button', name='Back to comparison')
        self.assertEqual(back.count(), 1)
        back.press('Enter')
        self.assertEqual(p.evaluate(state), before)

    def test_exact_season(self):
        p = self.page
        seasons = lab("SELECT season,team,games FROM nba_players WHERE name='Cooper Flagg' ORDER BY season")
        self.assertIn((2026, 'DAL', 70), seasons)
        p.click('#compare')
        p.wait_for_selector('#lines tbody tr')
        # College rows have a career button but no NBA season actions or club link.
        college = p.locator('#lines tr').filter(has_text='Duke')
        self.assertEqual(college.locator('button, a').all_text_contents(), ['Cooper Flagg'])
        self.assertEqual(college.locator('td:first-child button').get_attribute('aria-haspopup'), 'dialog')
        for season, club, gp in seasons:
            year, label = str(season), f'{season-1}–{season%100:02d}'
            link = p.get_by_role('button', name=f'Open in NBA Lab: Cooper Flagg · {label}')
            self.assertEqual(link.count(), 1, label)
            link.press('Enter')
            p.wait_for_selector('#nbaCard[open]')
            self.assertEqual(p.input_value('#nbaYear'), year)
            self.assertEqual(p.input_value('#nbaMode'), 'players')
            self.assertEqual(p.inner_text('#nbaCardTitle'), 'Cooper Flagg')
            self.assertIn(f'{label} · {club} · {gp} games', p.inner_text('#nbaCard'))
            p.keyboard.press('Escape')
            p.select_option('#nbaTeam', 'DEN')
            p.fill('#nbaSearch', 'jokic')
            p.fill('#nbaMin', '80')
            p.click('#compare')
