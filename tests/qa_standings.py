"""Conference standings on a matched preview (REVIEW_BUILD and REVIEW_URL)."""
import csv
from fractions import Fraction
import unittest

from qa_review import DashboardCase, lab, release, with_a_game

YEAR = release()['year']

EAST = 'ATL BOS BKN CHA CHI CLE DET IND MIA MIL NYK ORL PHI TOR WAS'.split()


def published():
    """ESPN's own records by team ID: overall and conference."""
    return {team: (overall, conf) for team, overall, conf in lab('SELECT team_id,record,conference_record FROM published_records')}


class Standings(DashboardCase):
    @property
    def conference(self):
        """The Big Ten, or another conference with results while the Big Ten waits for its first."""
        return lab('SELECT conference FROM registry WHERE season=? AND team_id=?', YEAR, with_a_game('college', 130))[0][0]

    @property
    def slug(self):
        return self.page.evaluate('standingsSlug', self.conference)

    def open(self, hash):
        self.page.goto(self.page.url.split('#')[0]+hash)
        self.page.wait_for_selector('#standings tbody tr')

    def altered(self, change, query=''):
        """Render the Big Ten from changed records. The page itself caches its field."""
        self.page.evaluate("""([change,query])=>{
            const peers=structuredClone(data.home.peers);new Function('peers',change)(peers);
            const root=document.querySelector('#teamContent');root.replaceChildren();
            standingsView(root,{state:parseStandings('#standings=college:big-ten-conference'+query),selected:'130',
                field:teamField({pro:false,year:data.home.year,schools:data.home.schools,peers,conferences:data.home.conferences})});
        }""", [change, query])

    def rows(self):
        """Visible table as dictionaries keyed by column."""
        return self.page.locator('#standings').evaluate('''t=>[...t.tBodies[0].rows].map(r=>({id:r.dataset.team,
            ...Object.fromEntries([...r.cells].map(c=>[c.dataset.key,c.firstChild.textContent]))}))''')

    def test_college_records_match_published(self):
        p, espn, seen = self.page, published(), []
        members = {}
        for team, name in lab(f'SELECT team_id,conference FROM registry WHERE season={YEAR} AND conference IS NOT NULL'):
            members.setdefault(name, set()).add(team)
        self.open('#standings=college:big-ten-conference')
        names = p.locator('#standingsConference option').all_text_contents()[1:]
        self.assertEqual(set(names), set(members))
        differences, unexplained = set(), []
        overall = {str(t): f'{w}-{l}' for t, w, l in lab(f'''SELECT team_id,count(*) FILTER(won),count(*) FILTER(NOT won)
            FROM team_context WHERE season={YEAR} GROUP BY 1''')}
        for name in names:
            p.select_option('#standingsConference', label=name)
            p.wait_for_function('n=>document.querySelector("h1").textContent===n+" standings"', arg=name)
            rows = self.rows()
            self.assertEqual({int(r['id']) for r in rows}, members[name], name)
            for r in rows:
                seen.append(r['id'])
                wins, losses = map(int, r['conf'].split('–'))
                if f'{wins}-{losses}' != espn[int(r['id'])][1]:
                    differences.add(r['id'])
                    # ESPN may lag. The page must say so beside the record.
                    note = p.locator(f'#standings tr[data-team="{r["id"]}"] [data-key=conf] small').inner_text()
                    self.assertEqual(note, 'ESPN: '+espn[int(r['id'])][1].replace('-', '–'))
                    if espn[int(r['id'])][0] == overall[r['id']]:
                        unexplained.append(r['id'])
            order = [(w/(w+l) if w+l else .5) for w, l in (map(int, r['conf'].split('–')) for r in rows)]
            self.assertEqual(order, sorted(order, reverse=True), name)
        self.assertEqual(len(seen), len(set(seen)))
        self.assertEqual(set(p.evaluate('Object.entries(data.home.peers).filter(([,t])=>t[11]).map(([id])=>id)')), differences)
        # ESPN has these teams' latest game, so lag is not the reason. Two such teams ended 2026; many mean our rule is wrong.
        self.assertLessEqual(len(unexplained), 10, unexplained)

    def test_neutral_event_games_do_not_count(self):
        """ESPN flags these early events as conference games but leaves them out of standings."""
        # Since 2020-21 every flagged neutral game in November and December was such an event, so find those by month too:
        # if the headlines our rule reads go missing, this must fail rather than skip.
        flagged = lab("""SELECT DISTINCT team_id,conference FROM team_context JOIN schedules USING(season,game_id)
            JOIN team_boxes USING(season,game_id,team_id) JOIN registry USING(season,team_id) WHERE season=? AND conference IS NOT NULL
            AND conference_competition AND neutral_site AND (coalesce(notes_headline,'')<>'' OR month(game_date)>10)""", YEAR)
        if not flagged:
            self.skipTest('No neutral conference event has been played')
        self.open('#standings=college:all')
        for team, name in flagged:
            self.page.select_option('#standingsConference', label=name)
            self.page.wait_for_selector(f'#standings tr[data-team="{team}"]')
            rows = {r['id']: r for r in self.rows()}
            games = lab(f"""SELECT count(*) FROM team_context JOIN schedules USING(season,game_id)
                WHERE season={YEAR} AND team_id=? AND conference_competition""", int(team))[0][0]
            self.assertLess(sum(map(int, rows[str(team)]['conf'].split('–'))), games)
        self.assertIn('early-season events', self.page.inner_text('#standingsNotes'))

    def test_nba(self):
        p = self.page
        self.open('#standings=nba:western-conference')
        for name, members in [('Western Conference', None), ('Eastern Conference', EAST)]:
            p.select_option('#standingsConference', label=name)
            p.wait_for_function('n=>document.querySelector("h1").textContent===n+" standings"', arg=name)
            rows = self.rows()
            clubs = {t for t, in lab('SELECT team FROM nba_media WHERE season=? AND nba_id=0', YEAR)}
            self.assertEqual({r['id'] for r in rows}, clubs & set(EAST) if members else clubs - set(EAST))
            here = tuple(r['id'] for r in rows)
            for r in rows:
                marks = ','.join('?'*len(here))
                w, l, cw, cl = lab(f'''SELECT count(*) FILTER(points>allowed),count(*) FILTER(points<allowed),
                    count(*) FILTER(points>allowed AND opponent IN ({marks})),count(*) FILTER(points<allowed AND opponent IN ({marks}))
                    FROM nba_game WHERE season={YEAR} AND team=?''', *here, *here, r['id'])[0]
                self.assertEqual((r['win'], r['conf']), (f'{w}–{l}', f'{cw}–{cl}'), r['id'])
                last = lab(f'''SELECT count(*) FILTER(points>allowed),count(*) FILTER(points<allowed) FROM (SELECT * FROM nba_game
                    WHERE season={YEAR} AND team=? ORDER BY game_date DESC,game_id DESC LIMIT 10)''', r['id'])[0]
                self.assertEqual(r['last'], '{}–{}'.format(*last))
            # Clubs without a game come last.
            share = [int(w)/(int(w)+int(l)) if int(w)+int(l) else -1 for w, l in (r['win'].split('–') for r in rows)]
            self.assertEqual(share, sorted(share, reverse=True))

    def test_links_back_and_reload(self):
        p = self.page
        base = p.url.split('#')[0]
        p.goto(base+'#team=college:150')
        p.wait_for_selector('#collegeLeaders')
        p.locator('#homeConf a').press('Enter')
        p.wait_for_selector('#standings tbody tr')
        self.assertEqual(p.url, base+'#standings=college:atlantic-coast-conference')
        self.assertEqual(p.locator('#standings [aria-current]').get_attribute('data-team'), '150')
        p.locator('#standings th[data-key=net] button').click()
        self.assertTrue(p.url.endswith('&sort=net'))
        first = self.rows()
        p.reload()
        p.wait_for_selector('#standings tbody tr')
        self.assertEqual(self.rows(), first)
        self.assertEqual(p.locator('#standings th[data-key=net]').get_attribute('aria-sort'), 'descending')
        p.locator('#standings th[data-key=net] button').click()
        self.assertTrue(p.url.endswith('&sort=-net'))
        # Teams without a rating stay last in both directions.
        turned = self.rows()
        self.assertEqual([r['id'] for r in turned if r['net'] != '—'], [r['id'] for r in first if r['net'] != '—'][::-1])
        for table in (first, turned):
            missing = [r['net'] == '—' for r in table]
            self.assertEqual(missing, sorted(missing))
        p.go_back()
        p.wait_for_selector('#collegeLeaders')
        self.assertEqual(p.url, base+'#team=college:150')
        # From a table, a team link opens that team, and Home always returns to a team.
        self.open('#standings=college:big-ten-conference')
        p.locator('#standings tr[data-team="130"] a').click()
        p.wait_for_selector('#collegeLeaders')
        self.assertTrue(p.url.endswith('#team=college:130'))
        p.go_back()
        p.wait_for_selector('#standings tbody tr')
        p.click('#home')
        p.wait_for_selector('#collegeLeaders')
        self.assertTrue(p.url.endswith('#team=college:130'))

    def test_back_focuses_the_link_that_was_followed(self):
        p = self.page
        base = p.url.split('#')[0]
        for address in ('#standings=college:all', '#standings=nba:all', '#standings=college:all&view=players'):
            for reload in (False, True):
                with self.subTest(address=address, reload=reload):
                    p.goto('about:blank')
                    p.goto(base+address)
                    p.wait_for_selector('#standings tbody tr')
                    if p.is_visible('#standingsPages'):
                        p.locator('#standingsPages button', has_text='Next').click()
                    links = p.locator('#standings tbody a[href^="#team"]')
                    link = links.nth(links.count()-1)
                    text, target, table = link.text_content(), link.get_attribute('href'), p.url
                    link.press('Enter')
                    p.wait_for_selector('#form')
                    self.assertTrue(p.url.endswith(target))
                    if reload:
                        p.reload()
                        p.wait_for_selector('#form')
                    p.go_back()
                    p.wait_for_function("""([text,target])=>{const a=document.activeElement;
                        return a.closest('#standings')&&a.textContent===text&&a.getAttribute('href')===target}""", arg=[text, target])
                    self.assertEqual(p.url, table)
                    self.assertTrue(p.evaluate("""()=>{const a=document.activeElement.getBoundingClientRect(),b=document.querySelector('.standingsScroll').getBoundingClientRect();
                        return a.bottom>b.top&&a.top<b.bottom&&a.bottom>0&&a.top<innerHeight}"""))

    def test_difference_from_espn_is_marked(self):
        p = self.page
        self.altered("peers[130][11]='7–3'")
        self.assertIn('ESPN: 7–3', p.locator('#standings tr[data-team="130"]').inner_text())
        self.assertIn('differs from the one ESPN publishes', p.inner_text('#standingsNotes'))

    def test_no_conference_games_sorts_as_even(self):
        teams = self.page.evaluate("data.home.conferences['Big Ten Conference']")
        self.altered(f"for(const id of {teams}){{peers[id][0]||=1;peers[id][7]=peers[id][8]=0}}peers[130][7]=1;peers[84][8]=1")
        rows = self.rows()
        self.assertEqual((rows[0]['id'], rows[-1]['id']), ('130', '84'))
        self.assertEqual({r['conf'] for r in rows[1:-1]}, {'0–0'})

    def test_copied_link(self):
        p = self.page
        self.open('#standings=nba:eastern-conference&sort=-pace')
        self.assertEqual(p.inner_text('#copyTeam').lower(), 'copy standings link')
        p.click('#copyTeam')
        self.assertTrue(p.input_value('#teamLink').endswith('#standings=nba:eastern-conference&sort=-pace'))

    def expected_leaders(self, league, column, per_game, limit=50):
        """Independent query: players on listed teams, one row per team."""
        source, team, player, games, share = {
            'nba': (f"SELECT team club,nba_id player,game_id,seconds/60 min,points pts,rebounds reb,assists ast,steals stl,blocks blk,plus_minus pm FROM nba_logs WHERE season={YEAR}",
                    'club', 'player', f'SELECT team club,count(*) n FROM nba_game WHERE season={YEAR} GROUP BY 1', .7),
            'college': (f"SELECT team_id club,athlete_id player,game_id,minutes min,points pts,rebounds reb,assists ast,steals stl,blocks blk FROM appearances JOIN registry USING(season,team_id) WHERE season={YEAR} AND conference IS NOT NULL AND did_not_play IS NOT true",
                        'club', 'player', f'SELECT team_id club,count(*) n FROM team_context WHERE season={YEAR} GROUP BY 1', .75)}[league]
        value = f'sum({column})*1.0/count(DISTINCT game_id)' if per_game else f'sum({column})'
        having = f'HAVING count(DISTINCT game_id)>={share}*any_value(n)' if per_game else ''
        return lab(f"""SELECT {team}::VARCHAR,{player}::VARCHAR,{value} v FROM ({source}) s JOIN ({games}) g USING(club)
            GROUP BY ALL {having} ORDER BY v DESC LIMIT {limit}""")

    def test_player_leaders(self):
        p = self.page
        for league in ('college', 'nba'):
            for column in ('pts', 'reb', 'ast', 'stl', 'blk')+(('pm',) if league == 'nba' else ()):
                for per_game in (True, False):
                    with self.subTest(league=league, column=column, per_game=per_game):
                        self.open(f"#standings={league}:all&view=players{'' if per_game else '&per=total'}&sort={column}")
                        expected = self.expected_leaders(league, column, per_game)
                        rows = self.rows()
                        shown = [float(r[column].replace(',', '').replace('+', '')) for r in rows]
                        self.assertTrue(expected)
                        self.assertEqual(len(shown), len(expected))
                        for a, (_, _, b) in zip(shown, expected):
                            self.assertAlmostEqual(a, float(b), delta=.051 if per_game else .001)
                        # Ties at the end of the page may be ordered differently.
                        cut = float(expected[-1][2])
                        keys = set(p.locator('#standings tbody tr').evaluate_all('r=>r.map(e=>e.dataset.team+":"+e.dataset.player)'))
                        self.assertLessEqual({f'{t}:{i}' for t, i, v in expected if float(v) > cut}, keys)

    def download(self):
        with self.page.expect_download() as save:
            self.page.click('#standingsCSV')
        with save.value.path().open(encoding='utf-8-sig') as f:
            return list(csv.DictReader(f))

    def exported(self, hash):
        self.open(hash)
        return {r['Team ID']: int(r['Rank']) for r in self.download() if r['Rank']}

    def conference_figures(self, conference):
        """Independent of the shipped rule and team_context: raw boxes, and opponents listed in the same conference."""
        return {str(team): row for team, *row in lab(r"""WITH sides AS (
              SELECT a.team_id,b.team_score pts,o.team_score allowed,m.duration,
                (b.field_goals_attempted+o.field_goals_attempted+.475*(b.free_throws_attempted+o.free_throws_attempted)
                 +b.total_turnovers+o.total_turnovers-b.offensive_rebounds-o.offensive_rebounds)/2 poss
              FROM registry a JOIN registry c ON c.season=a.season AND c.conference=a.conference
              JOIN team_boxes b ON b.season=a.season AND b.team_id=a.team_id AND b.opponent_team_id=c.team_id
              JOIN team_boxes o ON o.season=b.season AND o.game_id=b.game_id AND o.team_id=c.team_id
              JOIN schedules s ON s.season=b.season AND s.game_id=b.game_id
              LEFT JOIN (SELECT game_id,team_id,sum(minutes)/5 duration FROM games WHERE season=$1 GROUP BY ALL) m
                ON m.game_id=b.game_id AND m.team_id=b.team_id
              WHERE a.season=$1 AND a.conference=$2 AND b.team_score+o.team_score IS NOT NULL
                AND NOT regexp_matches(coalesce(s.notes_headline,''),'(?i)tourn|champ|round|final|playoff')
                AND (NOT s.neutral_site OR coalesce(s.notes_headline,'')=''))
            SELECT team_id,count(*),avg(pts),avg(allowed),avg(pts)-avg(allowed),
              100*(sum(pts) FILTER(poss>0)-sum(allowed) FILTER(poss>0))/sum(poss) FILTER(poss>0),
              100*sum(pts) FILTER(poss>0)/sum(poss) FILTER(poss>0),100*sum(allowed) FILTER(poss>0)/sum(poss) FILTER(poss>0),
              avg(40*poss/duration) FILTER(poss>0 AND duration BETWEEN 38 AND 70),count(*) FILTER(poss>0)
            FROM sides GROUP BY team_id""", release()['active'], conference)}

    def test_conference_games_match_boxes(self):
        """Every team in the two conferences with most conference games, and in the one with fewest."""
        p, season = self.page, release()['active']
        # Membership cannot check a team ESPN lists in two groups, a conference split into divisions, or independents.
        names = [name for name, in lab("""SELECT a.conference FROM registry a LEFT JOIN team_context t USING(season,team_id)
            LEFT JOIN schedules s USING(season,game_id) LEFT JOIN registry o ON o.season=t.season AND o.team_id=t.opponent_team_id
            WHERE a.season=? AND a.conference NOT ILIKE '%independent%' GROUP BY 1
            HAVING count(*) FILTER(conference_competition AND o.conference IS DISTINCT FROM a.conference)=0
            ORDER BY count(*) FILTER(conference_competition) DESC,1""", season)]
        self.assertTrue(names)
        for name in names[:2]+names[-1:]:
            with self.subTest(conference=name):
                self.open('#standings=college:'+p.evaluate('standingsSlug', name)+'&games=conference')
                expected, shown, saved = self.conference_figures(name), self.rows(), self.download()
                members = lab('SELECT team_id FROM registry WHERE season=? AND conference=?', season, name)
                self.assertEqual({r['id'] for r in shown}, {str(t) for t, in members})
                for row, out in zip(shown, saved, strict=True):
                    self.assertEqual((row['id'], 'Conference only'), (out['Team ID'], out.get('Games')))
                    count, *values, rated = expected.get(row['id'], [0]+[None]*7+[0])
                    self.assertEqual((row['games'], out['Conf. GP'], out['Rated games']), (str(count), str(count), str(rated)))
                    self.assertEqual(sum(map(int, row['conf'].split('–'))), count)
                    for key, title, value in zip(('scored', 'allowed', 'margin', 'net', 'off', 'def', 'pace'),
                                                 ('PTS', 'Allowed', 'Margin', 'Raw net', 'Offense', 'Defense', 'Pace'), values):
                        if value is None:
                            self.assertEqual((row[key], out[title]), ('—', ''), (name, row['id'], key))
                        else:
                            self.assertAlmostEqual(float(out[title]), float(value), delta=1e-5, msg=(name, row['id'], key))
                            self.assertAlmostEqual(float(row[key]), float(value), delta=.0501, msg=(name, row['id'], key))

    def conference_sample(self, played, totals='', sort='net'):
        """The Big Ten with chosen conference records: {team: games}, all wins by 10 on 70 possessions."""
        self.altered(f"""data.home.confGames={{}};
            for(const id of data.home.conferences['Big Ten Conference']){{
                const n=({played!r})[id]||0;peers[id][0]||=1;peers[id][7]=n;peers[id][8]=0;
                if(n)data.home.confGames[id]=[80*n,70*n,n,80*n,70*n,70*n,n,68];
            }}{totals}""", '&games=conference&sort='+sort)
        return self.rows()

    def test_conference_games_beside_all_games(self):
        """Every conference figure carries the team's figure from the usual view."""
        name = max(self.page.evaluate("Object.entries(data.home.conferences).map(([n,ids])=>[ids.filter(i=>data.home.confGames[i]).length,n])"))[1]
        hash = '#standings=college:'+self.page.evaluate('standingsSlug', name)
        self.open(hash)
        usual = {r['id']: r for r in self.rows()}
        self.open(hash+'&games=conference')
        notes = self.page.locator('#standings').evaluate("""t=>[...t.tBodies[0].rows].map(r=>[r.dataset.team,
            Object.fromEntries([...r.cells].map(c=>[c.dataset.key,c.querySelector('small')?.textContent]))])""")
        self.assertEqual({team for team, _ in notes}, set(usual))
        for team, note in notes:
            for key in ('scored', 'allowed', 'margin', 'net', 'off', 'def', 'pace'):
                self.assertEqual(note[key].split(' · ')[0], 'All '+usual[team][key], (team, key))

    def test_small_conference_samples_are_not_ranked(self):
        """Fewer than five conference games: shown, listed after the others, and never ranked."""
        rows = self.conference_sample({130: 5, 84: 4, 127: 6}, 'data.home.confGames[84][0]=data.home.confGames[84][3]=999;data.home.confGames[127][3]=430')
        ranks = self.page.locator('#standings tbody tr td:first-child').all_inner_texts()
        self.assertEqual([r['id'] for r in rows[:3]], ['130', '127', '84'])  # 84 has by far the best rating.
        self.assertEqual(ranks[:3], ['1', '2', '—'])
        self.assertEqual({(r['net'], r['scored']) for r in rows[3:]}, {('—', '—')})
        self.assertEqual(set(ranks[3:]), {'—'})
        self.assertIn(f'3 of {len(rows)} teams have played a conference game; 2 have played five', self.page.inner_text('#standingsSample'))
        self.page.locator('#standings th[data-key=net] button').click()
        self.assertEqual([r['id'] for r in self.rows()[:3]], ['127', '130', '84'])
        self.assertEqual([r['Rank'] for r in self.download()][:4], ['2', '1', '', ''])
        # Records are the official order, so they keep their ranks.
        self.page.locator('#standings th[data-key=conf] button').click()
        self.assertNotIn('—', self.page.locator('#standings tbody tr td:first-child').all_inner_texts())

    def test_no_conference_games_yet(self):
        rows = self.conference_sample({})
        self.assertEqual({(r['conf'], r['games'], r['scored'], r['margin'], r['net'], r['off'], r['def'], r['pace']) for r in rows}, {('0–0', '0')+('—',)*6})
        self.assertIn('No team here has played a conference game yet', self.page.inner_text('#standingsSample'))
        self.assertEqual({r['PTS'] for r in self.download()}, {''})

    def test_full_conference_season_has_no_warning(self):
        teams = self.page.evaluate("data.home.conferences['Big Ten Conference']")
        rows = self.conference_sample({t: 20 for t in teams})
        self.assertEqual({(r['games'], r['net'], r['margin'], r['pace']) for r in rows}, {('20', '+14.3', '+10.0', '68.0')})
        self.assertEqual(set(self.page.locator('#standings tbody tr td:first-child').all_inner_texts()), {'1'})
        self.assertEqual(self.page.locator('#standingsSample').count(), 0)

    def test_missing_conference_boxes(self):
        """Ratings divide points and possessions from the same games, and say how many."""
        self.conference_sample({130: 6, 84: 6, 127: 6, 2509: 6}, """const c=data.home.confGames;
            c[130]=[480,420,4,300,280,280,3,70];c[84]=[480,420,0,null,null,null,0,null];delete c[127]""")
        shown = {r['id']: r for r in self.rows()}
        text = {t: self.page.locator(f'#standings tr[data-team="{t}"]') for t in ('130', '84', '127', '2509')}
        self.assertEqual([shown['130'][k] for k in ('games', 'scored', 'net', 'off', 'def', 'pace')], ['6', '80.0', '+7.1', '107.1', '100.0', '70.0'])
        self.assertEqual(text['130'].locator('[data-key=games] small').inner_text(), '4 rated')
        self.assertIn('3 of 6 games', text['130'].locator('[data-key=pace]').inner_text())
        self.assertEqual([shown['84'][k] for k in ('games', 'scored', 'margin', 'net', 'off', 'def', 'pace')], ['6', '80.0', '+10.0', '—', '—', '—', '—'])
        self.assertEqual(text['84'].locator('[data-key=games] small').inner_text(), '0 rated')
        self.assertEqual([shown['127'][k] for k in ('games', 'scored', 'margin', 'net', 'pace')], ['6', '—', '—', '—', '—'])
        self.assertEqual(text['2509'].locator('[data-key=games] small').count(), 0)
        # Four rated games are too few to rank a rating, though six games are enough for scoring.
        ranked = lambda team: text[team].locator('td').first.inner_text()
        self.assertEqual((ranked('2509'), ranked('130'), ranked('84')), ('1', '—', '—'))
        self.page.locator('#standings th[data-key=scored] button').click()
        self.assertEqual((ranked('2509'), ranked('130'), ranked('127')), ('1', '1', '—'))
        saved = {r['Team ID']: r for r in self.download()}
        self.assertEqual([(saved[t]['Rated games'], saved[t]['Pace games'], saved[t]['Offense']) for t in ('84', '127')], [('0', '0', '')]*2)
        self.assertEqual((saved['130']['Rated games'], saved['130']['Pace games']), ('4', '3'))

    def test_conference_scope_navigation(self):
        p = self.page
        base = p.url.split('#')[0]
        self.open('#standings=college:big-ten-conference')
        self.assertEqual(p.input_value('#standingsShow'), 'teams')
        usual, heads = self.rows(), list(self.download()[0])
        self.assertNotIn('Games', heads)
        p.focus('#standingsShow')
        p.keyboard.press('ArrowDown')
        p.wait_for_selector('#standings th[data-key=games]')
        self.assertEqual(self.focused(), 'standingsShow')
        self.assertEqual(p.url, base+'#standings=college:big-ten-conference&games=conference')
        # First, because phones cut the end of a long caption.
        self.assertTrue(p.inner_text('#standings caption').startswith('Conference games only'))
        p.locator('#standings th[data-key=off] button').click()
        self.assertTrue(p.url.endswith('&games=conference&sort=off'))
        shown = self.rows()
        p.click('#copyTeam')
        self.assertEqual(p.input_value('#teamLink').split('#')[1], p.url.split('#')[1])
        p.reload()
        p.wait_for_selector('#standings th[data-key=games]')
        self.assertEqual(self.rows(), shown)
        # A team page returns here. Going back again restores every game.
        p.locator('#standings tbody a').first.click()
        p.wait_for_selector('#collegeLeaders')
        p.go_back()
        p.wait_for_selector('#standings th[data-key=games]')
        self.assertEqual(self.rows(), shown)
        p.go_back()
        p.wait_for_selector('#standings th[data-key=last]')
        self.assertEqual(self.rows(), usual)
        # Conference links and searches keep the choice. Views without these figures drop it.
        self.open('#standings=college:all&games=conference&find=duke')
        p.locator('#standings tr[data-team="150"] td[data-key=conference] a').click()  # Other Dukes can rank higher.
        p.wait_for_function("location.hash==='#standings=college:atlantic-coast-conference&games=conference'")
        p.fill('#standingsFind', 'duke')
        p.select_option('#standingsShow', 'teams')
        p.wait_for_selector('#standings th[data-key=last]')
        self.assertTrue(p.url.endswith('#standings=college:atlantic-coast-conference&find=duke'))
        past = str(release()['active']-1)
        for hash in ('nba:all&games=conference', 'college:all&view=players&per=total&games=conference', f'college:all&season={past}&games=conference'):
            self.open('#standings='+hash)
            p.wait_for_function("!location.hash.includes('games=')")
            self.assertEqual(p.locator('#standings th[data-key=games]').count(), 0, hash)
        self.open('#standings=nba:all')
        self.assertEqual(p.locator('#standingsShow option').all_text_contents(), ['Teams', 'Player leaders'])

    def test_exact_ties_share_a_rank(self):
        """Ranks from whole-number totals, so averages cannot split a true tie."""
        nba = "SELECT team,sum(points)::INT,sum(allowed)::INT,count(*) FROM nba_game WHERE season={} GROUP BY 1"
        fields = {
            'nba:all': lab(nba.format(YEAR)), 'nba:all&season=2005': lab(nba.format(2005)),
            'college:all': lab(f'''SELECT team_id::VARCHAR,sum(team_score)::INT,sum(allowed)::INT,count(*) FROM team_context
                JOIN registry USING(season,team_id) WHERE season={YEAR} AND conference IS NOT NULL GROUP BY 1'''),
            'college:all&season=2026': lab('''SELECT school,round(ppg*10)::INT,round(allowed*10)::INT,10 FROM college_standings
                WHERE season=2026 AND ppg IS NOT NULL AND allowed IS NOT NULL''')}
        for route, totals in fields.items():
            for key, value in [('margin', lambda s, a, n: Fraction(a-s, n)), ('allowed', lambda s, a, n: Fraction(a, n))]:
                with self.subTest(route=route, key=key):
                    best = {team: value(*rest) for team, *rest in totals}
                    order = sorted(best.values())
                    if key == 'margin' and 'season' in route:
                        self.assertLess(len(set(order)), len(order))  # These finished seasons contain ties.
                    self.assertEqual(self.exported(f'#standings={route}&sort={key}'), {t: 1+order.index(v) for t, v in best.items()})

    def focused(self):
        return self.page.evaluate("document.activeElement.id||document.activeElement.textContent")

    def test_focus_is_kept(self):
        p = self.page
        self.open('#standings=college:all&page=2')
        p.get_by_role('button', name='First', exact=True).press('Enter')
        self.assertEqual(self.focused(), 'Next')
        p.get_by_role('button', name='Last', exact=True).press('Enter')
        self.assertEqual(self.focused(), 'Previous')
        for control, value, ready in [('#standingsShow', 'players', '[data-key=player]'), ('#standingsPer', 'total', '[data-key=player]'),
                                      ('#standingsConference', self.slug, '[data-key=player]'), ('#standingsSeason', '2026', '[data-key=srs]')]:
            p.focus(control)
            p.select_option(control, value)
            p.wait_for_function("([id,v])=>document.querySelector(id)?.value===v&&document.activeElement.matches(id)", arg=[control, value], timeout=3000)
            self.assertTrue(p.locator('#standings thead '+ready).count(), control)
        for route in ('college:'+self.slug, 'nba:all'):
            self.open(f'#standings={route}&view=players')
            name = p.locator('#standings tbody th button').nth(1)
            text = name.text_content()
            name.press('Enter')
            p.wait_for_selector('dialog[open]')
            p.keyboard.press('Escape')
            p.wait_for_selector('dialog[open]', state='detached')
            self.assertEqual(self.focused(), text, route)

    def test_late_profile_does_not_interrupt(self):
        p = self.page
        if not p.url.startswith('http'):
            self.skipTest('Requires HTTP interception')
        self.open(f'#standings=college:{self.slug}&view=players')
        held = []
        p.route('**/program-*.js*', lambda route: held.append(route))
        p.locator('#standings tbody th button').first.click()
        p.wait_for_function("document.querySelector('#standings tbody th button').disabled")
        p.focus('#standingsFind')  # Typing would redraw the table and remove the button.
        with p.expect_response('**/program-*.js*'):
            held[0].continue_()
        p.wait_for_timeout(300)
        self.assertEqual(p.locator('dialog[open]').count(), 0)
        self.assertEqual(self.focused(), 'standingsFind')

    def test_player_without_profile_keeps_focus(self):
        rows = lab(f"""SELECT any_value(athlete_display_name),athlete_id FROM appearances JOIN registry USING(season,team_id)
            WHERE season={YEAR} AND conference IS NOT NULL AND did_not_play IS NOT true
            GROUP BY team_id,athlete_id HAVING max(minutes)=0 ORDER BY athlete_id LIMIT 1""")
        if not rows:
            self.skipTest('Every player has recorded minutes')
        self.open('#standings=college:all&view=players&per=total')
        self.page.fill('#standingsFind', str(rows[0][1]))
        self.page.locator('#standings tbody th button').press('Enter')
        self.page.wait_for_function("document.activeElement.textContent.endsWith('No season profile')", timeout=3000)

    def test_focused_controls_are_not_covered(self):
        """The fixed name column and headings must not hide what a keyboard user reaches."""
        p = self.page
        p.set_viewport_size({'width': 320, 'height': 700})
        self.open('#standings=college:all&view=players&per=total')
        p.locator('#standings thead .name button').focus()
        def covered(key):
            p.keyboard.press(key)
            p.wait_for_timeout(60)
            return p.evaluate('''()=>{const e=document.activeElement,r=e.getBoundingClientRect();
                return e.closest('#standings')&&!e.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2))?e.textContent:null}''')
        self.assertEqual([c for c in (covered('Tab') for _ in range(45)) if c], [])
        self.assertEqual([c for c in (covered('Shift+Tab') for _ in range(45)) if c], [])

    def test_search_survives_totals(self):
        p = self.page
        self.open('#standings=college:all&view=players')
        p.fill('#standingsFind', 'Smith')
        for value, per in [('total', True), ('game', False)]:
            p.select_option('#standingsPer', value)
            p.wait_for_function("v=>location.hash.includes('per=total')===v&&document.querySelector('#standingsPer')", arg=per)
            self.assertEqual(p.input_value('#standingsFind'), 'Smith')
            self.assertIn('find=Smith', p.url)

    def test_leaders_navigation(self):
        p = self.page
        self.open('#standings=college:'+self.slug)
        p.select_option('#standingsShow', 'players')
        p.wait_for_selector('#standings th[data-key=player]')
        self.assertTrue(p.url.endswith(f'#standings=college:{self.slug}&view=players'))
        self.assertIn('75%', p.inner_text('#standingsNotes'))
        self.assertIn('College +/− is not shown', p.inner_text('#standingsNotes'))
        members = {str(t) for t, in lab(f"SELECT team_id FROM registry WHERE season={YEAR} AND conference=?", self.conference)}
        self.assertLessEqual({r['id'] for r in self.rows()}, members)
        name = p.locator('#standings tbody tr').first.locator('th button')
        player = name.inner_text()
        name.click()
        p.wait_for_selector('#modal[open]')
        self.assertEqual(player.lower(), p.text_content('#who').lower())
        p.keyboard.press('Escape')
        p.select_option('#standingsPer', 'total')
        p.wait_for_function("location.hash.includes('per=total')")
        self.assertIn('Totals include everyone', p.inner_text('#standingsNotes'))
        self.assertIn('0 minutes', p.inner_text('#standingsNotes'))
        with p.expect_download() as save:
            p.click('#standingsCSV')
        with save.value.path().open(encoding='utf-8-sig') as f:
            exported = list(csv.DictReader(f))
        count = lab(f"""SELECT count(*) FROM (SELECT DISTINCT team_id,athlete_id FROM appearances JOIN registry USING(season,team_id)
            WHERE season={YEAR} AND did_not_play IS NOT true AND conference=?)""", self.conference)[0][0]
        self.assertEqual(len(exported), count)
        self.assertEqual({r['Values'] for r in exported}, {'Totals'})

    def test_past_college_season(self):
        p = self.page
        self.open('#standings=college:big-ten-conference&season=2026')
        self.assertEqual(p.inner_text('h1'), 'Big Ten standings')
        self.assertIn('2025–26', p.inner_text('#kicker'))
        published = lab("SELECT school,conf_w||'–'||conf_l,wins||'–'||losses FROM college_standings WHERE season=2026 AND conference='Big Ten'")
        self.assertEqual({(r['id'], r['conf'], r['win']) for r in self.rows()}, set(published))
        self.assertEqual(p.locator('#standings tbody a').count(), 0)  # No verified team ID in this source.
        self.assertEqual(p.locator('#standingsShow').count(), 0)
        p.select_option('#standingsSeason', str(YEAR))
        p.wait_for_selector('#standings tr[data-team="130"]')
        self.assertEqual(p.inner_text('h1'), 'Big Ten Conference standings')
        p.goto(p.url.split('#')[0]+'#standings=college:all&season=1960')
        p.wait_for_function("document.querySelector('#standings caption')?.textContent.startsWith('1959–60')")
        total = lab('SELECT count(*) FROM college_standings WHERE season=1960')[0][0]
        self.assertIn(f'of {total}', p.inner_text('#standingsPages'))

    def test_conference_names_across_seasons(self):
        """Switching seasons keeps the conference. Unmatched names fall back to every team."""
        p = self.page
        pairs = lab(f"""SELECT a.conference,b.conference,count(*) n FROM college_standings a JOIN registry b USING(team_id)
            WHERE a.season={release()['completed']} AND b.season={YEAR} AND b.conference IS NOT NULL GROUP BY 1,2
            QUALIFY row_number() OVER(PARTITION BY a.conference ORDER BY n DESC)=1""")
        prior = lab('SELECT DISTINCT conference FROM college_standings WHERE season=? AND conference IS NOT NULL', release()['completed'])
        self.assertEqual({old for old, _, _ in pairs}, {name for name, in prior})
        now = p.evaluate('Object.keys(data.home.conferences)')
        for old, new, _ in pairs:
            found = p.evaluate('([names,old])=>findConference(names,standingsSlug(old))||null', [now, old])
            back = p.evaluate('([names,name])=>findConference(names,standingsSlug(name))||null', [[r[0] for r in pairs], new])
            self.assertEqual((found, back), (None, None) if old == 'WAC' else (new, old))
        # Every ESPN name since 2005 finds the archive conference holding most of the same teams.
        history = lab(f"""SELECT season,b.conference,a.conference FROM college_standings a JOIN registry b USING(season,team_id)
            WHERE season<{YEAR} AND a.conference IS NOT NULL AND b.conference IS NOT NULL GROUP BY 1,2,3
            QUALIFY row_number() OVER(PARTITION BY season,b.conference ORDER BY count(*) DESC)=1""")
        archive = {}
        for season, name in lab('SELECT DISTINCT season,conference FROM college_standings WHERE season BETWEEN 2005 AND ? AND conference IS NOT NULL', release()['completed']):
            archive.setdefault(season, []).append(name)
        found = p.evaluate('([rows,names])=>rows.map(([y,espn])=>findConference(names[y],standingsSlug(espn))||null)', [history, archive])
        self.assertEqual({(y, name) for (y, name, old), got in zip(history, found) if got != old}, set())
        self.assertIsNone(p.evaluate("findConference(['Metro','Big 8'],'metro-conference')||null"))
        self.open('#standings=college:southeastern-conference')
        p.select_option('#standingsSeason', '2026')
        p.wait_for_function("document.querySelector('h1').textContent==='SEC standings'")
        p.select_option('#standingsSeason', str(YEAR))
        p.wait_for_function("document.querySelector('h1').textContent==='Southeastern Conference standings'")
        self.open('#standings=college:wac&season=2026')
        self.assertEqual(p.inner_text('h1'), 'WAC standings')
        p.select_option('#standingsSeason', str(YEAR))
        p.wait_for_function("document.querySelector('h1').textContent==='NCAA Division I standings'")
        self.open('#standings=college:pac-12-conference&season=2026')
        self.assertIn('Showing every team', p.inner_text('#standingsMissing'))

    def test_leaders_retry(self):
        p = self.page
        if not p.url.startswith('http'):
            self.skipTest('Requires HTTP interception')
        p.route(f'**/college-{YEAR}.js*', lambda route: route.abort())
        p.goto(p.url.split('#')[0]+'#standings=college:all&view=players')
        retry = p.get_by_role('button', name='Retry')
        retry.wait_for()
        p.unroute(f'**/college-{YEAR}.js*')
        retry.click()
        p.wait_for_selector('#standings th[data-key=player]')
        self.assertTrue(p.url.endswith('#standings=college:all&view=players'))

    def test_past_nba_season(self):
        p = self.page
        self.open('#standings=nba:western-conference&season=2005')
        rows = {r['id']: r for r in self.rows()}
        self.assertEqual(len(rows), 15)
        self.assertIn('Seattle', p.locator('#standings tr[data-team=SEA]').inner_text())
        self.assertEqual(p.locator('#standings tr[data-team=SEA] a').count(), 0)
        for team, wins, losses in lab("""SELECT team,count(*) FILTER(points>allowed),count(*) FILTER(points<allowed)
                FROM nba_game WHERE season=2005 GROUP BY team"""):
            if team in rows:
                self.assertEqual((rows[team]['win'], wins+losses), (f'{wins}–{losses}', 82))

    def test_unknown_conference(self):
        p = self.page
        p.goto(p.url.split('#')[0]+'#standings=college:nowhere')
        p.wait_for_selector('#collegeLeaders')
        self.assertIn('Unknown conference', p.inner_text('#teamWarning'))

    def test_csv_and_dates(self):
        p = self.page
        self.open('#standings=college:big-12-conference')
        with p.expect_download() as save:
            p.click('#standingsCSV')
        with save.value.path().open(encoding='utf-8-sig') as f:
            exported = list(csv.DictReader(f))
        self.assertEqual([r['Team ID'] for r in exported], [r['id'] for r in self.rows()])
        self.assertEqual({r['Through'] for r in exported}, {release()['collegeThrough']})
        self.assertIn('Raw net', exported[0])
        self.assertIn(release()['collegeThrough'], p.inner_text('#standingsNotes'))
        self.assertIn('not adjusted for schedule', p.inner_text('#standingsNotes'))

    def test_search_opens_standings(self):
        p = self.page
        p.set_viewport_size({'width': 1280, 'height': 900})
        p.fill('#siteSearch', 'Big Ten')
        p.locator('#siteHits [role=option]').filter(has_text='Big Ten Conference').click()
        p.select_option('#conferenceSeason', '2026')
        p.locator('#conferenceView').get_by_role('link', name='Standings').click()
        p.wait_for_function("document.querySelector('h1').textContent==='Big Ten standings'")
        self.assertTrue(p.url.endswith('#standings=college:big-ten&season=2026'))
        p.fill('#siteSearch', 'Big Ten')
        p.locator('#siteHits [role=option]').filter(has_text='Big Ten Conference').click()
        p.locator('#conferenceView').get_by_role('link', name='Standings').click()
        p.wait_for_function("document.querySelector('h1').textContent==='Big Ten Conference standings'")
        self.assertFalse(p.locator('#conferenceView').is_visible())
        self.assertTrue(p.url.endswith('#standings=college:big-ten-conference'))

    def test_layout(self):
        p = self.page
        for width in (320, 390, 768, 1440):
            p.set_viewport_size({'width': width, 'height': 800})
            for hash in ('#standings=college:atlantic-coast-conference', '#standings=college:all&games=conference', '#standings=nba:western-conference',
                         '#standings=college:all&sort=net', '#standings=nba:all&view=players'):
                self.open(hash)
                self.assertTrue(p.evaluate('document.documentElement.scrollWidth<=innerWidth'), (width, hash))
                for id in ('#standingsConference', '#standingsFind', '#standingsCSV'):
                    self.assertGreaterEqual(p.locator(id).bounding_box()['height'], 30, (width, id))
        self.assertTrue(p.is_visible('#standings caption'))

    def test_one_ranking_everywhere(self):
        """The strip, comparison table and standings must agree on one team's national rank."""
        p, team = self.page, with_a_game('college', 150)
        home = lab('SELECT conference FROM registry WHERE season=? AND team_id=?', YEAR, team)[0][0]
        route = '#standings=college:'+p.evaluate('standingsSlug', home)
        p.goto(p.url.split('#')[0]+f'#team=college:{team}')
        p.wait_for_selector('#collegeLeaders')
        strip, local = p.locator('.teamStrip>div').nth(1).locator('.teamRank').all_inner_texts()
        self.assertIn('Raw', p.locator('.teamStrip>div').nth(1).inner_text())
        p.click('#peerTable summary')
        self.assertIn(strip.replace(' of ', '/'), p.inner_text('#peerTable tbody'))
        self.assertIn(local.replace(' of ', '/').replace(' in conf.', ' in conference'), p.inner_text('#peerTable tbody'))
        self.open(route)
        self.assertIn(strip, p.locator(f'#standings tr[data-team="{team}"] td[data-key=net]').inner_text())
        self.open(route+'&sort=net')
        self.assertEqual(p.locator(f'#standings tr[data-team="{team}"] td').first.inner_text(), local.split()[0][1:])


if __name__ == '__main__':
    unittest.main()
