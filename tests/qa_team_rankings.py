"""Rank links and the comparison table on a team page."""
import csv
from qa_review import DashboardCase, lab, release, with_a_game

EAST = 'ATL BOS BKN CHA CHI CLE DET IND MIA MIL NYK ORL PHI TOR WAS'.split()
METRICS = ['Win %', 'Net rating', 'Offense', 'Defense', 'Pace']
# Midrank percentile and competition rank, from counts of better and equal values.
PLACES = """, long AS (UNPIVOT (SELECT id,member,win,net,off,-def AS def,pace FROM figures) ON win,net,off,def,pace INTO NAME metric VALUE v),
  r AS (SELECT id,member,metric,round(v,9) v FROM long WHERE isfinite(v))
  SELECT a.id::VARCHAR,a.metric,count(*) FILTER(b.v>a.v)+1,count(*),
    CASE count(*) WHEN 1 THEN 50 ELSE floor(100-100*(count(*) FILTER(b.v>a.v)+(count(*) FILTER(b.v=a.v)-1)/2)/(count(*)-1)+.5) END::INT
  FROM r a JOIN r b USING(metric,member) WHERE a.member=? GROUP BY a.id,a.metric,a.v"""
COLLEGE = """WITH sides AS (SELECT b.team_id id,b.team_score pts,o.team_score allowed,m.duration,
    (b.field_goals_attempted+o.field_goals_attempted+.475*(b.free_throws_attempted+o.free_throws_attempted)
     +b.total_turnovers+o.total_turnovers-b.offensive_rebounds-o.offensive_rebounds)/2 poss
    FROM team_boxes b JOIN team_boxes o ON o.season=b.season AND o.game_id=b.game_id AND o.team_id=b.opponent_team_id
    LEFT JOIN (SELECT game_id,team_id,sum(minutes)/5 duration FROM games WHERE season=$1 GROUP BY ALL) m
      ON m.game_id=b.game_id AND m.team_id=b.team_id
    WHERE b.season=$1 AND b.team_score+o.team_score IS NOT NULL),
  figures AS (SELECT id,any_value(r.conference) member,100*avg((pts>allowed)::INT) win,
    100*(sum(pts) FILTER(poss>0)-sum(allowed) FILTER(poss>0))/sum(poss) FILTER(poss>0) net,
    100*sum(pts) FILTER(poss>0)/sum(poss) FILTER(poss>0) off,100*sum(allowed) FILTER(poss>0)/sum(poss) FILTER(poss>0) def,
    avg(40*poss/duration) FILTER(poss>0 AND duration BETWEEN 38 AND 70) pace
    FROM sides JOIN registry r ON r.season=$1 AND r.team_id=id GROUP BY id)"""
NBA = f"""WITH figures AS (SELECT team id,team IN {tuple(EAST)} member,100*wins/games win,net_rating net,off_rating off,def_rating def,pace
    FROM nba_teams WHERE season=$1)"""

# Listed teams with a result. Until every team has one, the labels say so.
PLAYED = 'SELECT DISTINCT conference,team_id FROM registry JOIN team_context USING(season,team_id) WHERE season=? AND conference IS NOT NULL'


def teams(n):
    waiting = lab('SELECT count(*) FROM registry WHERE season=? AND conference IS NOT NULL', release()['year'])[0][0] > len(lab(PLAYED, release()['year']))
    return f"{n} team{'s'*(n != 1)}{' with a game'*waiting}"


class TeamRankings(DashboardCase):
    def setUp(self):
        super().setUp()
        self.start = self.page.url.split('#')[0]

    def rank(self, index, which=0):
        return self.page.locator('.teamStrip>div').nth(index).locator('.teamRank').nth(which)

    def table(self):
        self.page.wait_for_selector('#standings tbody tr')
        return self.page.locator('#standings tbody tr')

    def test_field(self):
        # The top team opens on page 1, where First is disabled. The other needs a later page.
        order = self.page.evaluate('''()=>teamField({pro:false,year:data.home.year,schools:data.home.schools,peers:data.home.peers,conferences:data.home.conferences})
            .teams.filter(t=>Number.isFinite(t.values[1])).sort((a,b)=>b.values[1]-a.values[1]).map(t=>[t.id,t.name])''')
        for team, name in (order[0], order[min(120, len(order)-1)]):
            with self.subTest(team=name):
                self.check_field(team, name, len(order))

    def check_field(self, team, name, rated):
        p = self.page
        p.goto('about:blank')
        p.goto(self.start+'#team=college:'+team)
        p.wait_for_selector('.teamRank')
        self.assertEqual(p.locator('.teamStrip .teamRank').count(), 12)
        text = self.rank(1).inner_text()
        self.rank(1).press('Enter')
        rows = self.table()
        # Land on the page holding the selected team, highlighted, with the same rank.
        own = p.locator('#standings [aria-current]')
        self.assertEqual(own.get_attribute('data-team'), team)
        self.assertEqual(own.locator('td').first.inner_text(), text.split()[0][1:])
        p.wait_for_function('''()=>{const head=document.querySelector('#standings thead th').getBoundingClientRect(),
            row=document.querySelector('#standings [aria-current]').getBoundingClientRect();
            return head.top>=0&&head.bottom<=row.top&&row.bottom<=innerHeight}''')
        with p.expect_download() as dl:
            p.click('#standingsCSV')
        with dl.value.path().open(encoding='utf-8-sig') as f:
            exported = list(csv.DictReader(f))
        total = p.evaluate('data.home.schools.length')
        self.assertEqual(len(exported), total)
        place = [r['Team ID'] for r in exported].index(team)
        self.assertEqual(text, f"#{exported[place]['Rank']} of {rated}")
        self.assertIn(f'{place//50*50+1}–', p.inner_text('#standingsPages'))
        values = [float(r['Raw net']) for r in exported if r['Raw net']]
        self.assertEqual(values, sorted(values, reverse=True))
        first = p.get_by_role('button', name='First', exact=True)
        self.assertEqual(first.is_disabled(), place < 50)
        if place >= 50:
            first.click()
        self.assertEqual((rows.count(), rows.first.locator('td').first.inner_text()), (50, '1'))
        duke = str(with_a_game('college', 150))
        search = p.locator(f'#homeCollege option[value="{duke}"]').text_content()
        p.get_by_role('button', name='Next', exact=True).click()
        self.assertIn('51–100', p.inner_text('#standingsPages'))
        p.get_by_role('button', name='Last', exact=True).click()
        self.assertEqual(rows.count(), total % 50 or 50)
        last = rows.first.inner_text()
        p.reload()
        self.assertEqual(self.table().first.inner_text(), last)
        p.get_by_role('button', name='Show '+name).click()
        self.assertTrue(p.evaluate("document.activeElement.closest('tr').hasAttribute('aria-current')"))
        p.fill('#standingsFind', search)
        self.assertEqual(rows.count(), 1)
        self.assertEqual(rows.first.locator('td').first.inner_text(), next(r['Rank'] for r in exported if r['Team ID'] == duke))
        rows.first.locator('th a').click()
        p.wait_for_function('id=>location.hash==="#team=college:"+id', arg=duke)
        p.wait_for_selector('#collegeLeaders')
        p.go_back()
        self.table()
        self.assertEqual(p.input_value('#standingsFind'), search)

    def test_nba_and_back(self):
        p = self.page
        p.click('#homePro')
        p.wait_for_selector('.teamRank')
        club = with_a_game('nba', p.input_value('#homeNBA'))
        p.select_option('#homeNBA', club)
        p.wait_for_selector(f'#rotation[data-team={club}]')
        self.rank(3).click()
        rows = self.table()
        self.assertEqual(rows.count(), p.evaluate('nbaLab.teams.filter(t=>t.season===data.home.year).length'))
        value = lambda row: float(row.locator('[data-key=def]').inner_text())
        self.assertEqual(rows.first.locator('td').first.inner_text(), '1')
        ranked = lab('SELECT count(*) FROM nba_teams WHERE season=? AND def_rating IS NOT NULL', release()['year'])[0][0]
        self.assertLess(value(rows.first), value(rows.nth(ranked-1)))
        p.go_back()
        p.wait_for_selector('.teamStrip .teamRank')
        p.wait_for_function("document.activeElement.closest('.teamStrip>div')===document.querySelectorAll('.teamStrip>div')[3]", timeout=2000)
        self.assertEqual(p.input_value('#homeNBA'), club)
        text = self.rank(5, 1).inner_text()
        self.rank(5, 1).click()
        self.assertEqual(self.table().count(), 15)
        self.assertEqual(p.locator('#standings [aria-current] td').first.inner_text(), text.split()[0][1:])

    def compare(self, hash):
        p = self.page
        p.goto(self.start+hash)
        p.wait_for_function('hash=>location.hash===hash&&document.querySelector("#teamContent>#form")', arg=hash)
        p.click('#peerTable > summary')
        p.wait_for_selector('#peerTable tbody tr')

    def cells(self, column=1):
        """Value, then each small line, by row."""
        return self.page.locator('#peerTable tbody tr').evaluate_all(
            '(rows,i)=>rows.map(r=>[...r.cells[i].children].map(el=>el.textContent))', column)

    def saved(self):
        with self.page.expect_download() as dl:
            self.page.click('#peerCSV')
        with dl.value.path().open(encoding='utf-8-sig') as f:
            return list(csv.DictReader(f))

    def change(self, script):
        """Open team 130 after changing the loaded college values. The page ranks a league once, so start on the NBA."""
        p = self.page
        p.goto('about:blank')
        p.goto(self.start+'#team=nba:DEN')
        p.wait_for_selector('#shotLoad')
        p.evaluate('change=>new Function("peers","conferences",change)(data.home.peers,data.home.conferences)', script)
        self.compare('#team=college:130')
        p.select_option('#peerGroup', 'conference')

    def test_conference_percentiles(self):
        """Every team in the largest and smallest college conferences and one NBA conference, against raw boxes."""
        p, season = self.page, release()['year']
        sizes = lab(f'SELECT conference,count(*) FROM ({PLAYED}) GROUP BY 1 ORDER BY 2 DESC,1', season)
        for league, name, size, sql, member in (
                ('college', *sizes[0], COLLEGE, sizes[0][0]), ('college', *sizes[-1], COLLEGE, sizes[-1][0]),
                ('nba', 'Eastern Conference', lab(f'SELECT count(*) FROM nba_teams WHERE season=? AND team IN {tuple(EAST)}', season)[0][0], NBA, True)):
            expected = {}
            for team, metric, *place in lab(sql+PLACES.replace('=?', '=$2'), season, member):
                expected.setdefault(team, {})[metric] = place
            self.assertEqual(len(expected), size)
            for team, places in expected.items():
                with self.subTest(conference=name, team=team):
                    self.compare(f'#team={league}:{team}')
                    p.select_option('#peerGroup', 'conference')
                    self.assertIn(f'{name} · {size} team', p.locator('#peerTable thead th').nth(1).inner_text())
                    for key, cell in zip(('win', 'net', 'off', 'def', 'pace'), self.cells(), strict=True):
                        if key not in places:
                            self.assertEqual(cell, ['—'], key)
                            continue
                        rank, of, percentile = places[key]
                        self.assertEqual(cell[1], f'#{rank}/{of} · P{percentile}', key)

    def test_league_is_the_default(self):
        p = self.page
        self.compare(f"#team=college:{with_a_game('college', 150)}")
        total = len(lab(PLAYED, release()['year']))
        self.assertEqual(p.locator('#peerGroup option').all_inner_texts(), [f'NCAA Division I · {teams(total)}', 'Own conference'])
        self.assertEqual(p.input_value('#peerGroup'), 'league')
        strip = p.locator('.teamStrip>div')
        for i, (_, first, second) in enumerate(self.cells()):
            league, local = strip.nth(i).locator('.teamRank').all_inner_texts()
            self.assertEqual(first.split(' · ')[0], league.replace(' of ', '/'))
            self.assertEqual(second, local.replace(' of ', '/').replace('conf.', 'conference'))
        self.assertEqual({r['Group'] for r in self.saved()}, {'NCAA Division I'})

    def test_group_choice_by_keyboard(self):
        """The choice stays while browsing, but links open the usual team page."""
        p = self.page
        mine = f"#team=college:{with_a_game('college', 150)}"
        self.compare(mine)
        before = self.cells()
        p.focus('#peerGroup')
        p.keyboard.press('ArrowDown')
        p.wait_for_function("document.querySelector('#peerGroup').value==='conference'")
        self.assertEqual(p.evaluate('document.activeElement.id'), 'peerGroup')
        for (value, first, second), (old, league, local) in zip(self.cells(), before):
            self.assertEqual((value, first.split(' · ')[0]+' in conference'), (old, local))
            self.assertEqual(second, league.split(' · ')[0]+' nationally')
        self.assertTrue(p.url.endswith(mine))
        p.locator('.teamStrip .teamRank').first.click()
        p.wait_for_selector('#standings tbody tr')
        p.go_back()
        p.wait_for_selector('#peerTable')
        p.click('#peerTable > summary')
        self.assertEqual(p.input_value('#peerGroup'), 'conference')

    def test_other_team_uses_its_own_conference(self):
        p = self.page
        rows = lab(f'SELECT conference,min(team_id),count(*) FROM ({PLAYED}) GROUP BY 1 ORDER BY 3 DESC,1', release()['year'])
        (mine, team, size), (theirs, other, others) = rows[:2]
        self.compare(f'#team=college:{team}')
        p.select_option('#peerGroup', 'conference')
        p.select_option('#peerChoice', str(other))
        heads = p.locator('#peerTable thead th').all_inner_texts()
        self.assertIn(f'{mine} · {teams(size)}', heads[1])
        self.assertIn(f'{theirs} · {teams(others)}', heads[2])
        saved = self.saved()
        self.assertEqual([(r['Team ID'], r['Group'], r['Teams in group'], r['Metric']) for r in saved],
                         [(str(t), g, str(n), m) for t, g, n in ((team, mine, size), (other, theirs, others)) for m in METRICS])
        for column in (1, 2):
            for cell, row in zip(self.cells(column), saved[5*column-5:]):
                self.assertEqual(cell[1], f"#{row['Rank']}/{row['Teams with data']} · P{row['Percentile']}")
        self.assertEqual({r['Through'] for r in saved}, {release()['collegeThrough']})

    def test_ties_missing_values_and_small_groups(self):
        p = self.page
        # Four teams: two share the best offense, one has no ratings.
        self.change("""const four=[130,150,153,96];
            for(const c in conferences)conferences[c]=conferences[c].filter(id=>!four.includes(id));
            conferences['Big Ten Conference']=four;
            four.forEach(id=>{peers[id][0]||=1});
            [[130,120,100],[150,120,90],[153,110,100],[96,null,null]].forEach(([id,o,d])=>{peers[id][2]=o;peers[id][3]=d});""")
        offense, defense = self.cells()[2:4]
        self.assertEqual(offense[:2], ['120.0', '#1/3 · P75'])
        self.assertEqual(defense[:2], ['100.0', '#2/3 · P25'])
        self.assertIn('Big Ten Conference · 4 teams', p.inner_text('#peerTable thead'))
        self.assertIn('Small group: Big Ten Conference has 4 teams', p.inner_text('#peerSmall'))
        p.select_option('#peerChoice', '96')
        self.assertEqual(self.cells(2)[1:4], [['—']]*3)
        missing = [r for r in self.saved() if r['Team ID'] == '96' and r['Metric'] == 'Offense']
        self.assertEqual([(r['Value'], r['Rank'], r['Percentile']) for r in missing], [('', '', '')])
        p.select_option('#peerGroup', 'league')
        self.assertFalse(p.is_visible('#peerSmall'))
        # A team outside every conference has values but no conference place.
        self.change("for(const c in conferences)conferences[c]=conferences[c].filter(id=>id!==150);peers[150][0]||=1")
        p.select_option('#peerChoice', '150')
        self.assertIn('No conference listed', p.locator('#peerTable thead th').nth(2).inner_text())
        self.assertEqual(self.cells(2)[0][1], '—')
