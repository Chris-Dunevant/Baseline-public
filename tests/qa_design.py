"""Box-score design checks on the assembled dashboard (REVIEW_URL): fonts, decimals, contrast, density and phones."""
import csv
import re

from qa_review import DashboardCase, show
from qa_team_page import PROBLEMS

DESKTOP, PHONE = {'width': 1440, 'height': 900}, {'width': 390, 'height': 844}
VIEWS = ('team', 'nbateam', 'game', 'scout', 'standings', 'nba', 'compare', 'archive', 'recruiting', 'transfers', 'quality', 'methods')
TABS = ('compare', 'recruiting', 'archive', 'scout', 'nba', 'transfers')
DIALOGS = ('player', 'nbaplayer')
READY = {'nba': '#nbaTable tbody tr', 'methods': '#definitions h2'}

# The team page contrast check, for every view, including chart labels.
CONTRAST = PROBLEMS.replace('#teamHome *', ':is(header,main,dialog[open]) *').replace(
    'parts(css.color)', 'parts(el.ownerSVGElement?css.fill:css.color)').replace('el.focus(', 'el.blur();el.focus(')
# Outlined controls, chart bars and meters need 3:1 against what is behind them.
OUTLINES = PROBLEMS.split('const low=')[0] + '''
    const all=[...document.querySelectorAll('button,select,input,textarea,summary,.rail i,.teamMeter i,.gameStrip i,.labStats i,main svg :is(rect,polyline)')]
        .filter(el=>el.checkVisibility()&&!el.disabled&&!el.closest('header'));
    const faint=[];
    for(const el of all){
        const css=getComputedStyle(el),drawn=el.matches('i,rect,polyline'),box=el.matches('details:not([open])>summary')?getComputedStyle(el.parentElement):css;
        if(!drawn&&!parseFloat(box.borderLeftWidth))continue;
        const color=el.ownerSVGElement?(css.fill==='none'?css.stroke:css.fill):drawn?css.backgroundColor:box.borderLeftColor;
        const found=ratio(parts(color),behind(el.parentElement));
        if(found<3)faint.push(`${el.tagName} ${el.id||el.textContent.trim().slice(0,30)} ${found.toFixed(2)}`);
    }
    return [all.length,[...new Set(faint)]];
}'''


class Design(DashboardCase):
    def visit(self, view):
        p = self.page
        p.evaluate("document.querySelectorAll('dialog[open]').forEach(el=>el.close())")
        base = p.url.split('#')[0]
        if view in ('team', 'nbateam', 'game', 'standings'):
            p.goto(base + ('#team=nba:DEN' if view == 'nbateam' else '#team=college:150'))
            p.wait_for_selector('#shotLoad' if view == 'nbateam' else '#collegeLeaders')
            if view == 'game':
                # The newest final can be a score without a box.
                boxed = p.evaluate("Object.keys(programs['150'].boxes)")
                links = p.locator('#form a[href*="&game="]')
                games = [href.split('&game=')[1] for href in links.evaluate_all('all=>all.map(a=>a.getAttribute("href"))')]
                links.nth(next(i for i, game in enumerate(games) if game in boxed)).click()
                p.wait_for_selector('#linkedGame caption')
            if view == 'standings':
                p.click('#homeConf a')
                p.wait_for_selector('#standings tbody tr')
        elif view in DIALOGS:
            table = '#lines' if view == 'player' else '#nbaTable'
            p.click('#scout' if view == 'player' else '#nba')
            p.fill('#minimum' if view == 'player' else '#nbaMin', '1')
            p.locator(table + ' tbody button').first.click()
            p.wait_for_selector('dialog[open]')
        elif view == 'methods':
            p.goto(base + '#view=methods')
            p.wait_for_selector(READY[view])
        else:
            show(p, view)
            if view in ('scout', 'nba'):
                p.fill('#minimum' if view == 'scout' else '#nbaMin', '1')
            p.wait_for_selector(READY.get(view, '#lines tbody tr'))
        p.evaluate('new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(()=>ok(true))))')
        return p

    def theme(self, name):
        self.page.evaluate('name=>{document.documentElement.dataset.theme=name}', name)

    def test_every_font_falls_back_to_sans_serif(self):
        # A list without a generic family uses the browser default, which is a serif font on most systems.
        for view in VIEWS:
            with self.subTest(view=view):
                p = self.visit(view)
                wrong = p.evaluate(r'''() => [...new Set([...document.querySelectorAll('body,body *')].filter(el=>el.checkVisibility()&&
                    (el.matches('input,select,textarea')||[...el.childNodes].some(n=>n.nodeType===3&&n.textContent.trim())))
                    .map(el=>getComputedStyle(el).fontFamily).filter(font=>!/(^|, )sans-serif$/.test(font)))]''')
                self.assertEqual(wrong, [])

    def decimals(self, table):
        """Shown decimal places per column, for columns of plain numbers."""
        found = self.page.locator(table).evaluate('''t => [...t.tHead.rows[0].cells].map((th,i)=>[th.textContent,
            [...t.tBodies[0].rows].map(r=>r.cells[i].textContent).filter(s=>/^-?[\\d,]+(\\.\\d+)?$/.test(s))])''')
        return {title: {len(v.partition('.')[2]) for v in values} for title, values in found if values}

    def test_decimals_align_in_each_column(self):
        p = self.visit('scout')
        for _ in range(3):
            places = self.decimals('#lines table')
            self.assertGreater(len(places), 6)
            self.assertEqual({k: v for k, v in places.items() if len(v) > 1}, {})
            if p.is_disabled('#next'):
                break
            p.click('#next')
        for _ in range(2):
            p.locator('#lines tbody button').nth(_).click()
            p.locator('#modal').get_by_role('button', name=re.compile('shortlist', re.I)).click()
            p.locator('#modal').get_by_role('button', name=re.compile('^Close')).click()
        p.click('#scoutList > summary')
        self.assertEqual({k: v for k, v in self.decimals('#scoutCompare > table').items() if len(v) > 1}, {})
        self.visit('nba')
        for mode in ('players', 'teams', 'lineups'):
            p.select_option('#nbaMode', mode)
            for group in p.locator('#nbaSet option').all_inner_texts():
                p.select_option('#nbaSet', label=group)
                if not p.locator('#nbaTable table').count():
                    continue
                with self.subTest(mode=mode, group=group):
                    self.assertEqual({k: v for k, v in self.decimals('#nbaTable table').items() if len(v) > 1}, {})
                    ranks = p.locator('#nbaRanks b').all_inner_texts()
                    self.assertLessEqual(len({len(v.partition('.')[2]) for v in ranks}), 1, ranks)

    def test_program_leaders_share_decimals(self):
        p = self.visit('team')
        p.click('#programRecord > summary')
        shown = re.findall(r'([\d.]+) PPG', p.locator('#programLeaders').text_content())
        self.assertGreater(len(shown), 1)
        self.assertEqual(len({len(v.partition('.')[2]) for v in shown}), 1, shown)

    def test_exports_keep_unpadded_values(self):
        for view in ('scout', 'nba'):
            p = self.visit(view)
            with p.expect_download() as out:
                p.click('#export')
            with out.value.path().open(encoding='utf-8-sig', newline='') as stream:
                rows = list(csv.reader(stream))
            self.assertEqual([v for r in rows[1:200] for v in r if re.fullmatch(r'-?\d+\.\d*0', v)], [], view)

    def test_dark_tables_and_logos_are_readable(self):
        self.theme('dark')
        for view in ('scout', 'standings', 'nba', 'recruiting'):
            with self.subTest(view=view):
                p = self.visit(view)
                lines, logos = p.evaluate('''() => {
                    const light=s=>{const c=s.match(/[\\d.]+/g).map(Number);return c[3]===0?0:(c[0]*.21+c[1]*.72+c[2]*.07)/255};
                    const seen=s=>[...document.querySelectorAll(s)].filter(el=>el.checkVisibility());
                    return [seen('td,tbody th').map(el=>light(getComputedStyle(el).borderBottomColor)),
                        seen('main img:not(.portrait)').map(el=>light(getComputedStyle(el).backgroundColor))];
                }''')
                self.assertLess(max(lines), .6, 'near-white table lines')
                self.assertGreater(min([1, *logos]), .8, 'logo without a light tile')

    def test_text_and_controls_have_contrast(self):
        for theme in ('light', 'dark'):
            for size in (DESKTOP, PHONE):
                self.page.set_viewport_size(size)
                for view in VIEWS + DIALOGS:
                    with self.subTest(theme=theme, width=size['width'], view=view):
                        p = self.visit(view)
                        self.theme(theme)
                        checked, low, ring, _ = p.evaluate(CONTRAST)
                        self.assertGreater(checked, 20)
                        self.assertEqual(low, [], 'text')
                        self.assertEqual(ring, [], 'focus ring')
                        found, faint = p.evaluate(OUTLINES)
                        self.assertTrue(found or view == 'methods')
                        self.assertEqual(faint, [], 'control outlines and bars')

    def test_active_view_has_one_style(self):
        styles = set()
        for view in ('team', *TABS):
            p = self.visit(view)
            pressed = p.locator('nav [aria-pressed=true]')
            self.assertEqual(pressed.count(), 1)
            p.mouse.move(0, 800)
            styles.add(pressed.evaluate('''el => {
                const s=getComputedStyle(el);return [s.color,s.backgroundColor,s.borderBottomColor,s.borderBottomWidth,s.fontWeight,s.fontSize].join()}'''))
        self.assertEqual(len(styles), 1, styles)

    def test_sections_have_a_rule_instead_of_a_box(self):
        for theme in ('light', 'dark'):
            self.page.set_viewport_size(DESKTOP)
            for view in ('team', 'nbateam', 'scout', 'standings', 'nba', 'compare', 'methods'):
                p = self.visit(view)
                self.theme(theme)
                found = p.evaluate('''() => {
                    const page=getComputedStyle(document.body).backgroundColor;
                    return [...document.querySelectorAll('.panel:not(details),.teamStrip')].filter(el=>el.checkVisibility()).map(el=>{
                        const s=getComputedStyle(el);
                        return [s.borderTopWidth,s.borderLeftWidth,s.borderRadius,['rgba(0, 0, 0, 0)',page].includes(s.backgroundColor)]});
                }''')
                self.assertTrue(found)
                self.assertEqual({tuple(row) for row in found}, {('2px', '0px', '0px', True)}, (theme, view))

    def test_tables_fit_more_rows(self):
        self.page.set_viewport_size(DESKTOP)
        for view, body, least in (('scout', '#lines', 14), ('standings', '.standingsScroll', 15)):
            with self.subTest(view=view):
                p = self.visit(view)
                heights, fit = p.locator(body).evaluate('''box => {
                    const rows=[...box.querySelectorAll('tbody tr')].map(r=>r.getBoundingClientRect()),end=Math.min(innerHeight,box.getBoundingClientRect().bottom);
                    return [rows.map(r=>r.height),rows.filter(r=>r.bottom<=end).length];
                }''')
                self.assertGreaterEqual(fit, min(least, len(heights)))
                self.assertLessEqual(max(heights), 34)

    def test_words_sit_left_and_numbers_right(self):
        for view in ('scout', 'standings', 'nba', 'compare', 'archive', 'nbaplayer'):
            with self.subTest(view=view):
                p = self.visit(view)
                wrong = p.evaluate(r'''() => [...document.querySelectorAll('main table,dialog[open] table')].filter(t=>t.checkVisibility()).flatMap(t=>
                    [...t.tHead.rows[0].cells].flatMap((th,i)=>{
                        const cells=[...t.tBodies[0].rows].map(r=>r.cells[i]).filter(Boolean),texts=cells.map(c=>c.textContent.trim()).filter(s=>s&&s!=='—');
                        if(!i||!texts.length)return [];
                        const words=texts.every(s=>/^\p{L}/u.test(s)),numbers=texts.every(s=>/^[-+]?[\d,.]+%?$/.test(s));
                        const want=words?'left':numbers?'right':null;
                        return want&&[th,...cells].some(c=>getComputedStyle(c).textAlign!==want)?[th.textContent+' '+want]:[];
                    }))''')
                self.assertEqual(wrong, [])

    def test_scouting_leads_with_numbers_on_screen_only(self):
        p = self.visit('scout')
        shown = [t.rstrip(' ↑↓') for t in p.locator('#lines th').all_inner_texts()]
        self.assertEqual(shown[:4], ['Player', 'School', 'GP', 'PPG'])
        self.assertEqual(shown[-2:], ['Conference', 'Season'])
        if p.is_visible('#moreFilters'):
            p.click('#moreFilters')
        p.fill('#scoutMinThrees', '1')
        p.wait_for_function("document.querySelector('#lines thead').textContent.includes('3PA/G')")
        shown = [t.rstrip(' ↑↓') for t in p.locator('#lines th').all_inner_texts()]
        self.assertEqual(shown[3:7], ['PPG', 'MPG', '3PA/G', 'FTA/G'])
        with p.expect_download() as out:
            p.click('#export')
        with out.value.path().open(encoding='utf-8-sig', newline='') as stream:
            self.assertEqual(next(csv.reader(stream))[:6], ['Player', 'School', 'Conference', 'Year', 'GP', 'PPG'])

    def test_seasons_show_the_full_range(self):
        """Tables, charts and notes say 2026–27. Exports keep the ending year."""
        p, bare = self.page, r'(?<![\d–.,#-])(?:19|20)\d\d(?![\d–.,-])'
        def check(name, season=0):
            with self.subTest(view=name):
                p.wait_for_selector('#lines tbody tr')
                shown = p.locator(f'#lines tbody tr td:nth-child({season+1})').evaluate_all('all=>all.map(td=>td.firstChild.textContent)')
                self.assertEqual([v for v in shown if not re.fullmatch(r'\d{4}–\d\d', v)], [])
                words = p.locator('#chart text,#chart title,#summary,#note,#archiveInfo,#picks').all_text_contents()
                self.assertEqual([w for w in words if re.search(bare, w)], [])
                # Chromium drops the eleventh quick download, so read the export's rows directly.
                head, rows = p.evaluate('exportRows()')
                self.assertEqual(head[season], 'Season')
                self.assertTrue(all(isinstance(r[season], int) for r in rows))
        for view, season in (('compare', 1), ('transfers', 0), ('quality', 0)):
            self.visit(view)
            check(view, season)
        p.select_option('#gapSeason', 'all')
        p.wait_for_function("document.querySelector('#lines thead')?.textContent.includes('Reported GP')")
        check('NBA gaps', 1)
        self.visit('archive')
        for year in (p.evaluate('release.year'), 2005):
            p.select_option('#archiveYear', str(year))
            for mode in p.locator('#archiveMode option:not([disabled])').evaluate_all('all=>all.map(el=>el.value)'):
                p.select_option('#archiveMode', mode)
                p.wait_for_function('y=>collegeYears[y]', arg=year)
                if p.locator('#lines tbody tr').count():
                    check(f'history {year} {mode}')
        self.visit('nba')
        self.assertEqual(p.locator('label:has(#nbaYear)').evaluate('el=>el.firstChild.textContent'), 'Season')

    def test_first_result_shows_on_a_phone(self):
        self.page.set_viewport_size(PHONE)
        for view, row in (('scout', '#lines tbody tr'), ('standings', '#standings tbody tr')):
            with self.subTest(view=view):
                p = self.visit(view)
                p.evaluate('scrollTo(0,0)')
                # The header names both dates when only one league played the newest day. Check both kinds of day.
                for college, nba in (('2026-12-27', '2026-12-27'), ('2026-12-23', '2026-12-25')):
                    p.evaluate('days=>drawStamp(...days)', [college, nba])
                    stamp = p.locator('#stamp')
                    self.assertLessEqual({college, nba}, set(stamp.inner_text().split()))
                    self.assertGreaterEqual(stamp.evaluate('el=>parseFloat(getComputedStyle(el).fontSize)'), 12)
                    box = p.locator(row).first.bounding_box()
                    # Two lines of text and padding. A long name may wrap further, so the row's own height is not a limit.
                    self.assertLessEqual(box['y'] + 44, PHONE['height'], (college, nba))
                # Nothing was hidden to make room, apart from the minimums behind More filters.
                controls = '#board' if view == 'scout' else '#standingsView > .row:first-child'
                self.assertTrue(p.locator(controls).evaluate('el=>[...el.querySelectorAll(":scope>label,:scope>button,:scope>details,:scope>a")].every(c=>c.matches(".more")||c.checkVisibility())'))
                small = p.locator(controls).evaluate('el=>[...el.querySelectorAll("button,select,summary,input:not([type=checkbox])")].filter(c=>c.offsetHeight&&c.offsetHeight<44).map(c=>c.id||c.textContent)')
                self.assertEqual(small, [])

    def test_no_sideways_scroll(self):
        for width in (160, 320, 390):
            self.page.set_viewport_size({'width': width, 'height': 844})
            for view in VIEWS + DIALOGS:
                with self.subTest(width=width, view=view):
                    p = self.visit(view)
                    self.assertEqual(p.evaluate('Math.max(0,document.documentElement.scrollWidth-innerWidth)'), 0)
                    self.assertTrue(p.evaluate("[...document.querySelectorAll('dialog[open]')].every(el=>el.scrollWidth<=el.clientWidth)"))

    def test_dark_mode_prints_in_light_colors(self):
        p = self.visit('team')
        self.theme('dark')
        p.emulate_media(media='print')
        try:
            regular = p.evaluate("""() => ({
                bg: getComputedStyle(document.body).backgroundColor,
                fg: getComputedStyle(document.body).color,
                hdr: getComputedStyle(document.querySelector('header')).display,
                actions: getComputedStyle(document.querySelector('.pageActions')).display,
            })""")
            self.assertEqual(regular, {'bg': 'rgb(255, 255, 255)', 'fg': 'rgb(16, 34, 44)', 'hdr': 'none', 'actions': 'none'})
        finally:
            p.emulate_media(media='screen')
            self.theme('light')

    def test_nba_lineup_names_flow_inline(self):
        for size in (DESKTOP, PHONE):
            self.page.set_viewport_size(size)
            p = self.visit('nbateam')
            p.wait_for_selector('#units .teamLine button')
            for sel, count in (('#units .teamLine', 5), ('#tandems .teamLine', 2)):
                if not p.locator(sel + ' button').count():
                    continue
                with self.subTest(width=size['width'], sel=sel):
                    info = p.locator(sel).first.locator('button').evaluate_all('''bs => {
                        const rs = bs.map(b => b.getBoundingClientRect());
                        const tops = rs.map(r => Math.round(r.top));
                        let hGap = 999, vGap = 999;
                        for (let i = 1; i < rs.length; i++) {
                            if (tops[i] === tops[i - 1]) hGap = Math.min(hGap, rs[i].left - rs[i - 1].right);
                            else vGap = Math.min(vGap, rs[i].top - rs[i - 1].bottom);
                        }
                        return {display: getComputedStyle(bs[0]).display, count: bs.length,
                                lines: new Set(tops).size, minH: Math.min(...rs.map(r => r.height)), hGap, vGap};
                    }''')
                    self.assertEqual(info['display'], 'inline-flex')
                    self.assertEqual(info['count'], count)
                    self.assertLess(info['lines'], count)
                    self.assertGreaterEqual(info['minH'], 24)
                    self.assertGreaterEqual(info['hGap'], 4)
                    self.assertGreaterEqual(info['vGap'], 0)

    def test_nba_lab_pins_clear_on_mode_change(self):
        p = self.visit('nba')
        p.select_option('#nbaMode', 'players')
        p.wait_for_selector('#nbaTable tbody button')
        player_name = p.locator('#nbaTable tbody button').first.inner_text()
        p.locator('#nbaTable tbody button').first.click()
        p.wait_for_selector('#nbaCard[open]')
        p.get_by_role('button', name='Compare season +').click()
        self.assertTrue(p.is_visible('#nbaPins'))
        self.assertIn(player_name, p.inner_text('#nbaPins'))
        p.select_option('#nbaMode', 'teams')
        p.wait_for_selector('#nbaTable tbody button')
        self.assertFalse(p.is_visible('#nbaPins'))
        p.locator('#nbaTable tbody button').first.click()
        p.wait_for_selector('#nbaCard[open]')
        p.get_by_role('button', name='Compare season +').click()
        self.assertTrue(p.is_visible('#nbaPins'))
        self.assertNotIn(player_name, p.inner_text('#nbaPins'))
        p.select_option('#nbaMode', 'lineups')
        p.wait_for_selector('#nbaTable tbody button')
        self.assertFalse(p.is_visible('#nbaPins'))

    def test_copy_game_link_preserves_game_id(self):
        p = self.visit('game')
        self.assertIn('&game=', p.url)
        expected_hash = '#' + p.url.split('#', 1)[1]
        self.assertEqual(p.inner_text('#copyTeam'), 'Copy game link')
        p.click('#copyTeam')
        self.assertTrue(p.input_value('#teamLink').endswith(expected_hash))

    def test_lineup_dialog_title_is_plain_text_at_phone_width(self):
        self.page.set_viewport_size(PHONE)
        p = self.visit('nba')
        p.select_option('#nbaMode', 'lineups')
        p.wait_for_selector('#nbaTable tbody button')
        expected = p.locator('#nbaTable tbody button').first.inner_text()
        p.locator('#nbaTable tbody button').first.click()
        p.wait_for_selector('#nbaCard[open]')
        self.assertEqual(p.locator('#nbaCardTitle button').count(), 0)
        self.assertEqual(p.locator('#nbaCardTitle a').count(), 0)
        self.assertEqual(p.inner_text('#nbaCardTitle'), expected)
        self.assertLess(p.locator('#nbaCardTitle').bounding_box()['height'], 200)
        self.assertEqual(p.locator('#nbaCard > .row').last.locator('button').count(), 5)
