"""Current-season evidence links, checked against paired results, not names or dates."""
from qa_review import DashboardCase, lab, payload, release, show


class Evidence(DashboardCase):
    def follow(self, link, expected):
        p = self.page
        self.assertEqual(link.get_attribute('href'), expected)
        link.press('Enter')
        p.wait_for_selector('#linkedGame caption')
        self.assertTrue(p.url.endswith(expected))
        self.assertFalse(p.locator('dialog[open]').count())
        p.go_back()
        p.wait_for_function('h=>document.activeElement.hash===h', arg=expected)
        self.assertTrue(link.evaluate('a=>a===document.activeElement'))

    def test_back_after_replacing_brief_player(self):
        p = self.page
        _, row, _ = self.paired_film()
        original = p.inner_text('#school')
        row.locator('input').check()
        p.click('#makeBrief')
        p.locator('#filmBrief li a').first.click()
        p.wait_for_selector('#linkedGame tbody button')
        for button in p.locator('#linkedGame tbody button').all():
            button.click()
            p.wait_for_function("b=>!b.disabled", arg=button.element_handle())
            if p.is_visible('#modal'):
                if p.inner_text('#school') != original:
                    break
                p.keyboard.press('Escape')
        self.assertTrue(p.is_visible('#modal'))
        p.go_back()
        p.wait_for_selector('#lines tbody button')
        p.evaluate('new Promise(requestAnimationFrame)')
        self.assertFalse(p.locator('dialog[open]').count())
        self.shortlist_works()

    def test_recent_opponent_focus(self):
        p = self.page
        team = str(lab("""SELECT t.team_id FROM team_context t JOIN registry r USING(season,team_id)
            JOIN registry o ON o.season=t.season AND o.team_id=t.opponent_team_id
            WHERE t.season=? ORDER BY t.team_id LIMIT 1""", release()['year'])[0][0])
        p.select_option('#homeCollege', team)
        self.shown(team)
        p.locator('#form details').evaluate_all('ds=>ds.forEach(d=>d.open=true)')
        link = p.locator('#form .teamLine b a').first
        opponent = link.get_attribute('href').split(':')[1]
        game = link.locator('xpath=ancestor::div[@class="teamLine"]//strong/a').get_attribute('href')
        link.press('Enter')
        self.shown(opponent)
        p.go_back()
        self.shown(team)
        origin = p.locator(f'#form .teamLine:has(a[href="{game}"]) b a')
        origin.wait_for()
        p.wait_for_function('a=>document.activeElement===a', arg=origin.element_handle())

    def test_resize_evidence(self):
        p = self.page
        p.click('#peerTable summary')
        link = p.locator('#peerTable th a').first
        self.assertGreaterEqual(link.bounding_box()['height'], 44)
        p.set_viewport_size({'width': 1440, 'height': 900})
        self.assertEqual(link.evaluate('a=>getComputedStyle(a).minHeight'), '24px')
        p.set_viewport_size({'width': 390, 'height': 844})
        self.assertGreaterEqual(link.bounding_box()['height'], 44)

    def test_board_links(self):
        p = self.page
        p.set_viewport_size({'width': 1440, 'height': 900})
        p.click('#scout')
        p.wait_for_selector('#lines tbody button')
        expected = p.evaluate("""()=>rows.slice(0,30).map(r=>{
            const team=r[SC.team_id],conf=r[SC.conference];
            return data.home.peers[team]?['#team=college:'+team,
                ...(data.home.conferences[conf]?.includes(team)?['#standings=college:'+standingsSlug(conf)]:[])]:[]
        })""")
        actual = p.locator('#lines tbody tr').evaluate_all('rs=>rs.map(r=>Array.from(r.querySelectorAll("a"),a=>a.hash))')
        self.assertEqual(actual, expected)
        self.assertEqual(p.locator('#summary button').count(), min(3, len(expected)))
        self.assertEqual(p.locator('#summary a').evaluate_all('as=>as.map(a=>a.hash)'),
                         [links[0] for links in expected[:3] if links])
        p.locator('#summary button').first.press('Enter')
        p.wait_for_selector('#modal[open]')
        self.assertIn(str(p.evaluate('rows[0][SC.athlete_id]')), p.inner_text('#school'))
        p.keyboard.press('Escape')
        previous = p.locator('#season option').evaluate_all('os=>os.find(o=>!o.selected).value')
        p.select_option('#season', previous)
        p.wait_for_function('y=>rows.length&&rows[0][SC.season]===+y', arg=previous)
        self.assertFalse(p.locator('#lines tbody a,#summary a').count())

    def test_chart_text(self):
        p = self.page
        p.click('#scout')
        p.wait_for_selector('#lines tbody button')
        p.click('#plotBuilder > summary')
        p.wait_for_selector('#scatter circle')
        self.assertTrue(p.locator('#scatter details summary').count())
        p.locator('#scatter details summary').press('Enter')
        p.wait_for_selector('#scatter li button')
        self.assertEqual(p.locator('#scatter li').all_text_contents(),
                         p.locator('#scatter circle title').all_text_contents())
        p.locator('#scatter li button').first.press('Enter')
        p.wait_for_selector('#modal[open]')
        self.assertEqual(p.inner_text('#who'), p.locator('#scatter li button').first.text_content())
        p.keyboard.press('Escape')
        p.click('#compare')
        p.wait_for_selector('#chart circle')
        self.assertEqual(p.locator('#chart svg desc').text_content(),
                         '; '.join(p.locator('#chart circle title').all_text_contents()))

    def test_career_destinations(self):
        p = self.page
        p.click('#compare')
        p.wait_for_selector('#lines tbody tr')
        players = p.evaluate("""()=>data.players[1].filter(([id,,year,level,club])=>
            year===release.year&&level==='NBA'&&nbaLab.lookup(id,year)?.team===club&&
            nbaLab.teams.some(t=>t.team===club&&t.season===year)&&
            people.get(id).filter(r=>r[2]===year&&r[3]===level).length===1)
            .slice(0,2).map(r=>[r[0],r[4]])""")
        self.assertEqual(len(players), 2)
        p.select_option('#level', 'NBA')
        p.evaluate('ps=>{ids=ps.map(r=>r[0]);render()}', players)
        p.click('#playerMatrix summary')
        p.select_option('#pairSeason', 'NBA:'+str(release()['year']))
        self.assertEqual(p.locator('#pairResult a').evaluate_all('as=>as.map(a=>a.hash)'),
                         ['#team=nba:'+club for _, club in players])
        p.locator('#lines th:nth-child(2) button').click()
        for i, (pid, club) in enumerate(players):
            row = p.locator('#lines tbody tr').nth(i)
            self.assertEqual(row.locator('a').get_attribute('href'), '#team=nba:'+club)
            for button in (row.locator('td:first-child button'), p.locator('#pairResult button').nth(i),
                           p.locator('#summary button').nth(i)):
                button.press('Enter')
                p.wait_for_selector('#profile[open]')
                self.assertIn(f'Pathways ID {pid} ·', p.inner_text('#profile'))
                self.assertEqual(p.locator('#profile a').evaluate_all('as=>as.map(a=>a.hash)'),
                                 ['#team=nba:'+club])
                p.keyboard.press('Escape')
        self.assertEqual(p.locator('#lines tbody a').count(), 2)

    def test_recruit_exact_careers(self):
        p = self.page
        careers = {r[0] for r in payload('bundle-directory.js')['players']}
        groups = {}
        for provider, year, band, _, pid, *_ in payload('bundle-recruits.js'):
            groups.setdefault((provider, year, band), []).append(pid)
        (provider, year, band), members = next((key, ids) for key, ids in groups.items()
            if any(i in careers for i in ids) and any(i not in careers for i in ids))
        show(p, 'recruiting')
        p.select_option('#provider', provider)
        p.select_option('#year', str(year))
        p.click('#recruitDetail summary')
        p.wait_for_selector('#classRows tbody tr')
        p.select_option('#classBand', band)
        buttons = p.locator('#classRows tbody button')
        buttons.first.wait_for()
        self.assertFalse(p.evaluate('!!bundles.careers'))
        self.assertEqual(p.locator('#classRows tbody tr').evaluate_all(
            'rs=>rs.map(r=>!!r.cells[1].querySelector("button"))'), [i in careers for i in members])
        buttons.first.press('Enter')
        p.wait_for_selector('#profile[open]')
        self.assertIn(f'Pathways ID {next(i for i in members if i in careers)} ·', p.inner_text('#profile'))

    def test_gap_names(self):
        p = self.page
        show(p, 'quality')
        p.select_option('#gapSeason', 'all')
        p.wait_for_function('!!bundles.gaps && head.includes("NBA ID")')
        p.locator('#lines th:nth-child(2) button').click()
        current = p.evaluate("""()=>rows.slice(0,30).filter(r=>r[1]===release.year&&
            Array.from($('homeNBA').options).some(o=>o.value===r[2])).map(r=>'#team=nba:'+r[2])""")
        self.assertEqual(p.locator('#lines tbody a').evaluate_all('as=>as.map(a=>a.hash)'), current)
        p.click('#collegeGapLink')
        p.wait_for_function('head.includes("Team ID")')
        expected = p.evaluate("""()=>rows.slice(0,30).filter(r=>Array.from($('homeCollege').options)
            .some(o=>o.value===String(r[7]))).map(r=>'#team=college:'+r[7])""")
        self.assertEqual(p.locator('#lines tbody td:nth-child(3) a').evaluate_all('as=>as.map(a=>a.hash)'), expected)

    def paired_film(self):
        p = self.page
        year = release()['year']
        team, player, game, opponent = lab("""SELECT g.team_id,g.athlete_id,g.game_id,t.opponent_team_id
            FROM games g JOIN team_context t USING(season,team_id,game_id)
            JOIN scouting s USING(season,team_id,athlete_id)
            JOIN registry r ON r.season=t.season AND r.team_id=t.opponent_team_id
            WHERE g.season=? AND r.conference IS NOT NULL AND s.conference IS NOT NULL
            ORDER BY g.game_id,g.team_id,g.athlete_id LIMIT 1""", year)[0]
        p.click('#scout')
        p.wait_for_selector('#lines tbody button')
        p.evaluate('([id,pid])=>detail(board.find(r=>r[SC.team_id]===id&&r[SC.athlete_id]===pid))', [team, player])
        p.click('#filmLog summary')
        p.wait_for_selector('.filmRows tbody tr')
        expected = f'#team=college:{team}&game={game}'
        link = p.locator(f'.filmRows a[href="{expected}"]')
        self.assertEqual(link.count(), 1)
        row = link.locator('xpath=ancestor::tr')
        self.assertEqual(row.locator('a').last.get_attribute('href'), f'#team=college:{opponent}')
        return link, row, expected

    def test_wide_touch_names(self):
        p = self.browser.new_page(viewport={'width': 1024, 'height': 900}, has_touch=True)
        self.addCleanup(p.close)
        p.goto(self.page.url)
        p.click('#compare')
        p.wait_for_selector('#lines tbody tr')
        p.click('#playerMatrix summary')
        for selector in ('#lines tbody td:first-child button', '#pairResult button'):
            self.assertGreaterEqual(p.locator(selector).first.bounding_box()['height'], 44)

    def test_film(self):
        p = self.page
        link, row, expected = self.paired_film()
        self.follow(link, expected)
        row.locator('input').check()
        self.assertEqual(p.locator('.gameNote a').first.get_attribute('href'), expected)
        p.click('#makeBrief')
        self.follow(p.locator('#filmBrief li a').first, expected)
        self.assertTrue(p.is_visible('#filmBrief'))
        p.keyboard.press('Escape')
        self.assertTrue(p.is_visible('#filmLog'))

    def test_nba_log(self):
        p = self.page
        year = release()['year']
        game, team, opponent, player = lab("""SELECT g.game_id,g.team,g.opponent,l.nba_id
            FROM nba_game g JOIN nba_logs l USING(season,game_id,team)
            JOIN nba_players p USING(season,nba_id)
            WHERE g.season=? ORDER BY g.game_id,g.team,l.nba_id LIMIT 1""", year)[0]
        p.click('#nba')
        p.wait_for_selector('#nbaTable tbody button')
        p.evaluate('([yr,id])=>nbaLab.render({record:nbaLab.lookupNBA(id,yr),destination:"games"})', [year, player])
        p.wait_for_selector('#nbaGames table')
        expected = f'#team=nba:{team}&game={game}'
        link = p.locator(f'#nbaGames a[href="{expected}"]').first
        self.assertTrue(link.count())
        row = link.locator('xpath=ancestor::tr')
        for i, club in enumerate((team, opponent), 1):
            self.assertEqual(row.locator('td').nth(i).locator('a').get_attribute('href'), f'#team=nba:{club}')
        self.follow(link, expected)
        self.assertTrue(p.is_visible('#nbaGames'))
        p.keyboard.press('Escape')
        p.select_option('#nbaMode', 'teams')
        p.select_option('#nbaTeam', team)
        self.assertEqual(p.locator('#nbaTable tbody a').last.get_attribute('href'), f'#team=nba:{team}')
        p.click('#nbaTable tbody button')
        p.click('#nbaCard [data-games]')
        p.wait_for_selector('#nbaGames table')
        self.assertTrue(link.count())
        self.assertEqual(p.locator('#nbaCard p a').first.get_attribute('href'), f'#team=nba:{team}')

    def test_scout_destinations(self):
        p = self.page
        p.click('#scout')
        p.wait_for_selector('#lines tbody button')
        teams = p.evaluate("""() => board.filter(r=>data.home.peers[r[SC.team_id]]&&
            data.home.conferences[r[SC.conference]]?.includes(r[SC.team_id])).slice(0,2)
            .map(r=>[r[SC.team_id],r[SC.athlete_id],standingsSlug(r[SC.conference])])""")
        self.assertEqual(len(teams), 2)
        for team, player, slug in teams:
            p.evaluate('([id,pid])=>detail(board.find(r=>r[SC.team_id]===id&&r[SC.athlete_id]===pid))', [team, player])
            self.assertEqual(p.locator('#school a').evaluate_all('as=>as.map(a=>a.hash)'),
                             [f'#team=college:{team}', f'#standings=college:{slug}'])
            p.click('#scoutPin')
            p.keyboard.press('Escape')
        p.click('#scoutCount')
        self.assertEqual(p.locator('#scoutCompare tbody tr td:first-child button').count(), 2)
        self.assertEqual(p.locator('#scoutCompare tbody a').count(), 2)
        p.click('#scoutForm > summary')
        # Two cards load on their own; wait for both so the first link stays the first.
        p.wait_for_function("document.querySelectorAll('#scoutForm article details').length===2")
        p.locator('#scoutForm article summary').first.click()
        game = p.locator('#scoutForm li a[href*="&game="]').first
        self.assertTrue(game.count())
        self.follow(game, game.get_attribute('href'))

    def shortlist_works(self):
        """Pin and remove a player, and restore a search, as a visitor would."""
        p = self.page
        count = lambda: int(p.inner_text('#scoutCount').rsplit(' ', 1)[1])
        before = count()
        p.evaluate("detail(board.find(r=>!JSON.parse(localStorage['baseline.scout.v1']||'{\"pins\":[]}').pins.some(k=>String(k).includes(r[SC.athlete_id]))))")
        p.click('#scoutPin')
        p.keyboard.press('Escape')
        self.assertEqual(count(), before+1)
        p.locator('#scoutList').evaluate('el=>el.open=true')
        self.assertEqual(p.locator('#scoutCompare > table tbody tr').count(), before+1)
        p.locator('#scoutCompare button[aria-label^=Remove]').first.click()
        self.assertEqual((count(), p.locator('#scoutCompare > table tbody tr').count()), (before, before))
        p.fill('#find', 'a')
        p.click('#saveScout')
        p.fill('#find', '')
        p.click('#restoreScout')
        self.assertEqual(p.input_value('#find'), 'a')

    def test_back_focuses_table_link(self):
        p = self.page
        for box in ('#lines tbody', '#summary'):
            for pause in (0, 400):
                with self.subTest(box=box, pause=pause):
                    p.locator('#scout').click()
                    links = p.locator(f'{box} a.evidenceLink')
                    links.first.wait_for()
                    link = links.nth(links.count()-1)
                    text, target = link.inner_text(), link.get_attribute('href')
                    link.click()
                    p.wait_for_function('h=>location.hash===h', arg=target)
                    p.wait_for_timeout(pause)
                    p.go_back()
                    p.wait_for_function("""([box,text,target])=>{const a=document.activeElement;
                        return a.closest(box)&&a.textContent===text&&a.getAttribute('href')===target}""", arg=[box, text, target], timeout=5000)

    def test_back_after_opening_another_player(self):
        # The profile the visitor left is gone, so there is nothing to reopen and Scouting must carry on.
        p = self.page
        p.click('#scout')
        p.wait_for_selector('#lines tbody button')
        p.locator('#lines tbody button').first.click()
        p.click('#filmLog summary')
        p.locator('.filmRows a[href*="&game="]').first.click()
        p.locator('#linkedGame tbody button').first.click()
        p.wait_for_selector('#modal[open]')
        p.keyboard.press('Escape')
        p.go_back()
        p.wait_for_selector('#lines tbody button')
        self.assertFalse(p.locator('dialog[open]').count())
        self.shortlist_works()

    def test_back_to_a_changed_shortlist(self):
        p = self.page
        p.click('#scout')
        p.wait_for_selector('#lines tbody button')
        for i in range(2):
            p.locator('#lines tbody button').nth(i).click()
            p.click('#scoutPin')
            p.keyboard.press('Escape')
        p.click('#scoutCount')
        p.locator('#scoutCompare tbody a').first.click()
        p.wait_for_selector('#collegeLeaders button')
        for i in range(p.locator('#collegeLeaders button').count()):
            p.locator('#collegeLeaders button').nth(i).click()
            p.wait_for_selector('#scoutPin')
            if p.inner_text('#scoutPin').startswith('Add'):
                break
            p.keyboard.press('Escape')
        p.click('#scoutPin')
        p.keyboard.press('Escape')
        p.go_back()
        p.wait_for_selector('#lines tbody button')
        p.wait_for_function("document.querySelectorAll('#scoutCompare > table tbody tr').length===3")
        self.shortlist_works()

    def shown(self, team):
        """Wait until the whole team page is drawn, as a visitor would before pressing Back."""
        name = self.page.locator(f'#homeCollege option[value="{team}"]').text_content()
        self.page.wait_for_function('n=>document.querySelector("h1").textContent===n', arg=name)
        self.page.wait_for_selector('#historyList')
        self.page.wait_for_selector('#peerTable')

    def test_lab_heading_matches_its_table(self):
        p = self.page
        p.click('#nba')
        p.wait_for_selector('#nbaTable tbody button')
        p.locator('#nbaTable tbody button').first.click()
        p.locator('#nbaCard a[href^="#team=nba:"]').first.click()
        p.wait_for_selector('#shotLoad')
        p.click('#nba')
        p.wait_for_selector('#nbaTable tbody tr')
        p.select_option('#nbaMode', 'teams')
        year = p.select_option('#nbaYear', index=3)[0]
        p.wait_for_function("document.querySelector('h1').textContent==='NBA teams'")
        p.go_back()
        p.wait_for_selector('#shotLoad')
        p.go_back()
        p.wait_for_selector('#nbaCard[open]')
        self.assertEqual((p.input_value('#nbaMode'), p.input_value('#nbaYear')), ('teams', year))
        self.assertEqual(p.inner_text('h1'), 'NBA teams')
        self.assertIn(p.locator('#nbaYear option:checked').inner_text(), p.locator('#kicker').text_content())

    def test_comparison_reopens_only_on_back(self):
        p = self.page
        team = p.input_value('#homeCollege')
        p.click('#peerTable summary')
        p.select_option('#peerChoice', index=1)
        opponent = p.input_value('#peerChoice')
        p.locator('#peerTable th a').last.click()
        self.shown(opponent)
        p.select_option('#homeCollege', team)
        self.shown(team)
        self.assertFalse(p.locator('#peerTable').evaluate('el=>el.open'))

    def test_team_and_search_anchors(self):
        p = self.page
        team = p.input_value('#homeCollege')
        p.click('#teamFinder summary')
        p.fill('#teamQuery', team)
        self.assertEqual(p.locator('#teamResults a').first.count(), 1)
        self.assertEqual(p.locator('#teamResults a').first.get_attribute('href'), '#team=college:'+team)
        p.fill('#siteSearch', team)
        self.assertTrue(p.locator(f'#siteHits a[href="#team=college:{team}"]').count())
        p.keyboard.press('Escape')
        p.click('#peerTable summary')
        opponent = p.select_option('#peerChoice', index=1)[0]
        link = p.locator('#peerTable th a').last
        self.assertEqual(link.get_attribute('href'), '#team=college:'+opponent)
        link.click()
        self.shown(opponent)
        p.go_back()
        self.shown(team)
        p.wait_for_selector('#peerTable[open] #peerChoice')
        self.assertTrue(link.evaluate('a=>a===document.activeElement'))

    def test_group_profiles(self):
        p = self.page
        pairs = lab("""SELECT team FROM nba_lineup WHERE season=? AND net_rating IS NOT NULL
            AND poss>=200 AND size=2 ORDER BY team LIMIT 1""", release()['year'])
        if not pairs:
            self.skipTest('No pairs with 200 shared possessions yet')
        team = pairs[0][0]
        p.goto(p.url.split('#')[0]+'#team=nba:'+team)
        p.wait_for_selector('#tandems .teamLine')
        buttons = p.locator('#tandems .teamLine').first.locator('button')
        self.assertEqual(buttons.count(), 2)
        name = buttons.first.inner_text()
        buttons.first.click()
        p.wait_for_selector('#profile[open]')
        self.assertIn(name,p.inner_text('#profileTitle'))

    def test_box_context_and_sources(self):
        p = self.page
        team, game, rival = lab("""SELECT t.team_id,t.game_id,t.opponent_team_id FROM team_context t
            JOIN registry r USING(season,team_id)
            JOIN registry o ON o.season=t.season AND o.team_id=t.opponent_team_id
            WHERE t.season=? AND r.conference IS NOT NULL AND o.conference IS NOT NULL
            ORDER BY t.game_id,t.team_id LIMIT 1""",release()['year'])[0]
        p.goto(p.url.split('#')[0]+f'#team=college:{team}&game={game}')
        p.wait_for_selector('#linkedGame table')
        self.assertEqual(p.locator('#linkedGame > strong a').count(), 1)
        self.assertEqual(p.locator('#linkedGame > strong a').get_attribute('href'), f'#team=college:{rival}')
        self.assertEqual(p.locator('#linkedGame > p a').count(), 2)
        self.assertIn('on the floor',p.inner_text('#linkedGame'))
        self.assertIn('hoopR',p.inner_text('#linkedGame'))
        self.assertFalse(p.locator('a button,button a,a a,button button').count())

    def test_unpaired_observation(self):
        p = self.page
        # Drop the paired result, leaving the player's log in place.
        p.evaluate("""() => {
            const team=programs[$('homeCollege').value];
            const r=team.roster.find(row=>team.logs[row[SC.athlete_id]]?.length);
            delete team.boxes[team.logs[r[SC.athlete_id]][0][0]];
            detail(r);
        }""")
        p.click('#filmLog summary')
        row = p.locator('.filmRows tbody tr').first
        row.wait_for()
        self.assertEqual(row.locator('a').count(), 0)
        self.assertIn('No paired final', row.inner_text())

    def test_lab_back(self):
        p = self.page
        p.click('#nba')
        p.wait_for_selector('#nbaTable tbody button')
        p.select_option('#nbaMode', 'teams')
        link = p.locator('#nbaTable tbody a').first
        href = link.get_attribute('href')
        link.click()
        p.wait_for_selector('#shotLoad')
        p.go_back()
        p.wait_for_selector('#nbaTable tbody a:focus')
        self.assertEqual(link.get_attribute('href'),href)

    def test_more_destinations(self):
        p = self.page
        season = release()['year']
        p.click('#nba')
        p.wait_for_selector('#nbaTable tbody button')
        p.select_option('#nbaMode', 'teams')
        p.select_option('#nbaTeam', 'Eastern Conference')
        self.assertEqual(p.locator('#nbaCaption a[href="#standings=nba:eastern-conference"]').count(), 1)
        p.locator('#nbaTable tbody button').first.click()
        self.assertTrue(p.locator('#nbaCardTitle a').count())
        p.get_by_text('Compare season +', exact=True).click()
        self.assertTrue(p.locator('#nbaPins th a').count())
        p.select_option('#nbaYear',str(season-1))
        self.assertFalse(p.locator('#nbaTable a').count())
        p.locator('#nbaTable tbody button').first.click()
        p.click('#nbaCard [data-games]')
        p.wait_for_selector('#nbaGames table')
        self.assertFalse(p.locator('#nbaGames a').count())

    def test_alumni_club(self):
        p = self.page
        clubs = p.evaluate("""() => programs[$('homeCollege').value].alumni.map(id=>nbaLab.lookup(id,release.year))
            .filter(r=>r&&nbaLab.teams.some(t=>t.season===release.year&&t.team===r.team))""")
        if not clubs:
            self.skipTest('No current pro alumni for this program')
        self.assertTrue(p.locator('#alumni .teamLine a[href^="#team=nba:"]').count())

    def test_history_release_games(self):
        p = self.page
        team, game, date, opponent = lab("""SELECT t.team_id,t.game_id,b.game_date,t.opponent_team_id
            FROM team_context t JOIN team_boxes b USING(season,team_id,game_id)
            JOIN registry r ON r.season=t.season AND r.team_id=t.opponent_team_id
            WHERE t.season=? AND t.team_id=? AND r.conference IS NOT NULL
            ORDER BY b.game_date DESC,t.game_id LIMIT 1""",release()['year'],int(p.input_value('#homeCollege')))[0]
        p.fill('#historyDate',date.replace(year=date.year+4).isoformat())
        self.assertEqual(p.locator(f'#historyList a[href="#team=college:{team}&game={game}"]').count(),1)
        self.assertTrue(p.locator(f'#historyList a[href="#team=college:{opponent}"]').count())
