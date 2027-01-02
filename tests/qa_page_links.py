"""Shared addresses must work without browser storage or the original tab."""
from collections import defaultdict
import json
import re
import unicodedata
import unittest
from urllib.parse import parse_qs, urlsplit

from qa_review import DashboardCase, OUT, lab, payload, release, with_a_game

YEAR = release()['year']
# What a number box can hold: nothing, too little, a fraction, another way to write 10, and usual values.
NUMBERS = ['', '-3', '.5', '0', '1e1', '7', '20']
# Each view's table and every control that changes it.
VIEWS = {
    'compare': ('#lines', '#level,#metric,#games,#columns'),
    'scout': ('#lines', '#season,#conf,#minimum,#scoutRole,#surge,#board .more input'),
    'nba': ('#nbaTable', '#nbaMode,#nbaYear,#nbaTeam,#nbaMin,#nbaMinutes,#nbaSet,#nbaShow,#nbaSize,#nbaWith,#nbaWithout'),
    'archive': ('#lines', '#archiveYear,#archiveMode,#archiveTeam'),
    'recruiting': ('#classRows', '#provider,#year,#classBand,#peerProvider'),
    'quality': ('#lines', '#gapSeason'),
    'transfers': ('#transferRows', '#transferYear,#transferSchool,#transferSide,#transferMin'),
}


def espn_ids():
    """Every ESPN address in the careers file, by career, the one Copy link writes first."""
    careers, last, found = payload('bundle-careers.js'), 0, {}
    order = list(dict.fromkeys(r[0] for r in careers[1]))
    items = careers[3].split(',')
    assert len(items) == len(order), 'one entry for each career'
    for pid, item in zip(order, items):
        for part in item.split():
            step, _, season = part.partition(':')
            last += int(step)
            found.setdefault(pid, []).append(f'e{last}'+(season and '-'+season))
    return found


def college_only():
    """Careers with no NBA season, longest first: number and name."""
    return lab("""SELECT player_id,arg_max(name,season) FROM players GROUP BY player_id
        HAVING bool_and(level='College') ORDER BY count(*) DESC,player_id""")


class CareerIds(unittest.TestCase):
    def test_every_espn_id_opens_one_career(self):
        """Match the game logs again, one row at a time, and compare every address."""
        def plain(name):
            return re.sub('[^a-z0-9]', '', unicodedata.normalize('NFD', name).lower())

        names, logs = defaultdict(set), defaultdict(set)
        for pid, name in lab('SELECT DISTINCT player_id,name FROM players'):
            names[pid].add(plain(name))
        for season, team, athlete, name in lab('SELECT DISTINCT season,team_id,athlete_id,athlete_display_name FROM games'):
            logs[season, team, plain(name)].add(athlete)
        owners, numbers = defaultdict(lambda: defaultdict(set)), {}
        for pid, season, team in lab('SELECT player_id,season,team_id FROM college_media'):
            numbers[pid, season, team] = set().union(*(logs.get((season, team, n), ()) for n in names[pid]))
            for athlete in numbers[pid, season, team]:
                owners[athlete][season].add(pid)
        expected = defaultdict(set)
        for (pid, season, _), athletes in numbers.items():
            if len(athletes) == 1 and owners[min(athletes)][season] == {pid}:
                expected[pid, *athletes].add(season)
        wanted = {(pid, f'e{athlete}' if len(set().union(*owners[athlete].values())) == 1 else f'e{athlete}-{min(seasons)}')
                  for (pid, athlete), seasons in expected.items()}
        written = [(pid, key) for pid, keys in espn_ids().items() for key in keys]
        self.assertEqual(len({key for _, key in written}), len(written), 'an address names two careers')
        self.assertEqual(set(written), wanted)
        self.assertGreater(len(written), 30000)

    def test_returning_players_have_one_career(self):
        """Nobody's new season sits apart from the one earlier career his ESPN number and name prove."""
        def plain(name):
            return re.sub('[^a-z0-9]', '', unicodedata.normalize('NFD', name).lower())

        names, seasons, teams = {}, defaultdict(set), defaultdict(set)
        for pid, name, season, team in lab("""SELECT player_id,name,season,team_id FROM college_media
                JOIN (SELECT DISTINCT player_id,name FROM players) USING(player_id)"""):
            names[pid] = plain(name)
            seasons[pid].add(season)
            teams[season, team, plain(name)].add(pid)
        careers, places = defaultdict(set), defaultdict(set)
        for athlete, season, team, name, day in lab("""SELECT athlete_id,season,team_id,athlete_display_name,game_date FROM games
                WHERE athlete_id IN (SELECT athlete_id FROM games WHERE season=?) GROUP BY ALL""", YEAR):
            careers[athlete] |= teams.get((season, team, plain(name)), set())
            places[athlete, day].add(team)
        mixed = {athlete for (athlete, _), found in places.items() if len(found) > 1}
        apart = []
        for athlete, found in careers.items():
            new, old = [p for p in found if min(seasons[p]) == YEAR], [p for p in found if min(seasons[p]) < YEAR]
            if len(new) == len(old) == 1 and athlete not in mixed and names[new[0]] == names[old[0]] and YEAR not in seasons[old[0]] \
                    and max(seasons[old[0]]) >= YEAR-2 and len(seasons[old[0]]) < 6:
                apart.append((athlete, new[0], old[0]))
        self.assertEqual(apart[:5], [], f'{len(apart)} careers in two')

    def test_careers_carry_the_current_name(self):
        """This season's rows use ESPN's present name. Earlier rows keep the name used then."""
        def plain(name):
            name = re.sub(r'[\s,]+(jr|sr|ii|iii|iv|v)\.?$', '', name.lower())
            return re.sub('[^a-z0-9]', '', unicodedata.normalize('NFD', name.replace('đ', 'd')))

        now = dict(lab('SELECT athlete_id,mode(athlete_display_name ORDER BY athlete_display_name) FROM games WHERE season=? GROUP BY 1', YEAR))
        numbers = {pid: {int(key[1:].split('-')[0]) for key in keys} for pid, keys in espn_ids().items()}
        wrong = [(pid, name) for pid, name in lab("SELECT player_id,name FROM players WHERE season=? AND level='College'", YEAR)
                 if len(found := numbers.get(pid, set()) & now.keys()) == 1 and plain(now[min(found)]) != plain(name)]
        self.assertEqual(wrong[:5], [], f'{len(wrong)} careers with an old name')


def two_names():
    """Careers whose name this season is not the one before: number, name now, name then, school and ESPN address."""
    linked = espn_ids()
    return [(*row, linked[row[0]][0]) for row in lab("""SELECT player_id,b.name,a.name,b.team FROM players a JOIN players b USING(player_id)
        WHERE a.season<? AND b.season=? AND a.name<>b.name
        AND NOT EXISTS (SELECT 1 FROM players p WHERE p.player_id<>a.player_id AND p.name IN (a.name,b.name))
        GROUP BY ALL ORDER BY player_id""", YEAR, YEAR) if row[0] in linked]


class Links(DashboardCase):
    def setUp(self):
        super().setUp()
        self.start = self.page.url.split('#')[0]

    def view(self, address):
        """Open an address afresh and wait until its table matches its controls."""
        p = self.page
        p.goto('about:blank')
        p.goto(self.start+address)
        self.settled(p)
        return p

    def settled(self, p):
        # Copy link shows only when the table on screen is the one the link opens.
        p.wait_for_selector('#copyLink')

    def has_rows(self, p, view):
        if view == 'recruiting':
            p.wait_for_function("!$('classCounts').textContent.startsWith('Loading')")
        return p.locator(VIEWS[view][0]+' tbody tr').count() > 0

    def table(self, p, view):
        """What a reader sees and downloads."""
        box, controls = VIEWS[view]
        button, saved = {'transfers': '#transferCSV', 'recruiting': '#classDownload'}.get(view, '#export'), ''
        if view == 'recruiting':
            p.wait_for_function("!$('classCounts').textContent.startsWith('Loading')")
        if p.is_visible(button) and p.is_enabled(button):
            with p.expect_download() as download:
                p.click(button)
            saved = download.value.path().read_text(encoding='utf-8-sig')
        # A link may tidy a number, such as an empty minimum to 0. The rows show whether it means the same.
        chosen = p.locator(controls).evaluate_all('els=>els.filter(e=>e.type!=="number"&&e.offsetParent).map(e=>e.type==="checkbox"?e.checked:e.value)')
        return {'controls': chosen, 'rows': max(0, len(saved.splitlines())-1), 'CSV': saved, 'table': p.inner_text(box), 'main table': p.inner_text('#lines')}

    def same(self, p, view):
        """Copy the link, open it in a clean browser and compare."""
        url = self.copied(p)
        q = self.fresh(url)
        self.settled(q)
        self.assertEqual(q.inner_text('#linkStatus'), '', url)
        before, after = self.table(p, view), self.table(q, view)
        for part, value in before.items():
            self.assertTrue(value == after[part], f'{part} differs: {url} ({before["rows"]} rows, then {after["rows"]})')
        self.assertEqual(p.url, q.url)
        q.close()
        return before['rows']

    def fresh(self, url):
        p = self.browser.new_page(viewport={'width': 390, 'height': 844})
        self.addCleanup(p.close)
        p.set_default_timeout(15000)
        errors = []
        p.on('pageerror', lambda exc: errors.append(str(exc)))
        self.addCleanup(self.assertEqual, errors, [])
        p.goto(url)
        return p

    def copied(self, p):
        p.evaluate('Object.defineProperty(navigator,"clipboard",{configurable:true,value:{writeText:v=>window.copied=v}})')
        if p.locator('#profile[open]').count():
            p.locator('#profile').get_by_role('button', name='Copy link').click()
        else:
            p.click('#copyLink')
        p.wait_for_function('window.copied===location.href || window.copied===location.hash')
        return p.url.split('#')[0]+'#'+p.evaluate('window.copied').split('#')[1]

    def snapshot(self, p, table, controls):
        p.wait_for_selector(table+' tbody tr')
        with p.expect_download() as download:
            p.click('#export')
        values = p.locator(controls).evaluate_all('els=>els.map(e=>e.type==="checkbox"?e.checked:e.value)')
        return values, p.inner_text(table), download.value.path().read_bytes()

    def test_compare(self):
        p = self.page
        p.click('#compare')
        p.wait_for_selector('#profiles button')
        n = p.evaluate('history.length')
        pid, nba = lab("""SELECT player_id,nba_id FROM nba_players SEMI JOIN players USING(player_id)
            WHERE player_id NOT IN (?,?) AND nba_id>0 AND games>=10 ORDER BY season,nba_id LIMIT 1""", *p.evaluate('ids'))[0]
        p.fill('#search', str(pid))
        p.press('#search', 'Enter')
        p.select_option('#level', 'NBA')
        p.select_option('#metric', 'ts_pct')
        p.fill('#games', '10')
        p.select_option('#columns', 'shooting')
        p.click('#saveCompare')
        p.click('#reset')
        p.click('#restoreCompare')
        p.fill('#search', 'private')
        self.assertIn('players=', p.url)
        self.assertIn(str(nba), p.url)
        self.assertNotIn('private', p.url)
        self.assertEqual(n, p.evaluate('history.length'))
        args = '#lines', '#level,#metric,#games,#columns'
        before = self.snapshot(p, *args)
        q = self.fresh(self.copied(p))
        self.assertEqual(before, self.snapshot(q, *args))
        q.reload()
        self.assertEqual(before, self.snapshot(q, *args))
        bad = self.fresh((OUT/'index.html').as_uri()+'#view=compare&players=999999999&metric=%3Cscript%3E')
        bad.wait_for_selector('#players')
        self.assertIn('link', bad.inner_text('#linkStatus'))
        self.assertNotIn('<script>', bad.inner_text('body'))
    def test_profile(self):
        p = self.page
        p.click('#compare')
        button = p.locator('#profiles button').first
        button.press('Enter')
        p.wait_for_selector('#profile[open]')
        # The ID of a player yet to appear this season comes from a file.
        p.locator('#profile').get_by_role('button', name='Copy link').wait_for()
        self.assertIn('&profile=', p.url)
        original = p.inner_text('#profile')
        q = self.fresh((OUT/'index.html').as_uri()+'#'+self.copied(p).split('#')[1])
        q.wait_for_selector('#profile[open]')
        self.assertEqual(original, q.inner_text('#profile'))
        p.go_back()
        p.wait_for_selector('#profile[open]', state='hidden')
        self.assertTrue(button.evaluate('b=>b===document.activeElement'))
        p.go_forward()
        p.wait_for_selector('#profile[open]')
        p.reload()
        p.wait_for_selector('#profile[open]')
        self.assertEqual(original, p.inner_text('#profile'))
        p.keyboard.press('Escape')
        p.wait_for_selector('#profiles button:focus')
        p.go_back()
        p.wait_for_selector('#historyList')
        q.keyboard.press('Escape')
        q.wait_for_function('!location.hash.includes("profile=")')
    def test_nba(self):
        p = self.page
        year, team = lab("""SELECT season,team FROM nba_players WHERE games>=5 AND minutes>=100
            AND season<(SELECT max(season) FROM nba_players) GROUP BY ALL
            HAVING count(*)>=5 ORDER BY season DESC,count(*) DESC,team LIMIT 1""")[0]
        p.click('#nba')
        p.select_option('#nbaYear', str(year))
        p.select_option('#nbaTeam', team)
        p.fill('#nbaMin', '5')
        p.fill('#nbaMinutes', '100')
        p.select_option('#nbaSet', index=1)
        p.select_option('#nbaShow', 'pct')
        p.click('#nbaTable th:nth-child(4) button')
        self.assertIn('sort=', p.url)
        args = '#nbaTable', '#nbaMode,#nbaYear,#nbaTeam,#nbaMin,#nbaMinutes,#nbaSet,#nbaShow'
        self.assertEqual(self.snapshot(p, *args), self.snapshot(self.fresh(self.copied(p)), *args))
        p.select_option('#nbaMode', 'teams')
        self.assertEqual(self.snapshot(p, *args), self.snapshot(self.fresh(self.copied(p)), *args))
    def test_scout(self):
        p = self.page
        p.click('#scout')
        p.wait_for_selector('#lines tbody tr')
        year = p.select_option('#season', index=1)[0]
        p.wait_for_function('y=>board[0][SC.season]===+y', arg=year)
        conf = p.evaluate("""board.find(r=>r[SC.conference]&&r[SC.gp]>=12&&r[SC.position]==='G'
            &&r[SC.tpa_g]>1&&r[SC.mpg]>5&&r[SC.surge])[SC.conference]""")
        p.select_option('#conf', conf)
        p.select_option('#scoutRole', 'G')
        p.fill('#minimum', '12')
        p.click('#moreFilters')
        p.fill('#scoutMinThrees', '1')
        p.fill('#scoutMinMinutes', '5')
        p.check('#surge')
        p.click('#saveScout')
        p.uncheck('#surge')
        p.click('#restoreScout')
        p.click('#lines th:nth-child(2) button')
        self.assertIn('sort=', p.url)
        args = '#lines', '#board > label input,#board > label select'
        self.assertEqual(self.snapshot(p, *args), self.snapshot(self.fresh(self.copied(p)), *args))

    def test_transfer_back(self):
        self.transfer_back(False)

    def test_transfer_back_with_an_address(self):
        self.transfer_back(True)

    def transfer_back(self, linked):
        p, known = self.page, espn_ids()
        p.click('#paths')
        p.click('#transfers')
        p.click('#transferList summary')
        p.wait_for_selector('#transferRows tbody button')
        p.select_option('#transferSide', 'from')
        pid, name = next(r for r in lab("""SELECT p.player_id,name FROM players p JOIN pairs USING(player_id,season)
            WHERE season=? AND moved AND games_before>=10 AND games_after>=10 AND delta_ppg IS NOT NULL
            AND NOT EXISTS (SELECT 1 FROM players n WHERE n.player_id=p.player_id AND n.level='NBA')
            QUALIFY count(*) OVER (PARTITION BY name)=1 ORDER BY delta_ppg,name""",
                    int(p.input_value('#transferYear'))) if (r[0] in known) == linked)
        button = p.locator('#transferRows tbody').get_by_text(name, exact=True)
        button.focus()
        position = '()=>[scrollY,document.querySelector("#transferRows").scrollTop]'
        before = p.evaluate(position)
        url = p.url
        button.press('Enter')
        p.wait_for_selector('#profile[open]')
        if linked:
            p.locator('#profile').get_by_role('button', name='Copy link').wait_for()
            self.assertEqual(p.url.split('#')[1], 'view=compare&profile='+known[pid][0])
        else:
            self.assertIn('No verified link', p.inner_text('#profile'))
            self.assertEqual(p.url, url)
        self.assertEqual(p.inner_text('#profileTitle'), name)
        p.go_back()
        p.wait_for_selector('#profile[open]', state='hidden')
        self.assertEqual(p.url, url)
        self.assertTrue(button.evaluate('b=>b===document.activeElement'))
        self.assertEqual(p.evaluate(position), before)
        self.assertEqual(p.input_value('#transferSide'), 'from')
        p.go_forward()
        p.wait_for_selector('#profile[open]')
        self.assertEqual(p.inner_text('#profileTitle'), name)
        p.reload()
        p.wait_for_selector('#profile[open]')
        self.assertEqual(p.inner_text('#profileTitle'), name)
        button.wait_for()
        p.click('#profile button:has-text("Close")')
        p.wait_for_selector('#transferRows tbody button:focus')
        self.assertTrue(button.evaluate('b=>b===document.activeElement'))
        self.assertEqual(p.evaluate(position), before)
        p.go_back()
        p.wait_for_selector('#recruits')

    def test_recruiting(self):
        p = self.page
        p.click('#paths')
        provider, year = p.evaluate("""data.recruiting[1].find(([source,y])=>source!==$('provider').value
            &&y!==+$('year').value&&data.recruiting[1].some(r=>r[1]===y&&r[0]!==source)).slice(0,2)""")
        p.select_option('#provider', provider)
        p.select_option('#year', str(year))
        p.click('#recruitDetail summary')
        p.wait_for_selector('#classRows tbody tr')
        p.select_option('#classBand', index=1)
        p.select_option('#peerProvider', index=1)
        self.assertIn('peerProvider=', p.url)
        q = self.fresh(self.copied(p))
        q.wait_for_selector('#classRows tbody button')
        self.assertEqual(p.inner_text('#classRows'), q.inner_text('#classRows'))
        button = q.locator('#classRows tbody button').first
        button.press('Enter')
        q.wait_for_selector('#profile[open]')
        q.go_back()
        q.wait_for_selector('#profile[open]', state='hidden')
        self.assertTrue(button.evaluate('b=>b===document.activeElement'))
        bad = self.fresh(p.url+'&classBand=wrong')
        bad.wait_for_selector('#classRows tbody tr')
        self.assertIn('unavailable', bad.inner_text('#linkStatus'))

    def test_transfer_link(self):
        p = self.page
        p.click('#paths')
        p.click('#transfers')
        p.click('#transferList summary')
        year = p.select_option('#transferYear', index=1)[0]
        p.wait_for_selector(f'#transferRows table[data-year="{year}"]')
        school = p.inner_text('#transferRows tbody tr:first-child td:nth-child(3)')
        p.select_option('#transferSchool', school)
        p.select_option('#transferSide', 'to')
        p.fill('#transferMin', '-1.5')
        p.click('#transferRows th:first-child button')
        self.assertIn('sort=', p.url)
        url = self.copied(p)
        q = self.fresh((OUT/'index.html').as_uri()+'#'+url.split('#')[1])
        q.wait_for_selector('#transferRows tbody tr')
        self.assertEqual(p.inner_text('#transferRows'), q.inner_text('#transferRows'))
        self.assertEqual(q.input_value('#transferMin'), '-1.5')
        self.assertEqual(q.input_value('#transferSide'), 'to')
        self.assertEqual(q.input_value('#transferSchool'), school)
        bad = self.fresh(url.replace('transferSchool=', 'transferSchool=%20'))
        bad.wait_for_selector('#transferRows tbody tr')
        self.assertEqual(bad.input_value('#transferSchool'), '')
        self.assertIn('unavailable', bad.inner_text('#linkStatus'))
        p.click('#transferList summary')
        p.wait_for_function("!location.hash.includes('open=')")
        closed = self.fresh(self.copied(p))
        closed.wait_for_selector('#transferList summary')
        self.assertFalse(closed.evaluate("performance.getEntriesByType('resource').some(r=>r.name.includes('bundle-moves-'))"))
        closed.click('#transferList summary')
        closed.wait_for_selector('#transferRows tbody tr')
        self.assertEqual(closed.input_value('#transferSchool'), school)

    def test_season_without_the_chosen_school(self):
        """A school keeps its place while the reader looks through seasons, and its link still works."""
        years = sorted((y for y, in lab('SELECT DISTINCT season FROM moves')), reverse=True)
        schools = {y: {n for r in payload(f'bundle-moves-{y}.js') for n in r[2:4]} for y in years}
        year, other, school = next((y, z, min(schools[y]-schools[z])) for y in years for z in years if schools[y]-schools[z])
        p = self.view(f'#view=transfers&open=1&transferYear={year}')
        p.select_option('#transferSchool', school)
        self.settled(p)
        rows = p.inner_text('#transferRows')
        p.select_option('#transferYear', str(other))
        p.locator('#transferList [role=status]', has_text='No transfers match').wait_for()
        self.settled(p)
        self.assertEqual((p.input_value('#transferSchool'), p.inner_text('#linkStatus')), (school, ''))
        self.assertEqual(self.same(p, 'transfers'), 0)
        p.select_option('#transferYear', str(year))
        p.wait_for_function('t=>$("transferRows").innerText===t', arg=rows)
        self.assertEqual(p.input_value('#transferSchool'), school)

    def test_reload_keeps_the_page_under_a_profile(self):
        p = self.page
        p.click('#compare')
        p.wait_for_selector('#profiles button')
        # Not the usual pair, which is what the fault showed.
        pair = p.evaluate("""nbaLab.players.filter(r=>r.season===release.year&&r.nba_id>0&&people.has(r.player_id)&&!ids.includes(r.player_id))
            .slice(0,2).map(r=>r.nba_id).join()""")
        club = with_a_game('nba', 'CHA')
        game = '#team=nba:%s&game=%s' % (club, lab('SELECT max(game_id) FROM nba_game WHERE season=? AND team=?', YEAR, club)[0][0])
        shown = '()=>[document.querySelector("h1").textContent,$("pathways").hidden,$("teamHome").hidden,[...$("profiles").children].map(b=>b.textContent).join()]'
        for address, button in [('#view=compare&players='+pair+'&metric=rpg', '#profiles button'), (game, '#linkedGame tbody button')]:
            with self.subTest(address=address):
                p.goto('about:blank')
                p.goto(self.start+address)
                p.locator(button).first.click()
                p.wait_for_function("location.hash.startsWith('#view=compare&profile=')")
                before, link, name = p.evaluate(shown), p.url, p.inner_text('#profileTitle')
                p.reload()
                p.wait_for_selector('#profile[open]')
                p.wait_for_selector(button)
                p.wait_for_function('h=>location.href===h', arg=link)
                self.assertEqual((p.evaluate(shown), p.inner_text('#profileTitle')), (before, name))
                p.click('#profile button:has-text("Close")')
                p.wait_for_selector('#profile[open]', state='hidden')
                p.locator(button).first.wait_for()
                self.assertEqual((p.url, p.evaluate(shown)), (self.start+address, before))
                # Forward opens the same profile over the same page.
                p.go_forward()
                p.wait_for_selector('#profile[open]')
                self.assertEqual((p.evaluate(shown), p.inner_text('#profileTitle')), (before, name))

    def test_coverage_order(self):
        p = self.view('#view=quality')
        p.click('#lines th:nth-child(2) button')
        p.wait_for_function("location.hash.includes('sort=')")
        self.assertGreater(self.same(p, 'quality'), 0)
        rows, url = p.inner_text('#lines'), p.url
        p.click('#methods')
        p.wait_for_selector('#definitions:visible')
        p.go_back()
        p.wait_for_selector('#lines tbody tr')
        self.assertEqual((p.url, p.inner_text('#lines')), (url, rows))
        if p.locator('#gapSeason option').count() > 1:
            p.select_option('#gapSeason', 'all')
            p.wait_for_selector('#lines th button:text-is("Logged GP")')
            p.click('#lines th:first-child button')
            p.fill('#gapSearch', 'private')
            self.assertNotIn('private', p.url)
            p.fill('#gapSearch', '')
            self.assertGreater(self.same(p, 'quality'), 0)

    def test_unknown_address_names_the_page_shown(self):
        p = self.page
        college, club = with_a_game('college', '150'), with_a_game('nba', 'DEN')
        for good, bad in [('college:'+str(college), '#team=college:99999999'), ('nba:'+club, '#team=nba:XXX'),
                          ('college:'+str(college), '#standings=college:no-such-conference'), ('nba:'+club, '#view=nothing')]:
            with self.subTest(bad=bad):
                p.goto('about:blank')
                p.goto(self.start+'#team='+good)
                p.wait_for_selector('#historyList' if good.startswith('college') else '#units')
                title = p.inner_text('h1')
                p.evaluate('h=>{location.hash=h}', bad)
                p.wait_for_function('h=>location.hash===h', arg='#team='+good)
                p.wait_for_selector('#form')
                self.assertEqual(p.inner_text('h1'), title)
                self.assertEqual('selected team' in p.inner_text('#teamWarning'), 'view' not in bad)
                # A clean browser shows its own first team, under that team's address.
                q = self.fresh(self.start+bad)
                q.wait_for_selector('#historyList')
                self.assertEqual(q.url.split('#team=')[1], 'college:'+q.input_value('#homeCollege'))

    def test_archive(self):
        p = self.page
        p.click('#archive')
        year = p.select_option('#archiveYear', index=1)[0]
        p.select_option('#archiveMode', 'games')
        p.wait_for_selector('#lines th button:text-is("Opponent")')
        p.click('#lines th:nth-child(4) button')
        self.assertIn('sort=', p.url)
        args = '#lines', '#archiveYear,#archiveMode'
        self.assertEqual(self.snapshot(p, *args), self.snapshot(self.fresh(self.copied(p)), *args))
        p.fill('#archiveFind', 'private')
        self.assertNotIn('private', p.url)
        self.assertIn(year, p.url)
        bad = self.fresh(p.url+'&sort=-unknown&archiveYear=../../')
        bad.wait_for_selector('#lines tbody tr')
        self.assertIn('unavailable', bad.inner_text('#linkStatus'))
        self.assertNotIn('..', bad.url)

    def test_history_opens_a_schools_games(self):
        """A school in a season's standings opens its results that season. Back returns to the same row."""
        p = self.page
        years = p.evaluate('data.archive')
        done = release()['completed']
        for year, reload in [(min(years), False), (done, True), (YEAR, False)]:
            with self.subTest(year=year):
                season = payload(f'college-{year}.js')
                self.view(f'#view=archive&archiveYear={year}&sort=-W')
                played = {n for r in season['games'] for n in (r[2], r[4])}
                # Each name leads somewhere only with a result to show, and only to the team ID recorded for that season.
                recorded = dict(lab('SELECT school,team_id FROM college_standings WHERE season=$1 UNION ALL SELECT school,team_id FROM registry WHERE season=$1 AND conference IS NOT NULL AND $1=$2', year, YEAR))
                schools, seen = {}, set()
                for _ in range(2):
                    for name, linked in p.locator('#lines tbody td:nth-child(2)').evaluate_all('all=>all.map(d=>[d.textContent,d.querySelector("a")?.hash])'):
                        seen.add(name)
                        if linked:
                            schools[name] = int(linked.split('archiveTeam=')[1])
                            self.assertIn(name, played)
                    if p.is_enabled('#next'):
                        p.click('#next')
                self.assertGreater(len(schools), len(seen)/2, 'most schools have a link')
                self.assertEqual(schools, {n: recorded[n] for n in schools})
                if p.is_enabled('#prev'):
                    p.click('#prev')
                links = p.locator('#lines tbody a')
                school, link = links.last.text_content(), links.last
                # A search that finds the school by its conference must not hide its games.
                conference = next(r[2] for r in season['teams'] if r[1] == school)
                p.fill('#archiveFind', conference)
                link = p.locator('#lines tbody a').get_by_text(school, exact=True)
                link.wait_for()
                if self.start.startswith('http'):
                    self.assertGreaterEqual(link.bounding_box()['height'], 44)
                table, target, place = p.url, link.get_attribute('href'), p.inner_text('#page')
                self.assertNotIn('Find', table)
                link.press('Enter')
                p.wait_for_function('h=>location.hash===h&&$("title").textContent.includes("Game results")', arg=target)
                p.wait_for_function('$("title")===document.activeElement')
                games = [r for r in season['games'] if school in (r[2], r[4])]
                self.assertEqual(p.inner_text('#count'), f'{len(games)} rows')
                self.assertEqual(p.locator('#archiveTeam option:checked').text_content(), school)
                self.assertIn(school, p.inner_text('#title'))
                if year == done:
                    self.assertEqual(lab('SELECT count(DISTINCT game_id) FROM team_context WHERE season=? AND team_id=?', year, schools[school]), [(len(games),)])
                self.assertEqual(self.same(p, 'archive'), len(games))
                if reload:
                    p.reload()
                    self.settled(p)
                    self.assertEqual(p.inner_text('#count'), f'{len(games)} rows')
                p.go_back()
                p.wait_for_function("""([text,target])=>{const a=document.activeElement;
                    return a.closest('#lines')&&a.textContent===text&&a.getAttribute('href')===target}""", arg=[school, target])
                self.assertEqual((p.url, p.input_value('#archiveFind'), p.inner_text('#page')), (table, conference, place))
                p.go_forward()
                p.wait_for_function('n=>$("count").textContent===n', arg=f'{len(games)} rows')
                p.select_option('#archiveTeam', '')
                self.assertEqual(p.inner_text('#count').replace(',', ''), f"{len(season['games'])} rows")
                self.assertNotIn('archiveTeam', p.url)

    def test_profile_evidence(self):
        p = self.page
        p.click('#nba')
        p.wait_for_selector('#nbaTable tbody button')
        # A current player on one club, so the career has an unambiguous team link.
        name = p.evaluate("""()=>{
            const names=new Set([...$('nbaTable').querySelectorAll('tbody td:first-child button')].map(b=>b.textContent));
            return nbaLab.players.find(r=>r.season===release.year&&r.team_count===1&&r.player_id&&names.has(r.name)).name;
        }""")
        p.locator('#nbaTable tbody td:first-child button').filter(has_text=name).first.click()
        career = p.locator('#nbaCard').get_by_role('button', name='Career profile')
        career.press('Enter')
        link = p.locator('#profile a').first
        link.press('Enter')
        p.wait_for_selector('#shotLoad')
        p.go_back()
        p.wait_for_selector('#profile[open] a:focus')
        p.go_back()
        p.wait_for_selector('#nbaTable tbody button')
        p.wait_for_selector('#nbaCard button:focus')
        self.assertFalse(p.is_visible('#profile[open]'))
        self.assertTrue(career.evaluate('b=>b===document.activeElement'))

    def test_profile_chain(self):
        p = self.page
        p.evaluate("location.hash='standings=nba:all&view=players'")
        p.wait_for_selector('#standings tbody th button')
        pid = p.evaluate("""[...$('standings').querySelectorAll('tbody tr')].find(row=>{
            const player=nbaLab.lookupNBA(+row.dataset.player,release.year);
            return player?.player_id&&player.team_count===1&&row.querySelector('th button');
        }).dataset.player""")
        leader = p.locator(f'#standings tr[data-player="{pid}"] th button')
        leader.press('Enter')
        p.wait_for_selector('#profile[open]')
        first = p.inner_text('#profileTitle')
        p.go_back()
        p.wait_for_selector('#profile[open]', state='hidden')
        self.assertTrue(leader.evaluate('b=>b===document.activeElement'))
        p.go_forward()
        p.locator('#profile[open] a').first.press('Enter')
        p.wait_for_selector('#shotLoad')
        other = p.locator('#form .gameStar button:visible').filter(has_not_text=first).first
        other.press('Enter')
        p.wait_for_selector('#profile[open]')
        self.assertNotEqual(first, p.inner_text('#profileTitle'))
        p.go_back()
        p.wait_for_selector('#profile[open]', state='hidden')
        self.assertTrue(other.evaluate('b=>b===document.activeElement'))
        p.go_back()
        p.wait_for_selector('#profile[open]')
        self.assertEqual(first, p.inner_text('#profileTitle'))
        p.keyboard.press('Escape')
        p.wait_for_selector('#standings tbody th button:focus')
        self.assertTrue(leader.evaluate('b=>b===document.activeElement'))
        p.fill('#siteSearch', first)
        p.locator('#siteHits [role=option]').filter(has_text=first).first.click()
        p.wait_for_selector('#profile[open]')
        p.evaluate("()=>{const close=$('profile').querySelector('button');close.click();close.click()}")
        p.wait_for_selector('#siteSearch:focus')
        self.assertEqual(p.input_value('#siteSearch'), first)
        p.go_back()
        p.wait_for_selector('#historyList')

    def test_search_reload(self):
        p = self.page
        linked = espn_ids()
        names = lab("""SELECT any_value(player_id),name FROM players GROUP BY name HAVING count(DISTINCT player_id)=1
            AND NOT bool_or(level='NBA') AND count(*)>2 AND length(name)>12 ORDER BY name""")
        # One player with an address and one without.
        people = [next(r for r in names if (r[0] in linked) == has) for has in (True, False)]
        for route, target, (pid, name) in [(*place, person) for person in people for place in (
                ('standings=nba:all&view=players', '#standings tbody button'), ('view=methods', '#definitions h2'))]:
            with self.subTest(route=route, linked=pid in linked):
                p.evaluate('hash=>location.hash=hash', route)
                p.wait_for_selector(target)
                p.fill('#siteSearch', name)
                p.locator('#siteHits [role=option]').filter(has_text=name).first.click()
                p.wait_for_selector('#profile[open]')
                if pid in linked:
                    p.locator('#profile').get_by_role('button', name='Copy link').wait_for()
                self.assertEqual(p.url.split('#')[1], 'view=compare&profile='+linked[pid][0] if pid in linked else route)
                p.reload()
                p.wait_for_selector('#profile[open]')
                self.assertEqual(p.inner_text('#profileTitle'), name)
                p.go_back()
                p.wait_for_selector('#siteSearch:focus')
                p.wait_for_selector(target)
                self.assertEqual(p.url.split('#')[1], route)

    def test_minimums(self):
        """An empty box, and every number a box accepts, keeps the same rows."""
        p = self.page
        previous = p.evaluate('data.scoutYears.find(y=>y<release.year)')
        club = lab("""SELECT team FROM nba_lineup WHERE season=(SELECT max(season) FROM nba_lineup) AND size=5
            GROUP BY team ORDER BY count(*) DESC,team LIMIT 1""")[0][0]
        for view, address, box in [('nba', '#view=nba', '#nbaMin'), ('nba', f'#view=nba&nbaMode=lineups&nbaTeam={club}', '#nbaMinutes'),
                                   ('scout', '#view=scout', '#minimum'), ('scout', f'#view=scout&season={previous}', '#minimum'),
                                   ('scout', '#view=scout', '#scoutMinThrees'), ('scout', '#view=scout', '#scoutMinMinutes'),
                                   ('compare', '#view=compare', '#games')]:
            for value in ('', '.5', '-3'):
                with self.subTest(address=address, box=box, value=value):
                    self.view(address)
                    p.locator(box).evaluate('(el,v)=>{el.value=v;el.dispatchEvent(new Event("input"))}', value)
                    self.same(p, view)

    def test_early_minimums_are_written(self):
        """The lower minimum of a season's first weeks stays in the link, which may be opened months later."""
        p = self.page
        p.evaluate("""async y=>{
            for(const r of nbaLab.players)if(r.season===y)r.games=Math.min(r.games,4);
            await fetchBundle('scout-'+y);
            for(const r of bundles['scout-'+y])r[SC.gp]=Math.min(r[SC.gp],4);
        }""", YEAR)
        for tab, box, usual in [('#nba', '#nbaMin', '20'), ('#scout', '#minimum', '5')]:
            with self.subTest(box=box):
                p.click(tab)
                self.settled(p)
                start = p.input_value(box)
                self.assertLess(int(start), 5)
                self.assertIn(f'{box[1:]}={start}', p.url)
                p.fill(box, usual)
                self.settled(p)
                self.assertTrue(p.url.endswith(f'{box[1:]}={usual}'), p.url)
        # Once the usual minimum applies, a plain address opens at it and stays plain.
        if lab('SELECT max(games) FROM nba_players WHERE season=?', YEAR)[0][0] >= 20:
            self.view('#view=nba')
            self.assertEqual((p.input_value('#nbaMin'), p.url.split('#')[1]), ('20', 'view=nba'))

    def test_unlinked_comparison_survives(self):
        p = self.page
        p.click('#compare')
        p.wait_for_selector('#profiles button')
        linked = espn_ids()
        pid, name = next(r for r in college_only() if r[0] > 100000 and r[0] not in linked)
        p.fill('#search', str(pid))
        p.press('#search', 'Enter')
        p.select_option('#metric', 'rpg')
        shown = lambda: p.locator('#profiles button').all_inner_texts()
        chosen = shown()
        self.assertIn('Profile: '+name, chosen)

        def check(step):
            p.wait_for_selector('#profiles button')
            self.assertEqual(shown(), chosen, step)
            self.assertEqual(p.input_value('#metric'), 'rpg')
            self.assertIn('No verified link', p.inner_text('#linkStatus'))
            self.assertFalse(p.is_visible('#copyLink'))
            self.assertNotIn(str(pid), p.url)

        check('chosen')
        p.click('#scout')
        self.settled(p)
        p.go_back()
        check('Back')
        p.go_forward()
        self.settled(p)
        p.go_back()
        check('Forward and Back')
        p.reload()
        check('reload')
        # Opening a profile over it adds a step of its own.
        p.locator('#profiles button').last.press('Enter')
        p.wait_for_selector('#profile[open]')
        p.reload()
        p.wait_for_selector('#profile[open]')
        self.assertEqual(p.locator('#profiles button').all_text_contents(), chosen)
        p.keyboard.press('Escape')
        p.wait_for_selector('#profile[open]', state='hidden')
        check('profile, reload and Escape')
        p.click('#reset')
        self.settled(p)
        p.reload()
        self.settled(p)
        self.assertNotIn('Profile: '+name, shown())

    def choose(self, *pids):
        """Compare these players and no others."""
        p = self.page
        if not p.is_visible('#profiles'):
            p.click('#compare')
            p.wait_for_selector('#profiles button')
        while p.locator('#picks button').count():
            p.locator('#picks button').first.click()
        for pid in pids:
            p.fill('#search', str(pid))
            p.press('#search', 'Enter')
            p.wait_for_selector(f'#profile-{pid}')
        return p

    def named(self, address, *pids):
        """Open an address afresh: it shows exactly these players and no complaint."""
        q = self.fresh(self.start+'#view=compare&'+address)
        self.settled(q)
        self.assertEqual(q.evaluate('ids'), list(pids), address)
        self.assertEqual(q.inner_text('#linkStatus'), '', address)
        return q

    def test_college_player(self):
        """A player who never reached the NBA is named by ESPN ID, in a comparison and in a profile."""
        linked = espn_ids()
        pid, name = next(r for r in college_only() if r[0] in linked and '-' not in linked[r[0]][0])
        key = linked[pid][0]
        p = self.choose(pid)
        self.settled(p)
        self.assertEqual(p.url.split('#')[1], f'view=compare&players={key}')
        self.assertGreater(self.same(p, 'compare'), 0)
        button = p.locator(f'#profile-{pid}')
        button.press('Enter')
        p.locator('#profile').get_by_role('button', name='Copy link').wait_for()
        self.assertEqual(p.url.split('#')[1], f'view=compare&profile={key}')
        shown = p.inner_text('#profile')
        # The copied link opens in a clean browser, from the file as well as the server.
        for start in {self.copied(p).split('#')[0], (OUT/'index.html').as_uri()}:
            q = self.fresh(f'{start}#view=compare&profile={key}')
            q.locator('#profile').get_by_role('button', name='Copy link').wait_for()
            self.assertEqual(q.inner_text('#profileTitle'), name)
            q.keyboard.press('Escape')
            q.wait_for_selector('#profile[open]', state='hidden')
            q.wait_for_function('!location.hash.includes("profile=")')
        p.reload()
        p.locator('#profile').get_by_role('button', name='Copy link').wait_for()
        self.assertEqual(p.inner_text('#profileTitle'), name)
        self.assertIn(name, shown)
        p.go_back()
        p.wait_for_selector('#profile[open]', state='hidden')
        self.settled(p)
        self.assertEqual((p.url.split('#')[1], p.evaluate('ids')), (f'view=compare&players={key}', [pid]))
        p.go_forward()
        p.locator('#profile').get_by_role('button', name='Copy link').wait_for()
        self.assertEqual(p.url.split('#')[1], f'view=compare&profile={key}')

    def test_mixed_comparison(self):
        """An NBA player who has not appeared this season, whose NBA ID is in another file, beside a college player."""
        linked = espn_ids()
        college = next(pid for pid, _ in college_only() if pid in linked)
        nba, number = lab("""SELECT player_id,any_value(nba_id) FROM nba_players SEMI JOIN players USING(player_id)
            WHERE nba_id>0 GROUP BY player_id HAVING max(season)<? ORDER BY count(*) DESC,player_id LIMIT 1""", YEAR)[0]
        for pids in ((nba, college), (college, nba)):
            p = self.choose(*pids)
            self.settled(p)
            words = {nba: str(number), college: linked[college][0]}
            self.assertEqual(p.url.split('#')[1], 'view=compare&players='+','.join(words[i] for i in pids))
            self.assertGreater(self.same(p, 'compare'), 0)

    def test_two_espn_numbers(self):
        """Either number opens the career, and the two are not two players."""
        pid, keys = next((pid, keys) for pid, keys in espn_ids().items() if len(keys) > 1 and not any('-' in k for k in keys))
        for key in keys:
            self.named('players='+key, pid)
        q = self.fresh(self.start+'#view=compare&players='+','.join(keys))
        self.settled(q)
        self.assertIn('unavailable', q.inner_text('#linkStatus'))

    def test_college_number_of_an_nba_player(self):
        """A link made in college still works once he has an NBA ID, and then uses that."""
        linked = espn_ids()
        pid, nba = next(r for r in lab("""SELECT player_id,max(nba_id) FROM nba_players SEMI JOIN players USING(player_id)
            WHERE nba_id>0 GROUP BY player_id ORDER BY max(season),player_id""") if r[0] in linked)
        q = self.named('players='+linked[pid][0], pid)
        self.assertEqual(q.url.split('#')[1], f'view=compare&players={nba}')

    def test_shared_espn_number(self):
        """The bare number says it is shared. With a season it opens one career."""
        people = defaultdict(list)
        for pid, keys in espn_ids().items():
            for key in keys:
                if '-' in key:
                    people[key.split('-')[0]].append((pid, key))
        number, pair = next((n, found) for n, found in people.items() if len(found) > 1)
        for pid, key in pair:
            self.named('players='+key, pid)
        # A link with a season outlives the sharing: once the number is one career's, it opens that career.
        linked = espn_ids()
        pid = next(pid for pid, _ in college_only() if pid in linked and '-' not in linked[pid][0])
        self.named(f'players={linked[pid][0]}-{lab("SELECT max(season) FROM players WHERE player_id=?", pid)[0][0]}', pid)
        for field in ('players', 'profile'):
            q = self.fresh(f'{self.start}#view=compare&{field}={number}')
            self.settled(q)
            self.assertIn('more than one player', q.inner_text('#linkStatus'))
            self.assertEqual(q.evaluate('[String(ids),$("profile").open]'), [q.evaluate('String([127998,71877])'), False])

    def test_returning_player(self):
        """One search result, one career with both seasons, and a comparison saved under this season's old number."""
        linked = espn_ids()
        pid, name, old, new = next(r for r in lab("""SELECT a.player_id,a.name,a.team,b.team FROM players a JOIN players b USING(player_id,level)
            WHERE a.season=?-1 AND b.season=a.season+1 AND level='College' AND a.team<>b.team AND a.name=b.name AND length(a.name)>12
            AND (SELECT count(DISTINCT player_id) FROM players p WHERE p.name=a.name)=1 ORDER BY b.games DESC,player_id""", YEAR)
            if r[0] in linked and len(linked[r[0]]) == 1 and '-' not in linked[r[0]][0])
        p = self.page
        p.click('#compare')
        p.wait_for_selector('#profiles button')
        filters = {'level': '', 'metric': 'ppg', 'games': '0', 'columns': 'all'}
        p.evaluate('v=>localStorage.setItem("pathways.comparison",JSON.stringify(v))',
                   {'ids': [20000000+int(linked[pid][0][1:]), pid], 'filters': filters})
        p.reload()
        p.wait_for_selector('#profiles button')
        p.click('#restoreCompare')
        p.wait_for_function('$("saveStatus").textContent')
        self.assertEqual((p.inner_text('#saveStatus'), p.evaluate('ids')), ('Comparison restored.', [pid]))
        p.fill('#siteSearch', name)
        option = p.locator('#siteHits [role=option]').filter(has_text=name)
        option.first.wait_for()
        self.assertEqual(option.count(), 1)
        option.click()
        p.wait_for_selector('#profile[open]')
        shown = p.inner_text('#profile')
        for part in (old, new, f'School change: {old} → {new}'):
            self.assertIn(part, shown)

    def test_player_with_a_new_name(self):
        """Either name finds him once. His profile, link and saved comparison show the name he plays under now."""
        renamed = two_names()
        if not renamed:
            self.skipTest('Nobody has a new name this season')
        pid, now, then, school, key = renamed[0]
        p = self.page
        for name in (now, then):
            p.fill('#siteSearch', '')
            p.fill('#siteSearch', name)
            option = p.locator('#siteHits [role=option]').filter(has_text='also '+then)
            option.wait_for()
            self.assertEqual(p.locator('#siteHits strong').get_by_text(now, exact=True).count(), 1)
        option.click()
        p.locator('#profile').get_by_role('button', name='Copy link').wait_for()
        self.assertEqual(p.inner_text('#profileTitle'), now)
        self.assertEqual(p.url.split('#')[1], 'view=compare&profile='+key)
        q = self.fresh(self.copied(p))
        q.locator('#profile').get_by_role('button', name='Copy link').wait_for()
        self.assertEqual(q.inner_text('#profileTitle'), now)
        q.keyboard.press('Escape')
        q.wait_for_selector('#profile[open]', state='hidden')
        for name in (now, then):
            q.fill('#search', name)
            hit = q.locator('#hits button')
            self.assertEqual(hit.count(), 1)
            self.assertTrue(hit.inner_text().startswith(f'{now} (also {then}) · '), hit.inner_text())
        hit.click()
        q.wait_for_selector(f'#profile-{pid}')
        self.assertEqual(q.inner_text(f'#profile-{pid}'), 'Profile: '+now)
        self.assertIn(now, q.inner_text('#picks'))
        self.assertNotIn(then, q.inner_text('#picks'))
        q.click('#saveCompare')
        q.reload()
        q.wait_for_selector(f'#profile-{pid}')
        q.click('#reset')
        q.wait_for_selector(f'#profile-{pid}', state='detached')
        q.click('#restoreCompare')
        q.wait_for_selector(f'#profile-{pid}')
        self.assertEqual(q.inner_text(f'#profile-{pid}'), 'Profile: '+now)

    def test_careers_file_without_espn_ids(self):
        """The beta edition shares this page, and its careers file has no list yet."""
        p = self.choose(college_only()[0][0])
        p.evaluate('pageLinks.careers()')

    def test_unknown_espn_number(self):
        linked = espn_ids()
        known = next(keys[0] for keys in linked.values() if '-' not in keys[0])
        for key in ('e999999999', known+'-1950', known[1:]+'e', 'e'+known):
            for field in ('players', 'profile'):
                with self.subTest(key=key, field=field):
                    q = self.fresh(f'{self.start}#view=compare&{field}={key}')
                    self.settled(q)
                    self.assertIn('cannot find', q.inner_text('#linkStatus'))
                    self.assertFalse(q.evaluate('$("profile").open'))
                    self.assertEqual(q.url.split('#')[1], 'view=compare')
                    q.close()

    def test_page_under_a_linked_profile(self):
        """Following a club from a profile replaces the page below it. Coming back must restore that page too."""
        p = self.page
        p.click('#compare')
        p.wait_for_selector('#profiles button')
        pid, club, other = p.evaluate("""()=>{
            const rows=nbaLab.players.filter(r=>r.season===release.year&&r.team_count===1&&r.nba_id>0&&
                people.get(r.player_id)?.some(c=>c[2]===r.season&&c[3]==='NBA'&&c[4]===r.team));
            return [rows[0].nba_id,rows[0].team,rows[1].nba_id];
        }""")
        for how in ('Close', 'Escape'):
            for address in (f'view=compare&profile={pid}', f'view=compare&players={other}&level=NBA&profile={pid}'):
                with self.subTest(how=how, address=address):
                    p.goto('about:blank')
                    p.goto(self.start+'#'+address)
                    p.wait_for_selector('#profile[open]')
                    before = p.locator('#profiles').text_content()
                    p.locator(f'#profile a[href="#team=nba:{club}"]').first.press('Enter')
                    p.wait_for_selector('#shotLoad')
                    p.go_back()
                    p.wait_for_selector('#profile[open] a:focus')
                    self.assertEqual((p.locator('h1').text_content(), p.title()), ('Player comparison', 'Players · Second Break'))
                    if how == 'Close':
                        p.locator('#profile').get_by_role('button', name='Close').click()
                    else:
                        p.keyboard.press('Escape')
                    p.wait_for_selector('#profile[open]', state='hidden')
                    self.assertTrue(p.is_visible('#profiles'))
                    self.assertFalse(p.is_visible('#teamHome'))
                    self.assertEqual(p.locator('#profiles').text_content(), before)
                    self.assertEqual(p.url.split('#')[1], address.split('&profile=')[0])

    def test_ties_keep_one_order(self):
        """Sorting one column and then another must match a link that knows only the second."""
        p = self.page
        for view, first, second in [('scout', 'School', 'GP'), ('compare', 'Team', 'Level'), ('archive', 'School', 'Final AP'),
                                    ('nba', 'Club', 'GP'), ('recruiting', 'NBA PPG', 'Class')]:
            with self.subTest(view=view):
                self.view('#view='+view)
                heads = p.locator('#nbaTable thead' if view == 'nba' else '#lines thead')
                for name in (first, second):
                    heads.get_by_role('button', name=re.compile(rf'^{name}( [↑↓])?$')).click()
                self.assertIn('sort=', p.url)
                self.same(p, view)

    def test_no_link_while_loading(self):
        """Until a season arrives, the page still shows the previous table or none."""
        if not self.start.startswith('http'):
            self.skipTest('Requires HTTP interception')
        p, held = self.page, []

        def release_files(pattern):
            while held:
                held.pop().continue_()
            p.unroute(pattern)

        self.view('#view=nba')
        p.route('**/nba-*', lambda route: held.append(route))
        p.select_option('#nbaMode', 'lineups')
        p.wait_for_function("$('nbaPage').textContent==='Loading…'")
        self.assertFalse(p.is_visible('#copyLink'))
        release_files('**/nba-*')
        self.settled(p)
        self.assertIn('nbaMode=lineups', p.url)
        # A control changed while a link's season loads wins over the link.
        p.route('**/nba-*', lambda route: held.append(route))
        p.goto('about:blank')
        p.goto(self.start+'#view=nba&nbaMode=lineups&nbaMinutes=10&nbaSize=2')
        p.wait_for_function("$('nbaPage').textContent==='Loading…'")
        p.fill('#nbaMinutes', '60')
        release_files('**/nba-*')
        self.settled(p)
        self.assertEqual((p.input_value('#nbaMinutes'), p.input_value('#nbaSize')), ('60', '2'))
        self.same(p, 'nba')
        self.view('#view=transfers&open=1')
        p.wait_for_selector('#transferRows tbody tr')
        p.route('**/bundle-moves-*', lambda route: held.append(route))
        year = p.select_option('#transferYear', index=1)[0]
        p.locator('#transferList', has_text='Loading transfers…').wait_for()
        self.assertFalse(p.is_visible('#copyLink'))
        release_files('**/bundle-moves-*')
        self.settled(p)
        self.assertIn('transferYear='+year, p.url)

    def test_back_to_a_place_in_a_list(self):
        """Back lands on the link that was followed, on the same page of the table."""
        p = self.page
        p.click('#compare')
        p.wait_for_selector('#profiles button')
        pair = p.evaluate("""nbaLab.players.filter(r=>r.season===release.year&&r.nba_id>0&&
            people.get(r.player_id)?.filter(c=>c[2]===r.season&&c[3]==='NBA'&&c[4]===r.team).length===1).slice(0,2).map(r=>r.nba_id).join()""")
        for address, box, page in [('#view=scout', '#lines', '2'), ('#view=scout&sort=-ppg', '#lines', '2'), ('#view=scout', '#summary', '2'),
                                   ('#view=compare&players='+pair, '#pairResult', None), ('#view=transfers&open=1', '#transferRows', None)]:
            for reload in (False, True):
                if reload and box == '#pairResult':
                    continue  # A reload starts with this panel closed.
                with self.subTest(address=address, box=box, reload=reload):
                    self.view(address)
                    if page:
                        p.click('#next')
                    if box == '#pairResult':
                        p.click('#playerMatrix summary')
                        p.select_option('#pairSeason', f'NBA:{YEAR}')
                    links = p.locator(box+' a.evidenceLink')
                    links.first.wait_for()
                    link = links.nth(links.count()-1)
                    text, target = link.text_content(), link.get_attribute('href')
                    link.press('Enter')
                    p.wait_for_function('h=>location.hash===h&&$("teamContent").querySelector("h2,table")', arg=target)
                    if reload:
                        p.reload()
                        p.wait_for_function('$("teamContent").querySelector("h2,table")')
                    p.go_back()
                    p.wait_for_function("""([box,text,target])=>{const a=document.activeElement;
                        return a.closest(box)&&a.textContent===text&&a.getAttribute('href')===target}""", arg=[box, text, target])
                    if page:
                        self.assertEqual(p.inner_text('#page').split(' / ')[0], page)
                    # The list scrolls inside its own panel, so the link must be in view there.
                    self.assertTrue(p.evaluate("""box=>{const a=document.activeElement.getBoundingClientRect(),b=document.querySelector(box).getBoundingClientRect();
                        return a.bottom>b.top&&a.top<b.bottom&&a.right>b.left&&a.left<b.right}""", box))

    def test_links_without_opening_the_lab(self):
        """In a season's first days the usual pair has no current row. Its plain address needs nothing more."""
        if not self.start.startswith('http'):
            self.skipTest('Requires HTTP to alter the page')
        p, asked = self.page, []
        usual = p.evaluate('ids')

        def index(route):
            before, rest = route.fetch().text().split('const data=', 1)
            data, end = json.JSONDecoder().raw_decode(rest)
            fields, rows = data['nba']['players']
            data['nba']['players'][1] = [r for r in rows if r[fields.index('player_id')] not in usual]
            route.fulfill(body=before+'const data='+json.dumps(data).replace('<', r'\u003c')+rest[end:], content_type='text/html; charset=utf-8')

        def restart():
            p.goto('about:blank')
            p.goto(self.start)
            p.wait_for_selector('#historyList')

        p.route(re.compile(r'/(index\.html)?(\?.*)?$'), index)
        p.on('request', lambda r: asked.append(r.url) if 'bundle-pro' in r.url else None)
        restart()
        p.click('#compare')
        self.settled(p)
        self.assertEqual((p.inner_text('#linkStatus'), p.url.split('#')[1], asked), ('', 'view=compare', []))
        # One of them alone needs last season's ID, without a visit to NBA Lab.
        nba = lab('SELECT max(nba_id) FROM nba_players WHERE player_id=?', usual[1])[0][0]
        p.locator('#picks button').first.click()
        p.wait_for_function('n=>document.querySelectorAll("#profiles button").length===n', arg=1)
        self.settled(p)
        self.assertTrue(p.url.endswith(f'players={nba}'), p.url)
        # The same comparison, reached from a team page before any player has loaded.
        restart()
        p.evaluate('id=>{ids=[id];$("compare").click()}', usual[1])
        self.settled(p)
        self.assertTrue(p.url.endswith(f'players={nba}'), p.url)

    def test_any_choice(self):
        """Many mixes of every view's controls, chosen by rule from the build, survive a link.

        A high minimum or a small conference can match nobody, more so early in a season. Even mixes undo a choice
        that empties the table, so at least half have rows on any day. Odd mixes keep every choice, rows or not."""
        p = self.page
        old = [i for i, in lab("""SELECT player_id FROM nba_players SEMI JOIN players USING(player_id) WHERE nba_id>0
            GROUP BY player_id ORDER BY hash(player_id) LIMIT 7""")]
        for view, (box, controls) in VIEWS.items():
            found = 0
            for i in range(10):
                with self.subTest(view=view, mix=i):
                    self.view('#view='+view+('&open=1' if view in ('recruiting', 'transfers') else ''))
                    if view == 'compare':
                        p.fill('#search', str(old[i % len(old)]))
                        p.press('#search', 'Enter')
                        self.settled(p)
                    if view == 'scout':
                        p.click('#moreFilters')
                    for j in range(p.locator(controls).count()):
                        # A control can change or hide the ones after it, so take each in turn. Each mix leaves some alone,
                        # and most number boxes, because a high minimum in every one matches nobody.
                        control = p.locator(controls).nth(j)
                        if control.is_visible() and (i+j) % 3 in ((1,) if control.get_attribute('type') == 'number' else (1, 2)):
                            before = control.evaluate('e=>e.type==="checkbox"?e.checked:e.value')
                            control.evaluate("""(el,[n,number])=>{
                                if(el.type==='checkbox')el.checked=!!(n%2);
                                else if(el.type==='number')el.value=number;
                                else{
                                    const usable=[...el.options].filter(o=>!o.disabled);
                                    if(!usable.length)return;
                                    el.value=usable[n%Math.min(usable.length,24)].value;
                                }
                                el.dispatchEvent(new Event('input'));el.dispatchEvent(new Event('change'));
                            }""", [(i+1)*(2*j+3), NUMBERS[(i+j) % len(NUMBERS)]])
                            self.settled(p)
                            if i % 2 == 0 and not self.has_rows(p, view):
                                control.evaluate("""(el,v)=>{el[el.type==='checkbox'?'checked':'value']=v;
                                    el.dispatchEvent(new Event('input'));el.dispatchEvent(new Event('change'))}""", before)
                                self.settled(p)
                    for table in dict.fromkeys((box, '#lines')):
                        heads = p.locator(table+' thead button')
                        for step in (3*i+1, 5*i+2) if heads.count() and p.is_visible(table) else ():
                            heads.nth(step % heads.count()).evaluate('b=>b.click()')
                    found += self.same(p, view) > 0
            # Some mixes match nobody. If most did, this would prove little.
            with self.subTest(view=view):
                self.assertGreaterEqual(found, 4)

    def test_chart_fits_when_opened_from_a_link(self):
        self.page.set_viewport_size({'width': 1440, 'height': 900})
        for view in ('recruiting', 'transfers', 'compare', 'scout', 'quality'):
            with self.subTest(view=view):
                p = self.page
                p.goto('about:blank')
                p.goto(f'{self.start}#view={view}')
                p.wait_for_selector('#lines tbody tr')
                p.wait_for_selector('#chart svg')
                p.wait_for_function("(()=>{const c=$('chart');return c.querySelector('svg').viewBox.baseVal.width>=Math.min(960,c.clientWidth)})()")

    def test_feedback_names_the_page(self):
        """The message carries the page's address and the data dates, and nothing the reader typed."""
        p, dates = self.page, release()
        data = 'Data: '+', '.join(f'{name} finals through {day}' for name, day in (('College', dates['collegeThrough']), ('NBA', dates['nbaThrough'])) if day)
        # Read the address GitHub would get, without opening it.
        p.evaluate("""addEventListener('click',e=>{if(e.target.id==='feedback'){window.mail=e.target.href;e.preventDefault()}})""")

        def message(press):
            p.evaluate('window.mail=null')
            press()
            link = urlsplit(p.evaluate('window.mail'))
            self.assertEqual((link.scheme, link.netloc, link.path), ('https', 'github.com', '/Chris-Dunevant/Second-Break-public/issues/new'))
            fields = parse_qs(link.query)
            self.assertEqual(set(fields), {'title', 'body'})
            return fields['body'][0].strip().split('\n')

        link = p.locator('#feedback')
        self.assertEqual((link.inner_text(), link.count()), ('Send feedback', 1))
        self.assertGreaterEqual(link.bounding_box()['height'], 44)
        for view in (None, 'scout', 'archive', 'nba', 'methods'):
            with self.subTest(view=view):
                if view:
                    p.click('#'+view)
                    p.wait_for_function('v=>location.hash.startsWith("#view="+v)', arg=view)
                    if view != 'methods':
                        self.settled(p)
                page = '#'+p.url.split('#')[1]
                self.assertEqual(message(link.click), ['Page: '+page, data])
        # Back changes the page while the link keeps keyboard focus.
        link.focus()
        p.go_back()
        p.wait_for_function('location.hash.startsWith("#view=nba")')
        self.settled(p)
        link.focus()
        self.assertIn('#view=nba', message(lambda: p.keyboard.press('Enter'))[0])
        p.evaluate('location.hash="#standings=college:all&sort=net&find=private"')
        p.wait_for_selector('#standings')
        self.assertIn('private', p.url)
        self.assertTrue(message(link.click)[0].endswith('#standings=college:all&sort=net'))

    def test_copy(self):
        p = self.page
        p.click('#compare')
        p.wait_for_selector('#profiles button')
        self.assertEqual(p.locator('#copyLink:visible').count(), 1)
        p.evaluate('Object.defineProperty(navigator,"clipboard",{value:{writeText:()=>Promise.reject()}})')
        p.press('#copyLink', 'Enter')
        p.wait_for_selector('#pageShare [role=status]:has-text("selected")')
        field = p.locator('#pageShare input')
        self.assertEqual(field.evaluate('e=>e.value.slice(e.selectionStart,e.selectionEnd)'), p.url)
        self.assertGreaterEqual(p.locator('#copyLink').bounding_box()['height'], 44)