"""Regression checks for the December review. Run after research.py."""
import json
import os
from pathlib import Path
import unittest
from research import OUT

# REVIEW_URL can be HTTP, so select its matching private build separately.
OUT=Path(os.environ.get('REVIEW_BUILD',OUT))


def payload(name):
    return json.loads((OUT / name).read_text(encoding='utf8').split('=', 1)[1].rstrip(';\n'))


def lab(sql, *values):
    """Expected values from the build's private database, so data updates need no edits here."""
    import duckdb
    with duckdb.connect(str(OUT/'lab.duckdb'), read_only=True) as db:
        return db.execute(sql, values).fetchall()


def scout_minimum():
    return min(5, lab('SELECT max(gp) FROM scouting WHERE season=? AND conference IS NOT NULL', release()['year'])[0][0])


def scorer(ratio=0):
    """The top Division I scoring guard with this many assists per turnover, whose name finds nobody else:
    name, assists per turnover, games and newest opponent."""
    return lab("""WITH seasons AS (SELECT athlete_id,team_id,any_value(athlete_display_name) AS name,count(*) played,avg(points) ppg,
            round(sum(assists)/nullif(sum(turnovers),0),2)::DOUBLE ratio,arg_max(opponent_team_display_name,(game_date,game_id)) rival,
            min(athlete_position_abbreviation) low,max(athlete_position_abbreviation) high
          FROM games WHERE season=$1 GROUP BY athlete_id,team_id)
        SELECT name,ratio,played,rival FROM seasons s JOIN registry r USING(team_id)
        WHERE r.season=$1 AND r.conference IS NOT NULL AND low=high AND low IN ('G','PG','SG') AND played>=$3 AND ratio>=$2
          AND (SELECT count(*) FROM seasons x WHERE contains(lower(x.name),lower(s.name)))=1
        ORDER BY ppg DESC,athlete_id LIMIT 1""", release()['year'], ratio, scout_minimum())[0]


def with_a_game(league, usual):
    """The usual example team, or the first listed one with a result while the usual one waits for its first game."""
    ids = [t for t, in lab({'college': 'SELECT DISTINCT team_id FROM team_context JOIN registry USING(season,team_id) WHERE season=? AND conference IS NOT NULL ORDER BY 1',
                            'nba': 'SELECT team FROM nba_teams WHERE season=? ORDER BY 1'}[league], release()['year'])]
    return usual if usual in ids else ids[0]


def few_finals(n):
    return f'{n} finals this season · 5 needed for a window, 10 to compare.' if n else 'No games yet this season.'


def release():
    return json.loads((OUT/'release.json').read_text())


def show(page, view):
    """Open a view the way a visitor does. Three views have no tab of their own."""
    opener = {'recruiting': '#paths', 'transfers': '#paths', 'quality': '#methods'}.get(view)
    if opener:
        page.click(opener)
    page.click('#' + view)


class Results(unittest.TestCase):
    def test_team_only(self):
        errors = []
        programs = json.loads((OUT / 'programs.json').read_text())
        year = release()['year']
        for team in programs:
            item = payload(f'program-{team}.js')
            games = [g for g in item['history'] if f'{year-1}-07-01' <= g[0] < f'{year}-07-01']
            if (len(games), sum(g[2] > g[3] for g in games)) != (item['metrics']['gp'], item['metrics']['wins']):
                errors.append(team)
        self.assertEqual(errors, [])

    def test_howard_omaha(self):
        if release()['collegeThrough'] < '2026-12-21':
            self.skipTest('Howard–Omaha has not been played yet')
        for team, scores in [(47, [68, 63]), (2437, [63, 68])]:
            game = next(g for g in payload(f'program-{team}.js')['history'] if g[0]=='2026-12-21' and g[1] in ('Howard Bison','Omaha Mavericks'))
            self.assertEqual(game[0], '2026-12-21')
            self.assertEqual(game[2:4], scores)
            best = lab('SELECT max(points) FROM games WHERE season=2027 AND game_id=401932058 AND team_id=?', team)[0][0]
            self.assertEqual(game[5], best)
        matches = [g for g in payload('college-2027.js')['games'] if '2026-12-21' in g and 'Howard' in str(g) and 'Omaha' in str(g)]
        self.assertEqual(len(matches), 1)


class DashboardCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()

    def setUp(self):
        self.page = self.browser.new_page(viewport={'width': 390, 'height': 844})
        # A hidden script error fails the test, even when the page looks right. Runs before the page closes.
        script_errors = []
        self.page.on('pageerror', lambda error: script_errors.append(str(error)))
        self.addCleanup(self.page.close)
        self.addCleanup(lambda: self.assertEqual(script_errors, [], 'script errors'))
        self.page.set_default_timeout(7000)
        self.page.goto(os.getenv('REVIEW_URL', (OUT / 'index.html').as_uri()))
        self.page.wait_for_selector('#historyList')


class Browser(DashboardCase):
    def test_expected_record(self):
        p = self.page
        self.assertNotIn('Expected', p.inner_text('.teamStrip'))
        rows = lab(''' WITH scores AS (
            SELECT team,count(*) n,countif(points>allowed) w,sum(points) pf,sum(allowed) pa
            FROM nba_game WHERE season=? GROUP BY team)
            SELECT team,games,wins,CASE WHEN games>=10 AND n=games AND w=wins AND pf=points
                THEN round(games*pow(pf,14.1)/(pow(pf,14.1)+pow(pa,14.1)),1) END
            FROM nba_teams LEFT JOIN scores USING(team) WHERE season=? ORDER BY team''',
            release()['year'], release()['year'])
        p.click('#homePro')
        # Clubs without a game are listed too, but have no totals. qa_opening checks them.
        self.assertLessEqual({r[0] for r in rows}, set(p.locator('#homeNBA option').evaluate_all('els=>els.map(o=>o.value)')))
        for team, games, wins, expected in rows:
            p.select_option('#homeNBA', team)
            p.wait_for_function("t=>document.querySelector('#rotation')?.dataset.team===t", arg=team)
            cell = p.locator('.teamStrip>div').first
            self.assertEqual(cell.locator('b').inner_text(), f'{wins}–{games-wins}', team)
            if expected is None:
                self.assertNotIn('Expected', cell.inner_text(), team)
            else:
                self.assertIn(f'Expected {expected:.1f}–{games-expected:.1f}', cell.text_content(), team)
        self.assertTrue(p.evaluate("typeof expectedNBARecord==='function'"))
        self.assertEqual(p.evaluate("""() => {
            const rows=Array.from({length:10},(_,i)=>[String(i),'A','day','B',0,100,i<5?90:110]);
            const check=(r,games=10,wins=5)=>expectedNBARecord({team:'A',games,wins,points:games*100},r);
            return [check(rows),check(rows.slice(0,9),9),check(rows,11),check(rows,10,4),
                    check(rows.with(0,['0','A','day','B',0,100,null])),check(rows.with(0,rows[1]))];
        }"""), ['Expected 5.0–5.0', None, None, None, None, None])

    def test_participation(self):
        p = self.page
        p.click('#nba')
        p.select_option('#nbaMode', 'teams')
        p.select_option('#nbaYear', '1983')
        p.select_option('#nbaTeam', 'LAL')
        p.click('#nbaTable tbody button')
        p.click('#nbaCard [data-games]')
        p.locator('#nbaGames select').last.select_option(label='Michael Cooper')
        rows = p.locator('#nbaGames table').first.locator('tbody tr').all_inner_texts()
        self.assertEqual([r.split('\t')[:2] for r in rows], [['With', '81'], ['Without', '0']])
        self.assertEqual(p.locator('#nbaGames table').last.locator('tbody tr').filter(has_text='Unknown').count(), 1)
        self.assertIn('1 unknown', p.inner_text('#nbaGames'))

    def test_resize(self):
        p = self.page
        p.click('#scout')
        p.wait_for_selector('#board')
        p.select_option('#season', str(release()['completed']))
        p.wait_for_selector('#lines tbody button')
        p.locator('#lines th button').first.click()
        p.click('#next')
        before = p.inner_text('#lines')
        p.set_viewport_size({'width': 844, 'height': 390})
        p.evaluate('new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(()=>ok(true))))')
        self.assertIn('2 /', p.inner_text('#pages'))
        self.assertEqual(p.locator('#lines th').first.get_attribute('aria-sort'), 'descending')
        self.assertEqual(before, p.inner_text('#lines'))

    def test_clear_date(self):
        p = self.page
        p.fill('#historyDate', '2026-12-22')
        self.assertIn('East Carolina', p.inner_text('#historyList'))
        p.fill('#historyDate', '')
        self.assertNotIn('East Carolina', p.inner_text('#historyList'))
        self.assertIn('Choose a date', p.inner_text('#historyList'))

    def test_gaps(self):
        p = self.page
        gaps = lab("SELECT name,points::int,pts::int FROM nba_gaps WHERE season=? AND kind='player' ORDER BY name", release()['year'])
        if not gaps:
            self.skipTest('No NBA log gaps this season')
        show(p, 'quality')
        self.assertTrue(p.is_visible('#gapSeason'))
        p.select_option('#gapSeason', str(release()['year']))
        p.locator('#lines tbody tr').filter(has_text=gaps[0][0]).wait_for()
        self.assertEqual(p.locator('#lines tbody tr').count(), len(gaps))
        for name, reported, logged in gaps:
            row = p.locator('#lines tbody tr').filter(has_text=name).inner_text().split('\t')
            self.assertEqual([int(v.replace(',', '')) for v in row[5:7]], [reported, logged])
        name, _, logged = gaps[0]
        p.click('#nba')
        p.fill('#nbaMin', '0')
        p.fill('#nbaSearch', name)
        self.assertIn('Log gap', p.inner_text('#nbaTable'))
        p.click('#nbaTable tbody button')
        self.assertIn(f'{logged:,} PTS', p.inner_text('#nbaCard'))

    def test_release(self):
        p = self.page
        self.assertIn(release()['collegeThrough'], p.inner_text('#kicker'))
        p.click('#homePro')
        self.assertIn('RATINGS THROUGH '+release()['ratingsThrough'], p.inner_text('#kicker').upper())
        p.click('#scout')
        p.wait_for_selector('#board')
        self.assertTrue(p.evaluate('data.scout.every(r=>r.length===data.scoutColumns.length)'))
        self.assertIn(release()['collegeThrough'], p.inner_text('#note'))

    def test_home_budget(self):
        p = self.page
        self.assertLess((OUT / 'index.html').stat().st_size, 2_000_000)
        self.assertFalse(p.evaluate('performance.getEntriesByType("resource").some(r=>r.name.includes("bundle-"))'))
        p.click('#scout')
        p.wait_for_selector('#board')
        p.wait_for_selector('#lines tbody tr')
        self.assertTrue(p.evaluate('data.scout.every(r=>r[SC.season]===release.year)'))
        p.select_option('#season', '2025')
        p.wait_for_function('data.scout.length>0 && data.scout.every(r=>r[SC.season]===2025)')
        p.click('#home')
        p.wait_for_selector('#collegeLeaders'+' button'*(with_a_game('college', 153) == 153))
        self.assertIn('North Carolina', p.inner_text('h1'))

    def test_failed_bundle_retry(self):
        p = self.page
        if p.url.startswith('file:'):
            # Chromium file loads bypass HTTP request interception. Redirect one
            # script to a missing local file, without modifying the build.
            p.evaluate("""() => {
                const proto=HTMLScriptElement.prototype;
                const src=Object.getOwnPropertyDescriptor(proto,'src');
                Object.defineProperty(proto,'src',{...src,set(value){
                    Object.defineProperty(proto,'src',src);
                    src.set.call(this,'missing-review-bundle.js');
                }});
            }""")
        else:
            p.route(f"**/bundle-scout-{release()['year']}.js*", lambda route: route.abort(), times=1)
        p.click('#scout')
        p.wait_for_selector('#loadStatus button')
        self.assertFalse(p.is_visible('#export'))
        p.click('#loadStatus button')
        p.wait_for_selector('#lines tbody tr')
        self.assertTrue(p.is_visible('#export'))
