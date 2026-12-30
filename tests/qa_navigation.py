"""Home discovery, persistence and navigation regression checks."""
import re
from urllib.parse import parse_qs
from qa_review import DashboardCase, few_finals, lab, scorer, release, scout_minimum, show

YEAR = release()['year']

DUKE = f'''SELECT t.game_id,t.team_score,t.allowed FROM team_context t JOIN team_boxes b USING(season,game_id,team_id)
    WHERE t.season={YEAR} AND t.team_id=150 ORDER BY b.game_date DESC,t.game_id DESC LIMIT 10'''
DENVER = f'''SELECT game_id,points,allowed FROM nba_game WHERE season={YEAR} AND team='DEN' ORDER BY game_date DESC,game_id DESC'''


class Navigation(DashboardCase):
    def test_header_rows(self):
        p=self.page
        for width in (1024,1271,1280,1366,1440,1920):
            p.set_viewport_size({'width':width,'height':900})
            brand,nav,search,theme=p.evaluate("""['.brand','nav','#siteFinder','#theme'].map(s=>{
                const r=document.querySelector('header '+s).getBoundingClientRect();return (r.top+r.bottom)/2})""")
            self.assertLess(abs(theme-brand),6,(width,'theme button wrapped'))
            self.assertLess(abs(search-brand),6,(width,'search wrapped'))
            if width>=1440:
                self.assertLess(abs(nav-brand),6,(width,'navigation wrapped'))
            self.assertTrue(p.evaluate('document.documentElement.scrollWidth<=innerWidth'),width)

    def test_net_rating_sign(self):
        p=self.page
        extremes=lab(f'SELECT arg_min(team,net_rating),arg_max(team,net_rating) FROM nba_teams WHERE season={YEAR}')[0]
        school=lab(f'''SELECT arg_max(team_id,net),arg_min(team_id,net) FROM (SELECT team_id,avg(team_score-allowed) net
            FROM team_context JOIN registry USING(season,team_id) WHERE season={YEAR} AND conference IS NOT NULL GROUP BY 1)''')[0]
        for key,sign in [(f'college:{school[0]}','positive'),(f'college:{school[1]}','negative'),('nba:'+extremes[0],'negative'),('nba:'+extremes[1],'positive')]:
            p.goto(p.url.split('#')[0]+'#team='+key)
            p.wait_for_selector('#collegeLeaders' if key.startswith('college') else f'#rotation[data-team={key[4:]}]')
            net=p.locator('.teamStrip>div').nth(1).locator('b')
            self.assertEqual(net.inner_text()[0],'+' if sign=='positive' else '-')
            self.assertEqual(net.get_attribute('class'),sign)

    def test_accents_optional(self):
        p=self.page
        p.click('#teamFinder summary')
        p.fill('#teamQuery','San Jose State')
        self.assertIn('San José State',p.inner_text('#teamResults'))
        p.locator('.teamRank').first.click()
        p.fill('#standingsFind','San Jose State')
        self.assertEqual(p.locator('#standings tbody tr').count(),1)
        p.click('#compare')
        p.wait_for_selector('#lines tbody tr')
        for query in ('Monte Morris','Monté Morris'):
            p.fill('#search',query)
            self.assertIn('Monté Morris',p.inner_text('#hits'))
        show(p, 'quality')
        p.select_option('#gapSeason','all')
        p.fill('#gapSearch','Petur Gudmundsson')
        p.wait_for_selector('#lines tbody tr')
        self.assertIn('Pétur Guðmundsson',p.inner_text('#lines'))
        p.click('#scout')
        p.fill('#find','San Jose')
        p.wait_for_selector('#lines tbody tr')
        self.assertIn('San José',p.inner_text('#lines'))

    def test_college_gap_retry(self):
        p=self.page
        if not p.url.startswith('http'):
            self.skipTest('Requires HTTP interception')
        requests=[]
        def stale(route):
            requests.append(route.request.url)
            if len(requests)==1:
                route.fulfill(content_type='application/javascript',body='window.collegeYears[2026]={teams:[]};')
            else:
                route.continue_()
        p.route('**/college-2026.js*',stale)
        show(p, 'quality')
        self.assertTrue(p.is_visible('#lines tbody button[data-gap-year="2026"]'))
        p.click('#lines tbody button[data-gap-year="2026"]')
        p.wait_for_selector('#lines button:text("Retry")')
        self.assertTrue(p.is_disabled('#export'))
        p.click('#lines button')
        p.wait_for_selector('#lines tbody tr')
        self.assertEqual(len(set(requests)),2)
        self.assertEqual(p.input_value('#archiveYear'),'2026')
        self.assertEqual(p.input_value('#archiveMode'),'gaps')

    def test_college_gap_evidence(self):
        import csv
        p=self.page
        show(p, 'quality')
        self.assertTrue(p.is_visible('#collegeGapLink'))
        self.assertFalse(p.evaluate(f'!!collegeYears[{YEAR}]'))
        p.click('#collegeGapLink')
        p.wait_for_selector('#lines tbody tr')
        self.assertEqual(p.input_value('#archiveMode'),'gaps')
        gaps=lab(f'''SELECT game_id::VARCHAR,team_score,pts::INT,school FROM (SELECT game_id,team_id,any_value(team_location) school,sum(points) pts FROM games WHERE season={YEAR} GROUP BY ALL) g
            FULL JOIN (SELECT game_id,team_id,team_score FROM team_boxes WHERE season={YEAR}) t USING(game_id,team_id)
            WHERE pts IS DISTINCT FROM team_score ORDER BY 1''')
        self.assertEqual(p.evaluate('rows.length'),len(gaps))
        self.assertEqual(p.locator('#lines tbody tr').count(),min(30,len(gaps)))  # One page.
        # ESPN corrects these games, so take one of each kind that is still open.
        kinds={'score mismatch':[g for g in gaps if None not in g[1:3]],'no team score':[g for g in gaps if g[1] is None]}
        for label,found in kinds.items():
            for game,score,points,team in found[:1]:
                p.fill('#archiveFind',game)
                own=[g for g in gaps if g[0]==game]
                self.assertEqual(p.locator('#lines tbody tr').count(),len(own))
                self.assertIn(team,p.inner_text('#lines'))
                self.assertIn(label,p.inner_text('#lines'))
                with p.expect_download() as dl:
                    p.click('#export')
                with dl.value.path().open(encoding='utf-8-sig') as f:
                    rows=list(csv.DictReader(f))
                self.assertCountEqual([(r['Team score'],r['Player sum']) for r in rows],
                                      [tuple('' if v is None else str(v) for v in g[1:3]) for g in own])
        p.select_option('#archiveYear','1978')
        self.assertTrue(p.is_disabled('#archiveMode option[value=gaps]'))
        self.assertEqual(p.input_value('#archiveMode'),'teams')

    def test_source_dates(self):
        p=self.page
        show(p, 'quality')
        release=p.evaluate('data.release')
        text=p.locator('#sourceDates').all_inner_texts()
        self.assertTrue(text,'Missing source dates in Data')
        for label,key in [('College finals','collegeThrough'),('NBA finals','nbaThrough'),('Ratings','ratingsThrough')]:
            self.assertIn(label+' through '+release[key],text[0])
        self.assertIn('Built '+release['built'][:16].replace('T',' ')+' UTC',text[0])
        p.click('#home')
        self.assertFalse(p.is_visible('#sourceDates'))

    def test_tournament_mirrors(self):
        p=self.page
        p.goto(p.url.split('#')[0]+'#team=college:150&through=1978&span=1')
        p.wait_for_selector('#tournamentWins')
        self.assertEqual(p.locator('#tournamentWins .teamLine').count(),4)
        p.click('#archive')
        for year,total in [(1978,32),(1979,40)]:
            p.select_option('#archiveYear',str(year))
            p.wait_for_function('y=>!!collegeYears[y]',arg=year)
            self.assertEqual(p.evaluate('y=>collegeYears[y].games.filter(r=>r[6]==="NCAA").length',year),total)

    def test_program_leaders(self):
        p=self.page
        p.goto(p.url.split('#')[0]+'#team=college:150&through=2025&span=1')
        p.wait_for_selector('#programRecord[open]')
        self.assertEqual(p.locator('#programLeaders').count(),1)
        self.assertIn('Cooper Flagg',p.inner_text('#programLeaders'))
        self.assertIn('19.16',p.inner_text('#programLeaders'))
        self.assertTrue(p.evaluate("!researchData['scout-2025']"))
        p.click('#programLeaders button')
        p.wait_for_selector('#modal[open]')
        self.assertIn('5041939',p.inner_text('#school'))
        p.keyboard.press('Escape')
        p.select_option('#recordEnd','2001')
        self.assertNotIn('Cooper Flagg',p.inner_text('#programRecord'))

    def test_scout_chart(self):
        p=self.page
        p.click('#scout')
        p.fill('#minimum',str(scout_minimum()))
        p.wait_for_selector('#lines tbody tr')
        self.assertEqual(p.locator('#plotBuilder').count(),1)
        p.fill('#find',scorer()[0])
        p.click('#plotBuilder summary')
        p.select_option('#scoutX','apg')
        p.select_option('#scoutY','ast_to')
        p.wait_for_selector('#scatter circle')
        self.assertEqual(p.locator('#scatter circle').count(),p.evaluate('rows.filter(r=>Number.isFinite(r[SC.apg])&&Number.isFinite(r[SC.ast_to])).length'))
        p.click('#saveScout')
        p.locator('#scatter circle').first.dispatch_event('click')
        self.assertTrue(p.is_visible('#modal'))
        p.keyboard.press('Escape')
        p.select_option('#scoutX','mpg')
        p.click('#restoreScout')
        self.assertEqual(p.input_value('#scoutX'),'apg')
        p.fill('#find','no-such-player-zz')
        self.assertIn('No paired',p.inner_text('#scatter'))

    def test_guard_screen(self):
        p=self.page
        p.click('#scout')
        p.fill('#minimum',str(scout_minimum()))
        p.wait_for_selector('#lines tbody button')
        self.assertEqual(p.locator('#scoutRole').count(),1)
        p.select_option('#scoutRole','G')
        p.click('#moreFilters')
        p.fill('#scoutMinRatio','2')
        name,ratio,*_=scorer(2)
        p.fill('#find',name)
        p.wait_for_selector('#lines tbody button')
        self.assertEqual(p.evaluate('rows.map(r=>r[SC.ast_to])'),[ratio])
        self.assertIn('AST/TO',p.evaluate('exportRows()[0]'))
        p.fill('#scoutMinRatio',f'{ratio+.01:.2f}')
        self.assertEqual(p.evaluate('rows.length'),0)
        p.fill('#find','')
        self.assertTrue(p.evaluate("rows.length>0&&rows.every(r=>['G','PG','SG'].includes(r[SC.position])&&r[SC.ast_to]>=+scoutMinRatio.value)"))

    def test_film_queue(self):
        p=self.page
        p.click('#scout')
        p.fill('#minimum',str(scout_minimum()))
        p.wait_for_selector('#lines tbody button')
        name,_,played,rival=scorer()
        p.fill('#find',name)
        p.locator('#lines tbody button').first.click()
        self.assertEqual(p.locator('#filmLog').count(),1)
        p.click('#filmLog summary')
        p.wait_for_selector('#filmLog tbody tr')
        self.assertEqual(p.locator('#filmLog tbody tr').count(),played)
        self.assertIn(rival,p.locator('#filmLog tbody tr').first.inner_text())
        p.locator('#filmLog input').first.check()
        if played > 1:
            p.locator('#filmLog input').nth(1).check()
        p.fill('#filmNote','Test private note')
        p.keyboard.press('Escape')
        p.reload()
        p.click('#scoutList summary')
        p.click('#scoutCompare .reviewFilm')
        p.click('#filmLog summary')
        p.wait_for_selector('#filmLog tbody tr')
        self.assertEqual(p.locator('#filmLog input:checked').count(),min(2,played))
        self.assertEqual(p.input_value('#filmNote'),'Test private note')
        self.assertNotIn('private',p.url)
        self.assertNotIn('Test private note',p.evaluate('JSON.stringify(exportRows())'))
        self.assertEqual(p.locator('#makeBrief').count(),1)
        p.click('#makeBrief')
        self.assertNotIn('Test private note',p.inner_text('#filmBrief'))
        self.assertEqual(p.locator('#filmBrief li').count(),min(2,played))
        p.check('#includeFilmNote')
        self.assertIn('Test private note',p.inner_text('#filmBrief'))
        p.emulate_media(media='print')
        self.assertFalse(p.is_visible('header'))
        self.assertTrue(p.is_visible('#filmBrief'))
        p.emulate_media(media='screen')
        p.keyboard.press('Escape')
        self.assertFalse(p.is_visible('#filmBrief'))

    def test_team_layout(self):
        p=self.page
        p.wait_for_selector('#collegeLeaders')
        self.assertEqual(p.locator('#customizeTeam').count(),1)
        p.click('#customizeTeam summary')
        p.uncheck('#show-form')
        p.click('#up-collegeLeaders')
        p.check('#wide-collegeLeaders')
        p.fill('#layoutName','Roster first')
        p.click('#saveLayout')
        p.reload()
        p.wait_for_selector('#collegeLeaders')
        self.assertFalse(p.is_visible('#form'))
        self.assertEqual(p.locator('#teamContent article').first.get_attribute('id'),'collegeLeaders')
        self.assertEqual(p.input_value('#layoutName'),'Roster first')
        p.click('#homePro')
        p.wait_for_selector('#shotLoad')
        self.assertTrue(p.is_visible('#form'))
        p.click('#homeSchool')
        p.wait_for_selector('#collegeLeaders')
        p.click('#customizeTeam summary')
        p.click('#resetLayout')
        self.assertTrue(p.is_visible('#form'))

    def test_program_record(self):
        p=self.page
        p.goto(p.url.split('#')[0]+'#team=college:150')
        p.wait_for_selector('#collegeLeaders')
        self.assertEqual(p.locator('#programRecord').count(),1)
        p.click('#programRecord summary')
        p.select_option('#recordEnd','2026')
        p.fill('#recordSpan','10')
        for value in ['283–72','79.7%','1 / 7 / 9','Outside NCAA archive']:
            self.assertIn(value,p.inner_text('#programRecord'))
        p.select_option('#recordEnd','2001')
        p.fill('#recordSpan','1')
        self.assertIn('6 wins',p.inner_text('#programRecord'))
        self.assertIn('82–72',p.inner_text('#programRecord'))
        self.assertEqual(p.locator('#tournamentWins .teamLine').count(),6)
        self.assertEqual(p.locator('#recordLink').count(),1)
        p.click('#recordLink')
        link=p.input_value('#teamLink')
        self.assertTrue(link.endswith('#team=college:150&through=2001&span=1'))
        p.goto(p.url.split('#')[0]+'#'+link.split('#')[1])
        p.reload()
        p.wait_for_selector('#programRecord[open]')
        self.assertEqual(p.input_value('#recordSpan'),'1')
        self.assertIn('6 wins',p.inner_text('#programRecord'))
        with p.expect_download() as dl:
            p.click('#recordCSV')
        import csv
        with dl.value.path().open(encoding='utf-8-sig',newline='') as stream:
            records=list(csv.DictReader(stream))
        self.assertEqual(len(records),1)
        self.assertEqual(records[0]['Observed NCAA wins'],'6')

    def test_scout_list(self):
        p=self.page
        p.click('#scout')
        p.fill('#minimum',str(scout_minimum()))
        p.wait_for_selector('#lines tbody button')
        self.assertEqual(p.locator('#scoutMinMinutes').count(),1)
        p.click('#moreFilters')
        p.fill('#scoutMinMinutes','30')
        p.fill('#scoutMinAssists','3')
        p.fill('#scoutMinUsage','20')
        p.click('#saveScout')
        for i in range(3):
            p.locator('#lines tbody button').nth(i).click()
            p.click('#scoutPin')
            p.keyboard.press('Escape')
        p.click('#scoutList summary')
        first=p.inner_text('#scoutCompare')
        self.assertEqual(p.locator('#scoutCompare tbody tr').count(),3)
        p.reload()
        p.click('#restoreScout')
        p.click('#scoutList summary')
        self.assertEqual(p.inner_text('#scoutCompare'),first)
        self.assertEqual(p.input_value('#scoutMinMinutes'),'30')
        self.assertTrue(p.evaluate('rows.length>2 && rows.every(r=>r[SC.mpg]>=30&&r[SC.apg]>=3&&r[SC.usage_pct]>=20)'))
        p.locator('#scoutCompare button[aria-label^=Remove]').first.click()
        self.assertEqual(p.locator('#scoutCompare tbody tr').count(),2)

    def test_directory_retry(self):
        p=self.page
        if not p.url.startswith('http'):
            self.skipTest('Requires HTTP interception')
        requests=[]
        def interrupt(route):
            requests.append(route.request.url)
            if len(requests)==1:
                route.abort()
            else:
                route.continue_()
        p.route('**/bundle-directory.js*',interrupt)
        p.fill('#siteSearch','Jokic')
        p.click('#siteStatus button')
        p.wait_for_selector('#siteHits [role=option]')
        self.assertEqual(len(set(requests)),2)
        self.assertIn('Jokić',p.inner_text('#siteHits'))

    def test_search_directory(self):
        p=self.page
        p.fill('#siteSearch','Nikola Jokic')
        p.wait_for_selector('#siteHits [role=option]',timeout=3500)
        self.assertIn('Nikola Jokić',p.inner_text('#siteHits'))
        self.assertTrue(p.evaluate('!researchData.careers && !researchData.pro'))
        p.press('#siteSearch','Enter')
        p.wait_for_selector('#profile[open]')
        self.assertIn('10001834',p.inner_text('#profile'))
        p.keyboard.press('Escape')
        p.fill('#siteSearch','Chris Johnson')
        self.assertGreater(p.locator('#siteHits [role=option]').count(),1)
        p.press('#siteSearch','ArrowDown')
        self.assertEqual(p.get_attribute('#siteSearch','aria-activedescendant'),'siteHit1')
        p.fill('#siteSearch','zzznosuchname')
        self.assertIn('No matches',p.inner_text('#siteStatus'))
        p.fill('#siteSearch','ACC')
        p.get_by_role('option',name='Atlantic Coast Conference').click()
        p.wait_for_selector('#conferenceView[open]')
        p.select_option('#conferenceSeason','2026')
        self.assertIn('Duke',p.inner_text('#conferenceView'))
        p.click('#conferenceView a[href="#team=college:150"]')
        p.wait_for_selector('#form a[href*="college:150"]')

    def test_site_search(self):
        p=self.page
        p.click('#compare')
        p.wait_for_selector('#profile-127998')
        self.assertEqual(p.locator('#siteSearch').count(),1)
        p.keyboard.press('/')
        p.keyboard.type('Duke')
        p.wait_for_selector('#siteHits [role=option]')
        p.keyboard.press('Enter')
        p.wait_for_selector('#form a[href*="college:150"]')
        self.assertTrue(p.url.endswith('#team=college:150'))
        p.go_back()
        p.wait_for_selector('#profile-127998')
        self.assertEqual(p.evaluate('document.activeElement.id'),'siteSearch')

    def test_private_downloads(self):
        p=self.page
        show(p, 'quality')
        if p.url.startswith('file:') and '/team-review/' in p.url:
            self.assertEqual(p.locator('#portable a[download]').count(),9)
            p.click('#portable summary')
            with p.expect_download() as dl:
                p.click('#portable a[download="teams.sqlite"]')
            import sqlite3
            from contextlib import closing
            with closing(sqlite3.connect(dl.value.path().as_uri()+'?mode=ro',uri=True)) as db:
                self.assertEqual(db.execute('select count(*) from teams').fetchone()[0],395)
        else:
            self.assertEqual(p.locator('#portable a').count(),0)
    def test_short_season(self):
        p=self.page
        p.select_option('#homeCollege','150')
        p.wait_for_selector('#collegeLeaders')
        p.evaluate("""() => {
            const team=window.programs[150];
            const start=`${release.year-1}-07-01`;
            team.history=team.history.filter((g,i)=>i<4||g[0]<start);
        }""")
        p.click('#home')
        p.wait_for_selector('#form')
        n=min(4,len(lab(DUKE)))
        self.assertIn(few_finals(n),p.inner_text('#form'))
        self.assertEqual(p.locator('#form .teamLine').count(),n)
        self.assertFalse(p.locator('#form .margins').count())
        self.assertFalse(p.locator('#form .gameStrip').count())
    def test_game_links(self):
        p=self.page
        # The newest final can be a score without players, or disagree with them. Open the newest that has a full box.
        duke=lab(f'''WITH sums AS (SELECT game_id,team_id,sum(points) pts FROM games WHERE season={YEAR} GROUP BY ALL)
            SELECT a.game_id::varchar,a.team_score,b.team_score,x.pts=a.team_score AND y.pts=b.team_score
            FROM team_boxes a JOIN team_boxes b USING(season,game_id) LEFT JOIN sums x ON x.game_id=a.game_id AND x.team_id=a.team_id
            LEFT JOIN sums y ON y.game_id=b.game_id AND y.team_id=b.team_id
            WHERE season={YEAR} AND a.team_id=150 AND b.team_id<>150 ORDER BY a.game_date DESC,1 DESC LIMIT 10''')
        for key,recent in [('college:150',duke),('nba:DEN',[(*g,True) for g in lab(DENVER)[:10]])]:
            game,pts,allowed,_=next(g for g in recent if g[3])
            score=f'{pts}–{allowed}'
            base=p.url.split('#')[0]+'#team='+key
            p.goto(base)
            p.wait_for_selector('#form')
            links=p.locator('#form a[href*="&game="]')
            self.assertEqual([a.get_attribute('href').split('&game=')[1] for a in links.all()],[g[0] for g in recent])
            links.nth([g[0] for g in recent].index(game)).click()
            p.wait_for_selector('#linkedGame')
            self.assertEqual(p.url,base+'&game='+game)
            self.assertEqual(p.locator('#linkedGame table').count(),2)
            for table,points in zip(p.locator('#linkedGame table').all(),score.split('–')):
                self.assertTrue(table.locator('caption').inner_text())
                self.assertGreaterEqual(table.locator('tbody tr').count(),5)
                self.assertEqual(table.locator('tfoot [data-stat=pts]').inner_text(),points)
            self.assertIn(score,p.inner_text('#linkedGame'))
            p.reload()
            p.wait_for_selector('#linkedGame')
            self.assertEqual(p.locator('#linkedGame table').count(),2)
            self.assertIn(score,p.inner_text('#linkedGame'))
            p.goto(base+'&game=9999999')
            p.wait_for_function("document.querySelector('#linkedGame')?.textContent.includes('unavailable')")
        # Remove the college game's player lines, leaving the team scores in place.
        gid=next(g[0] for g in duke if g[3])
        p.goto(p.url.split('#')[0]+'#team=college:150')
        p.wait_for_selector('#collegeLeaders')
        p.evaluate('gid=>{for(const side of programs[150].boxes[gid])side.players=[]}',gid)
        p.goto(p.url.split('#')[0]+'#team=college:150&game='+gid)
        p.wait_for_selector('#linkedGame:has-text("Team score only")')
        self.assertEqual(p.locator('#linkedGame tbody tr').count(),0)
        p.goto(p.url.split('#')[0]+'#team=nba:XXX')
        self.assertIn('Unknown team',p.inner_text('#teamWarning'))
    def test_recruit_band(self):
        p=self.page
        show(p, 'recruiting')
        p.select_option('#provider','247Sports')
        p.select_option('#year','2020')
        self.assertFalse(p.evaluate('!!researchData.recruits'))
        self.assertEqual(p.locator('#recruitDetail').count(),1)
        p.click('#recruitDetail summary')
        p.wait_for_selector('#classRows tbody tr')
        self.assertEqual(p.locator('#classRows tbody tr').count(),10)
        self.assertIn('Cade Cunningham',p.inner_text('#classRows'))
        self.assertIn('8 drafted',p.inner_text('#classCounts'))
        p.select_option('#classBand','51-100')
        self.assertEqual(p.locator('#classRows tbody tr').count(),45)
        self.assertIn('13 NBA',p.inner_text('#classCounts'))
        with p.expect_download() as dl:
            p.click('#classDownload')
        self.assertEqual(len(dl.value.path().read_text().splitlines()),46)
        p.select_option('#year','2019')
        self.assertIn('2019',p.inner_text('#classCounts'))
        self.assertFalse(p.evaluate('!!researchData.pro'))
    def test_direct_season_views(self):
        p=self.page
        p.click('#compare')
        for item in ['Game log','Shot mix','Teammate splits']:
            p.click('#lines [data-advanced="127998:2026"]')
            p.wait_for_selector('#seasonDetail[open]')
            target=p.locator('#seasonDetail').get_by_role('button',name=item,exact=True)
            self.assertEqual(target.count(),1)
            target.click()
            p.wait_for_selector('#nbaCard[open]')
            p.wait_for_selector('#shotMix h3' if item=='Shot mix' else '#nbaGames tbody tr')
            if item=='Teammate splits':
                p.wait_for_selector('#nbaGames select:focus')
            p.get_by_role('button',name='Back to comparison').click()
        p.click('#lines [data-season-link="127998:2026"]')
        p.get_by_role('button',name='Career profile').click()
        self.assertIn('Duke',p.inner_text('#profile[open]'))
        p.keyboard.press('Escape')
        self.assertTrue(p.is_visible('#nbaCard[open]'))
    def test_six_tabs_stay_whole(self):
        p=self.page
        for width in (320,360,390,430,480,560,561,768,800,1024,1280,1400,1401,1440,1920):
            p.set_viewport_size({'width':width,'height':900})
            tabs=p.locator('nav button:visible').evaluate_all("""all=>all.map(b=>{const text=document.createRange();text.selectNodeContents(b);
                const r=b.getBoundingClientRect(),t=text.getBoundingClientRect();
                return [b.textContent,text.getClientRects().length,t.left>=r.left&&t.right<=r.right&&r.left>=0&&r.right<=innerWidth,r.height,r.top]})""")
            self.assertEqual([t[0] for t in tabs],['Teams','Players','Pathways','History','Scouting','NBA Lab'],width)
            self.assertEqual([t[0] for t in tabs if t[1]!=1 or not t[2] or t[3]<44],[],(width,'wrapped, cut off or too short to touch'))
            self.assertEqual(len({t[4] for t in tabs}),2 if width<=560 else 1,(width,'rows of tabs'))

    def test_every_address_opens_its_view(self):
        p=self.page
        base=p.url.split('#')[0]
        # Address, page title, highlighted tab.
        views=[('compare','Players','Players'),('recruiting','Recruiting','Pathways'),('transfers','Transfers','Pathways'),
               ('archive','History','History'),('scout','Scouting','Scouting'),('nba','NBA Lab','NBA Lab'),
               ('quality','Data coverage',None),('methods','Methods and definitions',None)]
        def check(view,title,tab):
            p.wait_for_function('t=>document.title===t',arg=title+' · Baseline')
            p.wait_for_selector({'nba':'#nbaTable','methods':'#definitions h2'}.get(view,'#lines tbody tr'))
            self.assertEqual(p.url,base+'#view='+view)
            self.assertEqual(p.locator('nav [aria-pressed=true]').all_inner_texts(),[tab] if tab else [])
            self.assertEqual(p.get_attribute('#methods','aria-current'),{'methods':'page','quality':'true'}.get(view,'false'))
            self.assertEqual(p.locator('#pathViews').is_visible(),tab=='Pathways')
            self.assertEqual(p.locator('#sourceDates').is_visible(),tab is None)
        for case in views:
            with self.subTest(view=case[0]):
                p.goto(base+'#view='+case[0])
                check(*case)
                p.reload()
                check(*case)
        for case in reversed(views[:-1]):
            with self.subTest(back=case[0]):
                p.go_back()
                check(*case)
        p.click('#home')
        p.wait_for_selector('#form')
        self.assertIn('#team=college:153',p.url)

    def test_pathways_keeps_each_views_choices(self):
        p=self.page
        p.click('#paths')
        p.wait_for_selector('#lines tbody tr')
        self.assertTrue(p.url.endswith('#view=recruiting'))
        self.assertEqual(p.locator('#pathViews button').all_inner_texts(),['Recruiting','Transfers'])
        # A list that is not the one shown first, with a rank band that is not its first.
        provider,year,band=p.evaluate("""()=>{const all=data.recruiting[1],now=[$('provider').value,$('year').value];
            const r=all.find((r,i)=>r[0]!==now[0]&&String(r[1])!==now[1]&&all.some((o,n)=>n<i&&o[0]===r[0]&&o[1]===r[1]));return r.slice(0,3).map(String)}""")
        p.select_option('#provider',provider)
        p.select_option('#year',year)
        p.click('#recruitDetail summary')
        p.wait_for_selector('#classRows tbody tr')
        p.select_option('#classBand',band)
        shown=p.inner_text('#lines')
        p.locator('#transfers').press('Enter')
        p.wait_for_function("document.title==='Transfers · Baseline'")
        self.assertTrue(p.url.endswith('#view=transfers'))
        self.assertEqual(p.evaluate('document.activeElement.id'),'transfers')
        self.assertEqual(p.locator('#pathViews [aria-pressed=true]').all_inner_texts(),['Transfers'])
        self.assertEqual(p.locator('#lines tbody tr').count(),min(30,p.evaluate('data.moves[1].length')))
        self.assertFalse(p.is_visible('#recruits') or p.is_visible('#recruitDetail'))
        for back in (lambda:p.locator('#recruiting').press('Enter'),p.go_back):
            back()
            p.wait_for_function("document.title==='Recruiting · Baseline'")
            self.assertEqual([p.input_value(s) for s in ('#provider','#year','#classBand')],[provider,year,band])
            self.assertEqual(p.inner_text('#lines'),shown)
            p.click('#transfers')
            p.wait_for_function("document.title==='Transfers · Baseline'")
        p.click('#paths')
        self.assertEqual(parse_qs(p.url.split('#')[1]),{'view':['recruiting'],'provider':[provider],
                         'year':[year],'open':['1'],'classBand':[band]})
        for theme in range(2):
            p.locator('#recruiting').focus()
            p.keyboard.press('Tab')
            self.assertEqual(p.locator('#transfers:focus-visible').evaluate('el=>getComputedStyle(el).outlineStyle'),'solid')
            self.assertGreaterEqual(p.locator('#transfers').bounding_box()['height'],44)
            p.click('#theme')

    def test_data_coverage_opens_from_methods(self):
        import csv
        p=self.page
        p.click('#methods')
        p.wait_for_selector('#definitions h2')
        dates=p.inner_text('#sourceDates')
        for key in ('collegeThrough','nbaThrough','ratingsThrough'):
            if release().get(key):
                self.assertIn(release()[key],dates)
        # Dates and the link come before the definitions, on the first screen.
        link=p.get_by_role('link',name='Data coverage',exact=True)
        box=link.bounding_box()
        self.assertGreaterEqual(box['height'],44)
        self.assertLess(box['y']+box['height'],844)
        link.press('Enter')
        p.wait_for_selector('#lines tbody tr')
        self.assertTrue(p.url.endswith('#view=quality'))
        self.assertTrue(p.locator('h1').evaluate('el=>el===document.activeElement'))
        with p.expect_download() as out:
            p.click('#export')
        with out.value.path().open(encoding='utf-8-sig',newline='') as stream:
            rows=list(csv.reader(stream))
        self.assertEqual(rows[0],['Season','Team games','Player games','Appearances','Team gaps','Player gaps','Score gaps','Change %','Alert'])
        self.assertEqual(rows[1:],[['' if v is None else str(v).lower() if isinstance(v,bool) else f'{v:g}' if isinstance(v,float) else str(v) for v in r]
                                   for r in reversed(p.evaluate('data.coverage'))])
        # Changing the report keeps the keyboard where it is.
        p.locator('#gapSeason').focus()
        p.select_option('#gapSeason','all')
        p.wait_for_function("document.querySelector('#lines thead')?.textContent.includes('Reported GP')")
        self.assertNotEqual(p.evaluate('document.activeElement.tagName'),'H1')
        p.go_back()
        p.wait_for_selector('#definitions')
        self.assertEqual(p.evaluate('document.activeElement.id'),'quality')
        p.go_forward()
        p.wait_for_selector('#gapSearch')
        self.assertEqual(p.input_value('#gapSeason'),'all')

    def test_player_matrix(self):
        p = self.page
        p.click('#compare')
        p.wait_for_selector('#lines tbody tr')
        self.assertEqual(p.locator('#playerMatrix').count(),1)
        p.click('#playerMatrix summary')
        p.select_option('#pairSeason','NBA:2026')
        self.assertIn('54.78',p.inner_text('#playerMatrix table'))
        self.assertIn('61.72',p.inner_text('#playerMatrix table'))
        self.assertFalse(p.evaluate('!!window.researchData.pro'))
        p.click('#profile-127998')
        p.click('#profile [data-advanced="127998:2026"]')
        p.wait_for_selector('#seasonDetail[open]')
        self.assertIn('54.78',p.inner_text('#seasonDetail'))
        p.keyboard.press('Escape')
        p.wait_for_selector('#profile[open]')
        p.keyboard.press('Escape')
        p.fill('#games','65')
        self.assertIn('No shared',p.inner_text('#playerMatrix'))
    def test_peer_table(self):
        p = self.page
        for selector,code,peer,size in [('homeCollege','150','153',lab('SELECT count(*) FROM registry WHERE season=? AND conference IS NOT NULL',YEAR)[0][0]),('homeNBA','DEN','CHA',30)]:
            if selector=='homeNBA':
                p.click('#homePro')
            p.select_option('#'+selector,code)
            p.wait_for_selector('#form')
            self.assertEqual(p.locator('#peerTable').count(),1)
            p.click('#peerTable summary')
            p.wait_for_selector('#peerChoice')
            self.assertEqual(p.locator('#peerChoice option').count(),size)
            p.select_option('#peerChoice',peer)
            self.assertEqual(p.input_value('#'+selector),code)
            self.assertEqual(p.locator('#peerTable tbody tr').count(),5)
            self.assertIn('P',p.inner_text('#peerTable tbody'))
            if code=='150':
                rank=p.evaluate('''()=>{const net=r=>r[2]-r[3],all=Object.values(data.home.peers);
                    return 1+all.filter(r=>net(r)>net(data.home.peers[150])).length}''')
                net=re.search(rf'Net\s+\S+\s+#(\d+)/{size}',p.inner_text('#peerTable tbody'))
                self.assertEqual(int(net[1]),rank)
            self.assertTrue(p.evaluate('document.documentElement.scrollWidth<=innerWidth'))
            self.assertFalse(p.evaluate('!!window.researchData.pro'))

    def test_baseline(self):
        p = self.page
        self.assertIn('Baseline', p.title())
        self.assertEqual(p.text_content('header .brand'), 'BASELINE')
        p.select_option('#homeCollege','150')
        p.wait_for_selector('#collegeLeaders')
        self.assertEqual(p.locator('#form .gameStrip span').count(),len(lab(DUKE)))
        recent=lab(DUKE)[:5]
        split=p.locator('#form .formSplit span').all_text_contents()
        self.assertIn(f'{sum(g[1] for g in recent)/5:.1f}',split)
        self.assertIn(f'{sum(g[2] for g in recent)/5:.1f}',split)
        field=lab(f'SELECT avg(team_score),avg(allowed) FROM team_context WHERE season={YEAR}')[0]
        self.assertEqual(split[-4:],['Field','—',*(f'{v:.1f}' for v in field)])
        for mode in ('dark','light'):
            p.locator('#theme').press('Enter')
            p.reload()
            p.wait_for_selector('#form')
            self.assertEqual(p.evaluate('getComputedStyle(document.documentElement).colorScheme'),mode)
            self.assertEqual(p.input_value('#homeCollege'),'150')
            self.assertTrue(p.evaluate('document.documentElement.scrollWidth<=innerWidth'))

    def test_team_link(self):
        p = self.page
        self.assertEqual(p.locator('#copyTeam').count(), 1)
        for key, name in [('nba:DEN','Denver Nuggets'), ('college:150','Duke Blue Devils')]:
            base = p.url.split('#')[0].split('?')[0]
            p.goto(base + '?private=1#team=' + key)
            p.wait_for_selector('#form')
            p.locator('#copyTeam').press('Enter')
            link = p.input_value('#teamLink')
            self.assertEqual(link, ('' if base.startswith('file:') else base) + '#team=' + key)
            other = self.browser.new_page()
            self.addCleanup(other.close)
            other.add_init_script("localStorage.setItem('pathways.homeCollege','153')")
            other.goto((base if link.startswith('#') else '') + link)
            other.wait_for_selector('#form', timeout=5000)
            self.assertIn(name, other.inner_text('h1'))
            self.assertRegex(other.text_content('#kicker'), r'\d{4}–\d{2}.*Finals through \d{4}-\d\d-\d\d')

    def test_margin_windows(self):
        p = self.page
        for key, games in [('college:150', DUKE), ('nba:DEN', DENVER)]:
            margins=[pts-allowed for _,pts,allowed in lab(games)]
            last,before=sum(margins[:5])/5,sum(margins[5:10])/5
            values=[f'{v:+.1f}' if v>0 else f'{v:.1f}' for v in (last,before,last-before)]
            p.goto(p.url.split('#')[0] + '#team=' + key)
            p.wait_for_selector('#rotation[data-team=DEN]' if key.startswith('nba') else '#collegeLeaders')
            if len(margins)<5:
                self.assertIn(few_finals(len(margins)),p.inner_text('#form'))
                values=[]
            elif len(margins)<10:
                values[1:]=['—','—']
            self.assertEqual(p.locator('#form .margins b').all_text_contents(), values)
            if len(margins)>5:
                p.click('#form summary')
            self.assertEqual(p.locator('#form .teamLine:visible').count(), min(10,len(margins)))

    def test_saved_comparison(self):
        p = self.page
        p.click('#compare')
        p.wait_for_selector('#lines tbody tr')
        p.select_option('#level', 'NBA')
        p.select_option('#metric', 'ts_pct')
        p.fill('#games', '10')
        self.assertEqual(p.locator('#columns').count(), 1)
        p.select_option('#columns', 'shooting')
        self.assertNotIn('RPG', p.inner_text('#lines thead'))
        self.assertIn('GP', p.inner_text('#lines thead'))
        p.click('#saveCompare')
        p.click('#reset')
        p.reload()
        p.wait_for_selector('#lines tbody tr')
        p.click('#restoreCompare')
        self.assertEqual([p.input_value('#'+k) for k in ('level','metric','games','columns')],
                         ['NBA','ts_pct','10','shooting'])
        self.assertEqual(p.evaluate('getComputedStyle(document.querySelector("#lines td")).position'), 'sticky')
        with p.expect_download() as out:
            p.click('#export')
        self.assertIn('RPG', out.value.path().read_text().splitlines()[0])
        p.click('#clearCompare')
        self.assertTrue(p.is_disabled('#restoreCompare'))
        p.click('#scout')
        p.wait_for_selector('#board')
        p.go_back()
        p.wait_for_selector('#players')
        self.assertEqual(p.input_value('#columns'), 'shooting')

    def test_team_history(self):
        p = self.page
        p.select_option('#homeCollege', '150')
        p.wait_for_selector('#historyList')
        self.assertIn('#team=college:150', p.url)
        duke = p.url
        p.click('#homePro')
        p.select_option('#homeNBA', 'DEN')
        p.wait_for_selector('#rotation[data-team=DEN]')
        self.assertIn('#team=nba:DEN', p.url)
        p.go_back()
        p.wait_for_selector('#rotation[data-team=CHA]')
        p.go_back()
        p.wait_for_selector('#historyList')
        self.assertIn('Duke', p.inner_text('h1'))
        p.select_option('#homeCollege', '153')
        p.goto(duke)
        p.wait_for_function("document.querySelector('h1').textContent.includes('Duke')")
        p.reload()
        p.wait_for_selector('#historyList')
        self.assertEqual(p.input_value('#homeCollege'), '150')
        self.assertFalse(p.evaluate('!!window.researchData.pro'))

    def test_find_and_remember(self):
        p = self.page
        self.assertEqual(p.input_value('#homeCollege'), '153')
        self.assertEqual(p.locator('#teamFinder').count(), 1)
        p.click('#teamFinder summary')
        p.fill('#teamQuery', 'UNC')
        p.locator('#teamResults a').filter(has_text='North Carolina Tar Heels').click()
        p.click('#favoriteTeam')
        p.fill('#teamQuery', 'DEN')
        p.locator('#teamResults a').filter(has_text='Denver Nuggets').click()
        p.wait_for_selector('#rotation[data-team=DEN]')
        self.assertEqual(p.locator('#teamContent article').first.get_attribute('id'), 'form')
        self.assertIn('Jokić', p.inner_text('#shotLoad'))
        p.reload()
        p.wait_for_selector('#rotation[data-team=DEN]')
        p.click('#teamFinder summary')
        p.locator('#teamFavorites a').filter(has_text='Tar Heels').click()
        p.wait_for_selector('#historyList')
        self.assertIn('Denver Nuggets', p.inner_text('#teamRecent'))
        self.assertEqual(p.locator('#teamContent article').nth(1).get_attribute('id'), 'collegeLeaders')
        p.click('#favoriteTeam')
        self.assertFalse(p.locator('#teamFavorites a').count())
        self.assertTrue(p.evaluate('document.documentElement.scrollWidth<=innerWidth'))
