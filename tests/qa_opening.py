"""Teams that have not played, and minimums nobody meets yet.

An opening-week build has such teams. Later builds do not, so these checks then take one team's games out of the
served files. The build itself is never changed.
"""
import csv
import gzip
import json
import re

from qa_review import DashboardCase, lab, payload, release
from qa_route_budget import journey

YEAR = release()['year']
ZERO = [0, 0, None, None, None, None, None, 0, 0, 0, 0, None]
WAITING = 'No games yet this season.'


def listed():
    """Team IDs in the season's own feeds, before any game is counted."""
    return {'college': {str(t) for t, in lab('SELECT DISTINCT team_id FROM standings WHERE season=? AND group_name IS NOT NULL', YEAR)},
            'nba': {t for t, in lab('SELECT team FROM nba_media WHERE season=? AND nba_id=0', YEAR)}}


def idle():
    """Listed teams without a score."""
    played = {'college': {str(t) for t, in lab('SELECT DISTINCT team_id FROM team_boxes WHERE season=?', YEAR)},
              'nba': {t for t, in lab('SELECT DISTINCT team FROM nba_game WHERE season=?', YEAR)}}
    return {league: sorted(teams-played[league]) for league, teams in listed().items()}


class Opening(DashboardCase):
    def setUp(self):
        super().setUp()
        self.errors = []
        self.page.on('pageerror', lambda error: self.errors.append(str(error)))
        self.addCleanup(lambda: self.assertEqual(self.errors, []))
        self.start = self.page.url.split('#')[0]
        if self.start.startswith('file:'):
            self.skipTest('Needs HTTP to alter the served files')
        waiting, first = idle(), {'college': '153', 'nba': 'CHA'}
        # The teams a first visit opens are the most useful examples, so prefer them.
        self.team = {k: first[k] if first[k] in waiting[k] or not waiting[k] else waiting[k][0] for k in first}
        if not waiting['college']:
            self.empty_college(self.team['college'])
        if not waiting['nba']:
            self.empty_nba(self.team['nba'])
        self.page.route(re.compile(r'/(index\.html)?(\?.*)?$'), self.index)

    college = nba = None

    def index(self, route):
        body = route.fetch().text()
        before, rest = body.split('const data=', 1)
        data, end = json.JSONDecoder().raw_decode(rest)
        if self.college:
            data['home']['peers'][self.college] = ZERO
            data['home']['confGames'].pop(self.college, None)
        if self.nba:
            fields, rows = data['nba']['teams']
            for row in rows:
                if row[fields.index('season')] == YEAR and row[fields.index('team')] == self.nba:
                    row[:] = [v if k in ('season', 'team', 'name', 'logo') else 0 if k in ('games', 'wins') else None for k, v in zip(fields, row)]
        text = json.dumps(data, ensure_ascii=False).replace('<', r'\u003c')
        route.fulfill(body=before+'const data='+text+rest[end:], content_type='text/html; charset=utf-8')

    def empty_college(self, team):
        self.college = team
        item = payload(f'program-{team}.js')
        item.update(metrics=dict(gp=0, wins=0, sample=0), boxes={}, logs={}, roster=[],
                    history=[g for g in item['history'] if g[0] < f'{YEAR-1}-07-01'])
        self.page.route(f'**/program-{team}.js*', lambda route: route.fulfill(
            body=f'window.programs[{team}]={json.dumps(item)};\n', content_type='text/javascript'))

    def empty_nba(self, club):
        self.nba = club
        season = payload(f'nba-{YEAR}.js')
        for key, column in (('games', 1), ('logs', 1), ('groups', 0), ('zones', 1)):
            season[key] = [row for row in season[key] if row[column] != club]
        self.page.route(f'**/nba-{YEAR}.bin*', lambda route: route.fulfill(
            body=gzip.compress(json.dumps(season).encode()), content_type='application/octet-stream'))

    def open(self, hash, selector):
        self.page.goto('about:blank')
        self.page.goto(self.start+hash)
        self.page.wait_for_selector(selector)

    def field(self, league):
        """The league's rows, ranks and conference ranks, with and without the teams still to play."""
        return self.page.evaluate('''async league=>{
            const pro=league==='nba',{year,schools,peers,conferences}=data.home,games=pro?(await nbaLab.load(year)).games:null;
            const clubs=nbaLab.teams.filter(t=>t.season===year);
            const places=(schools,clubs)=>{
                const field=teamField({pro,year,schools,clubs,peers,conferences,games});
                return Object.fromEntries(field.teams.map(t=>[t.id,{games:t.games,record:t.record,values:t.values,
                    ranks:field.metrics.map((m,i)=>[m.rank(t.values[i])??null,conferenceRank(field,t,i)??null])}]));
            };
            return [places(schools,clubs),places(schools.filter(([id])=>peers[id][0]>0),clubs.filter(t=>t.games>0))];
        }''', league)

    def test_every_listed_team_can_be_opened(self):
        self.open('#team=college:'+self.team['college'], '#form')
        p, teams = self.page, listed()
        self.assertEqual(set(p.locator('#homeCollege option').evaluate_all('els=>els.map(o=>o.value)')), teams['college'])
        self.assertEqual(set(p.locator('#homeNBA option').evaluate_all('els=>els.map(o=>o.value)')), teams['nba'])

    def test_team_page(self):
        p = self.page
        for league, team in self.team.items():
            with self.subTest(league=league, team=team):
                self.open(f'#team={league}:{team}', '#form')
                # ESPN can list a result before its box score arrives.
                early = league == 'college' and not self.college and payload(f'program-{team}.js')['metrics'].get('listed')
                self.assertIn(f'ESPN lists a {early} record' if early else WAITING, p.inner_text('#form'))
                self.assertNotIn('0 finals', p.inner_text('#form'))
                self.assertEqual(p.locator('.teamStrip>div>b').all_inner_texts(), ['0–0']+['—']*5)
                self.assertEqual(p.locator('.teamStrip .teamRank').all_inner_texts(), ['Unranked']*6)
                self.assertNotIn('NaN', p.inner_text('#teamHome'))
                self.assertNotIn('null', p.inner_text('#teamHome'))
                self.assertTrue(p.evaluate('document.documentElement.scrollWidth<=innerWidth'))

    def test_page_sizes_can_be_measured(self):
        """The size check opens North Carolina first, so it must not wait for a game there."""
        if self.team['college'] != '153':
            self.skipTest('North Carolina has played')
        self.page.goto('about:blank')
        self.assertIn('nba_lab', journey(self.page, self.start, []))

    def test_teams_that_played_keep_their_ranks(self):
        self.open('#team=college:'+self.team['college'], '#form')
        for league, team in self.team.items():
            with self.subTest(league=league):
                everyone, played = self.field(league)
                self.assertEqual((everyone[team]['record'], everyone[team]['values']), ('0–0', [None]*6))
                self.assertTrue(played)
                self.assertEqual({t: row for t, row in everyone.items() if row['games']}, played)

    def test_comparison_counts_teams_with_a_game(self):
        p = self.page
        for league, team in self.team.items():
            with self.subTest(league=league):
                self.open(f'#team={league}:{team}', '#peerTable')
                played = len(self.field(league)[1])
                p.click('#peerTable > summary')
                self.assertRegex(p.locator('#peerGroup option').first.inner_text(), rf' · {played} teams? with a game$')

    def test_standings_list_them_last_without_a_place(self):
        p = self.page
        for league, team in self.team.items():
            for sort in ('conf', 'win', 'net', 'last', 'scored'):
                with self.subTest(league=league, sort=sort):
                    self.open(f'#standings={league}:all&sort={sort}&page=team', '#standings [aria-current]')
                    row = p.locator('#standings [aria-current]')
                    self.assertEqual(row.get_attribute('data-team'), team)
                    self.assertEqual(row.locator('td').first.inner_text(), '—')
                    self.assertEqual([row.locator(f'[data-key={k}]>span').inner_text() for k in ('conf', 'win', 'margin', 'net')], ['0–0', '0–0', '—', '—'])
                    # Everyone who has played has a place, and nobody listed after them does.
                    with p.expect_download() as saved:
                        p.click('#standingsCSV')
                    with saved.value.path().open(encoding='utf-8-sig') as f:
                        rows = list(csv.DictReader(f))
                    waiting = [r['Overall'] == '0–0' for r in rows]
                    self.assertEqual(waiting, sorted(waiting))
                    self.assertFalse([r for r, idle in zip(rows, waiting) if idle and r['Rank']])
                    self.assertRegex(p.inner_text('#standingsNotes'), rf'\b{sum(waiting)} (has|have) not played yet')

    def test_no_column_ranks_a_team_without_a_game(self):
        p = self.page
        for view in ('college:all', 'college:all&games=conference', 'nba:all'):
            league = view.split(':')[0]
            waiting = set(idle()[league]) or {self.team[league]}
            self.open('#standings='+view, '#standings tbody tr')
            keys = p.locator('#standings th[data-key]').evaluate_all('ths=>ths.filter(t=>t.querySelector("button")).map(t=>t.dataset.key)')
            self.assertGreater(len(keys), 8)
            for sort in keys:
                for order in ('', '-'):
                    with self.subTest(view=view, sort=order+sort):
                        self.open(f'#standings={view}&sort={order}{sort}', '#standings tbody tr')
                        with p.expect_download() as saved:
                            p.click('#standingsCSV')
                        with saved.value.path().open(encoding='utf-8-sig') as f:
                            rows = [(r['Team ID'] in waiting, r['Rank']) for r in csv.DictReader(f)]
                        self.assertTrue(any(late for late, _ in rows))
                        self.assertFalse([rank for late, rank in rows if late and rank])

    def test_player_leaders_before_a_conference_has_played(self):
        p = self.page
        self.open('#standings=college:all&view=players', '#standings tbody tr')
        self.assertFalse(p.locator('#standingsEmpty').count())
        # Every build can show this: a conference whose players are all removed from the loaded season.
        name = p.evaluate('''([year,id])=>{
            const [name,ids]=Object.entries(data.home.conferences).find(([,ids])=>ids.includes(id));
            collegeYears[year].totals=collegeYears[year].totals.filter(([team])=>!ids.includes(team));return name}''', [YEAR, int(self.team['college'])])
        p.select_option('#standingsConference', label=name)
        p.locator('#standingsEmpty', has_text='No player box scores yet this season.').wait_for()
        self.assertEqual(p.locator('#standings tbody tr').count(), 0)

    def test_lab_explains_an_empty_club(self):
        p = self.page
        self.open('#team=nba:'+self.team['nba'], '#form')
        p.click('#nba')
        p.wait_for_selector('#nbaTeam option', state='attached')
        p.select_option('#nbaMode', 'teams')
        p.wait_for_selector('#nbaTable tbody tr')
        names = p.evaluate('nbaLab.csv()[1].map(r=>r[2])')
        self.assertNotIn(self.team['nba'], names)
        p.select_option('#nbaTeam', self.team['nba'])
        p.locator('#nbaTable', has_text=WAITING).wait_for()

    def test_scouting_minimum_can_be_lowered(self):
        p = self.page
        p.click('#scout')
        p.wait_for_selector('#lines :is(tbody tr,.loading)')
        most = lab('SELECT max(gp) FROM scouting WHERE season=? AND conference IS NOT NULL', YEAR)[0][0]
        # Never an empty first view: half the most games played, until someone reaches the usual five.
        self.assertEqual(p.input_value('#minimum'), str(5 if most >= 5 else (most+1)//2))
        self.assertFalse(p.locator('#lines .loading').count())
        p.fill('#minimum', str(max(most, 1)+1))
        p.locator('#lines', has_text=f'No player has {max(most, 1)+1} games this season.').wait_for()
        p.click('#lines .loading button')
        p.wait_for_selector('#lines tbody tr')
        self.assertEqual(p.input_value('#minimum'), '1')
        self.assertTrue(p.evaluate('document.querySelector("#lines").contains(document.activeElement)'))

    def test_lab_minimums_can_be_removed(self):
        p = self.page
        p.click('#nba')
        p.wait_for_selector('#nbaTable :is(tbody tr,.loading)')
        most = lab('SELECT max(games) FROM nba_players WHERE season=?', YEAR)[0][0]
        start = str(20 if most >= 20 else (most+1)//2)
        self.assertEqual(p.input_value('#nbaMin'), start)
        self.assertFalse(p.locator('#nbaTable .loading').count())
        # A completed season has its own usual minimum. A typed one stays.
        p.select_option('#nbaYear', str(release()['completed']))
        self.assertEqual(p.input_value('#nbaMin'), '20')
        p.select_option('#nbaYear', str(YEAR))
        self.assertEqual(p.input_value('#nbaMin'), start)
        p.fill('#nbaMin', '7')
        p.select_option('#nbaYear', str(release()['completed']))
        self.assertEqual(p.input_value('#nbaMin'), '7')
        p.select_option('#nbaYear', str(YEAR))
        p.fill('#nbaMin', str(most+1))
        p.locator('#nbaTable', has_text=f'No player has {most+1} games this season.').wait_for()
        p.click('#nbaTable .loading button')
        p.wait_for_selector('#nbaTable tbody tr')
        self.assertEqual(p.input_value('#nbaMin'), '0')
        p.select_option('#nbaMode', 'lineups')
        p.wait_for_selector('#nbaTable :is(tbody tr,.loading)')
        self.assertEqual(p.input_value('#nbaMinutes'), '50')
        p.fill('#nbaMinutes', '4000')
        p.locator('#nbaTable', has_text='No lineup has 4,000 minutes this season.').wait_for()
        p.click('#nbaTable .loading button')
        p.wait_for_selector('#nbaTable tbody tr')
        self.assertTrue(p.evaluate('document.querySelector("#nbaTable").contains(document.activeElement)'))
