"""Team page layout, wording and accessibility on the assembled dashboard (REVIEW_URL)."""
from decimal import Decimal, ROUND_HALF_UP
import json
from urllib.parse import urlsplit

import dev
from qa_review import DashboardCase, lab

# Addresses and rows of the outside links on the current team page.
FOLLOW = '''[...document.querySelectorAll('#teamLinks a')].filter(a=>a.checkVisibility()).map(a=>{
    const r=a.getBoundingClientRect();
    return {href:a.getAttribute('href'),rel:a.rel,top:Math.round(r.top),width:r.width,height:r.height,right:r.right,
            name:a.getAttribute('aria-label')||a.textContent}})'''

# Every visible block in reading order, with the space left below its own content.
BLOCKS = '''[...document.querySelectorAll('#teamContent>*')].filter(el=>el.checkVisibility()).map(el=>{
    const r=el.getBoundingClientRect(),low=Math.max(...[...el.children].map(c=>c.getBoundingClientRect().bottom));
    return {id:el.id||el.className,left:r.left,right:r.right,top:r.top+scrollY,bottom:r.bottom+scrollY,spare:Number.isFinite(low)?r.bottom-low:0}})'''

# Text contrast (4.5:1, large text 3:1), focus ring contrast (3:1) and target size, for everything visible.
PROBLEMS = '''() => {
    const parts=s=>(s.match(/[\\d.]+/g)||[]).map(Number);
    const light=c=>c.slice(0,3).map(v=>(v/=255)<=.04045?v/12.92:((v+.055)/1.055)**2.4).reduce((s,v,i)=>s+v*[.2126,.7152,.0722][i],0);
    const ratio=(a,b)=>(Math.max(light(a),light(b))+.05)/(Math.min(light(a),light(b))+.05);
    const over=(c,b)=>b.map((v,i)=>c[i]*(c[3]??1)+v*(1-(c[3]??1)));
    const behind=el=>{
        if(!el)return [255,255,255];
        const c=parts(getComputedStyle(el).backgroundColor);
        return c.length&&(c[3]??1)===1?c.slice(0,3):over(c.length?c:[0,0,0,0],behind(el.parentElement));
    };
    const low=[],ring=[],small=[];let checked=0;
    for(const el of document.querySelectorAll('#teamHome *')){
        if(!el.checkVisibility()||el.disabled||el.id==='teamStatus')continue;
        const css=getComputedStyle(el),box=el.getBoundingClientRect(),name=`${el.tagName} ${el.textContent.trim().slice(0,30)}`;
        if([...el.childNodes].some(n=>n.nodeType===3&&n.textContent.trim())){
            checked++;
            const back=behind(el),size=parseFloat(css.fontSize),large=size>=24||size>=18.66&&css.fontWeight>=700;
            const found=ratio(over(parts(css.color),back),back);
            if(found<(large?3:4.5))low.push(`${name} ${found.toFixed(2)}`);
        }
        if(!el.matches('a,button,summary,select,input:not([type=file])'))continue;
        el.focus({preventScroll:true,focusVisible:true});
        const focus=getComputedStyle(el);
        if(document.activeElement===el&&(focus.outlineStyle==='none'||ratio(parts(focus.outlineColor),behind(el.parentElement))<3))ring.push(name);
        const target=el.closest('label')?.getBoundingClientRect()||box;
        if(target.width<24||target.height<24)small.push(`${name} ${target.width}x${target.height}`);
    }
    return [checked,low,ring,small];
}'''


def tenths(value):
    """One decimal with ties rounded up, as JavaScript toFixed does."""
    return str(Decimal(value).quantize(Decimal('.1'), ROUND_HALF_UP))


class TeamPage(DashboardCase):
    def open(self, team, width=390):
        p = self.page
        p.set_viewport_size({'width': width, 'height': 900})
        p.goto(p.url.split('#')[0] + '#team=' + team)
        p.wait_for_selector('#shotLoad' if team.startswith('nba') else '#collegeLeaders')
        return p

    def check_blocks(self, where):
        self.page.evaluate('new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(ok)))')
        blocks = self.page.evaluate(BLOCKS)
        for i, a in enumerate(blocks):
            with self.subTest(where=where, card=a['id']):
                self.assertLess(a['spare'], 60, 'blank space inside the card')
                if i:
                    self.assertGreaterEqual(a['top'], blocks[i - 1]['top'], 'reads out of order')
                below = [b for b in blocks[i + 1:] if b['left'] < a['right'] and b['right'] > a['left']]
                if below:
                    self.assertGreaterEqual(below[0]['top'], a['bottom'], 'cards overlap')
                    # A full-width block has to clear both columns.
                    if below[0]['right'] - below[0]['left'] < 1.5 * (a['right'] - a['left']):
                        self.assertLess(below[0]['top'] - a['bottom'], 20, 'blank space under the card')

    def test_cards_fill_columns(self):
        for team in ('college:150', 'nba:DEN'):
            for width in (1440, 1024):
                p = self.open(team, width)
                self.check_blocks((team, width))
                p.locator('#form details').first.locator('summary').first.click()
                self.check_blocks((team, width, 'earlier results open'))
            p.set_viewport_size({'width': 390, 'height': 900})
            self.check_blocks((team, 'narrowed to 390'))

    def test_custom_layout_fills_columns(self):
        p = self.open('nba:DEN', 1440)
        p.click('#customizeTeam summary')
        p.click('#down-form')
        p.check('#wide-units')
        p.uncheck('#show-tandems')
        self.check_blocks('preview')
        p.fill('#layoutName', 'Desk')
        p.click('#saveLayout')
        saved = p.evaluate("localStorage.getItem('baseline.layout.v1.nba')")
        p.reload()
        p.wait_for_selector('#units.layoutWide')
        self.check_blocks('saved')
        self.assertEqual(p.locator('#teamContent article').first.get_attribute('id'), 'shotLoad')
        self.assertEqual(p.evaluate("localStorage.getItem('baseline.layout.v1.nba')"), saved)

    def test_return_from_game_keeps_place(self):
        p = self.open('nba:DEN', 1440)
        link = p.locator('#form a[href*="&game="]').nth(4)
        link.scroll_into_view_if_needed()
        before = p.evaluate('scrollY')
        self.assertGreater(before, 0)
        href = link.get_attribute('href')
        link.click()
        p.wait_for_selector('#linkedGame')
        p.go_back()
        p.wait_for_function('h=>document.activeElement.hash===h', arg=href)
        self.assertAlmostEqual(p.evaluate('scrollY'), before, delta=2)

    def test_nba_points_share_once(self):
        p = self.open('nba:DEN')
        where = "season=(SELECT max(season) FROM nba_logs) AND team='DEN'"
        rows = lab(f'''SELECT p.name,t.* FROM (SELECT nba_id,count(*),sum(points),sum(seconds),sum(fga),sum(fta) FROM nba_logs
            WHERE {where} GROUP BY nba_id ORDER BY sum(points) DESC LIMIT 5) t
            JOIN (SELECT nba_id,any_value(name) AS name FROM nba_players
                WHERE season=(SELECT max(season) FROM nba_logs) GROUP BY nba_id) p USING(nba_id)''')
        self.assertEqual(len(rows), 5)
        for name, _, games, points, seconds, fga, fta in rows:
            with self.subTest(player=name):
                row = p.locator('#shotLoad .teamLine').filter(has_text=name)
                self.assertEqual(row.inner_text().count('PTS'), 1)
                shooting = tenths(50 * points / (fga + .44 * fta))
                self.assertEqual(row.locator(':scope > div').last.inner_text().split(),
                                 [tenths(points / games), 'PPG', shooting + '%', 'TS'])
                self.assertIn(f'{games} GP · {tenths(seconds / 60 / games)} MPG', row.inner_text())

    def test_short_load_announcement(self):
        p = self.open('college:150', 1440)
        self.assertEqual(p.locator('#teamContent').get_attribute('aria-live'), None)
        self.assertEqual(p.locator('#teamContent').evaluate("el=>!!el.closest('[aria-live],[role=status]')"), False)
        status = p.locator('#teamStatus')
        self.assertEqual(status.get_attribute('role'), 'status')
        # Clipped text stays in the accessibility tree; display:none would silence it.
        self.assertTrue(status.evaluate('el=>el.checkVisibility()&&el.offsetHeight<=1'))
        for select, code in (('#homeCollege', '153'), ('#homeNBA', 'BOS')):
            if select == '#homeNBA':
                p.click('#homePro')
            p.select_option(select, code)
            name = p.locator(select + ' option:checked').inner_text()
            p.wait_for_function("name=>document.querySelector('#teamStatus').textContent===name+' loaded'", arg=name)
        p.click('#homeConf a')
        p.wait_for_selector('#standings')
        self.assertEqual(status.inner_text(), p.inner_text('h1') + ' loaded')

    def pick(self, code):
        p = self.page
        p.select_option('#homeNBA', code)
        name = p.locator('#homeNBA option:checked').inner_text()
        p.wait_for_function("name=>document.querySelector('#teamStatus').textContent===name+' loaded'", arg=name)

    def test_follow_links_belong_to_the_chosen_club(self):
        teams = json.loads((dev.ROOT/'team_links.json').read_text(encoding='utf8'))['teams']
        p = self.open('nba:BOS')
        codes = p.eval_on_selector_all('#homeNBA option', 'options=>options.map(o=>o.value)')
        self.assertLessEqual(set(teams), set(codes), 'a listed code is not on the site')
        for width in (320, 360, 390):
            p.set_viewport_size({'width': width, 'height': 900})
            for code in codes:
                with self.subTest(width=width, code=code):
                    self.pick(code)
                    shown = p.evaluate(FOLLOW)
                    self.assertEqual([a['href'] for a in shown], [x['url'] for x in teams.get(code, [])])
                    self.assertLessEqual(len({a['top'] for a in shown}), 1, 'links wrapped')
                    for a in shown:
                        self.assertEqual(a['rel'], 'noopener noreferrer')
                        self.assertIn('external site', a['name'])
                        self.assertGreaterEqual(min(a['width'], a['height']), 44, a)
                        self.assertLessEqual(a['right'], width)
        p.evaluate('delete teamLinks.BOS')
        self.pick('BOS')
        self.assertFalse(p.is_visible('#teamLinks'), 'a club without links shows nothing')
        self.pick('DEN')
        p.click('#homeConf a')
        p.wait_for_selector('#standings')
        self.assertFalse(p.is_visible('#teamLinks'), 'standings')
        p.goto(p.url.split('#')[0] + '#team=college:153')
        p.wait_for_selector('#collegeLeaders')
        self.assertFalse(p.is_visible('#teamLinks'), 'college')

    def test_follow_links_cost_one_line_and_no_outside_request(self):
        p, seen = self.page, []
        p.on('request', lambda request: seen.append(request.url))
        address = p.url.split('#')[0]
        p.goto('about:blank')
        p.goto(address + '#team=nba:BOS')
        p.wait_for_selector('#shotLoad')
        p.wait_for_load_state('networkidle')
        self.assertEqual(len(p.evaluate(FOLLOW)), 3)
        host = urlsplit(address).netloc
        self.assertEqual([u for u in seen if urlsplit(u).scheme in ('http', 'https') and urlsplit(u).netloc != host], [])
        top = "document.querySelector('#teamContent').getBoundingClientRect().top+scrollY"
        with_links = p.evaluate(top)
        p.evaluate("document.querySelector('#teamLinks').hidden=true")
        self.assertLessEqual(with_links - p.evaluate(top), 48)

    def test_failed_load_is_announced(self):
        p = self.open('college:150')
        p.evaluate("""() => {
            const meta=document.createElement('meta');
            meta.httpEquiv='Content-Security-Policy';meta.content="script-src 'none'";
            document.head.append(meta);
        }""")
        p.select_option('#homeCollege', '2')  # Not loaded yet, so it needs a script.
        p.get_by_role('button', name='Retry').wait_for()
        self.assertIn('could not be loaded', p.inner_text('#teamStatus'))

    def test_what_changed_leads_recent_form(self):
        for team in ('college:150', 'nba:DEN'):
            for width in (390, 1440):
                with self.subTest(team=team, width=width):
                    p = self.open(team, width)
                    title = p.get_by_role('heading', name='What changed?', exact=True)
                    self.assertEqual(title.count(), 1)
                    self.assertEqual(p.locator('#teamContent article').first.get_attribute('id'), 'form')
                    # The answer follows its heading before records, charts and results.
                    order = p.evaluate("""() => [...document.querySelectorAll(
                        '#whatChanged,#form .margins,#changeTable,#form .formSplit,#form .gameStrip,#form .teamLine')]
                        .slice(0,6).map(el=>el.id||el.className)""")
                    self.assertEqual(order, ['whatChanged', 'margins', 'changeTable', 'formSplit', 'gameStrip', 'teamLine'])
                    self.assertEqual(p.get_by_role('table', name='What changed?', exact=True).count(), 1)
                    self.assertEqual(p.inner_text('#form').count('What changed?'), 1)
                    if width == 1440:
                        self.assertLess(title.bounding_box()['y'], 900, 'below the first desktop screen')

    def test_phone_jump_to_what_changed(self):
        p = self.open('college:150')
        jump = p.locator('#jumpChange')
        box = jump.bounding_box()
        self.assertLess(box['y'] + box['height'], 844, 'below the first phone screen')
        self.assertGreaterEqual(box['height'], 44)
        self.assertEqual(box['y'], p.locator('#copyTeam').bounding_box()['y'], 'should share a row')
        address = p.url
        jump.press('Enter')
        self.assertEqual(p.evaluate('document.activeElement.id'), 'whatChanged')
        self.assertTrue(0 <= p.locator('#whatChanged').bounding_box()['y'] < 844)
        self.assertEqual(p.url, address)
        p.click('#customizeTeam summary')
        p.uncheck('#show-form')
        self.assertFalse(jump.is_visible())
        p.check('#show-form')
        self.assertTrue(jump.is_visible())
        p.click('#homeConf a')
        p.wait_for_selector('#standings')
        self.assertFalse(jump.is_visible())
        self.assertFalse(self.open('nba:DEN', 1440).locator('#jumpChange').is_visible())

    def test_names_match_visible_labels(self):
        p = self.open('nba:DEN')
        links = p.locator('#form a[href*="&game="]')
        self.assertEqual(links.evaluate_all('els=>els.filter(a=>!a.ariaLabel.includes(a.textContent)).length'), 0)
        p.click('#customizeTeam summary')
        wrong = p.locator('#layoutCards input').evaluate_all('''els=>els.filter(el=>
            !el.ariaLabel.toLowerCase().includes(el.parentElement.textContent.toLowerCase())).map(el=>el.ariaLabel)''')
        self.assertEqual(wrong, [])
        # A label on a plain span is ignored, so each chart mark needs a role.
        games = lab("SELECT count(*) FROM nba_game WHERE season=(SELECT max(season) FROM nba_game) AND team='DEN'")[0][0]
        self.assertEqual(p.locator('#form .gameStrip').get_by_role('img').count(), min(10, games) if games >= 5 else 0)

    def test_contrast_and_targets(self):
        for theme in ('light', 'dark'):
            for team in ('college:150', 'nba:DEN'):
                p = self.open(team)
                p.evaluate('theme=>{document.documentElement.dataset.theme=theme}', theme)
                p.locator('#form a[href*="&game="]').first.click()
                p.wait_for_selector('#linkedGame caption a')
                p.evaluate("document.querySelectorAll('#teamHome details').forEach(el=>el.open=true)")
                p.click('#changeToggle')
                p.click('#copyReport')
                for width in (320, 720, 1440):  # 720 is a 1440px window at 200% zoom.
                    p.set_viewport_size({'width': width, 'height': 900})
                    with self.subTest(theme=theme, team=team, width=width):
                        self.assertTrue(p.evaluate('document.documentElement.scrollWidth<=innerWidth'))
                        checked, low, ring, small = p.evaluate(PROBLEMS)
                        self.assertGreater(checked, 200)
                        self.assertEqual(low, [])
                        self.assertEqual(ring, [])
                        self.assertEqual(small, [])
