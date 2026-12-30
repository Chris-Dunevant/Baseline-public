"""Performance invariants against a generated dashboard, independent of timing."""
from qa_review import DashboardCase, lab, scout_minimum


class Lazy(DashboardCase):
    def test_build_scoped_sidecars(self):
        from urllib.parse import parse_qs,urlsplit
        p=self.page
        # Removed scripts disappear from the DOM; file: has no resource timing.
        urls=[]
        p.on('request',lambda req:urls.append(req.url) if req.resource_type in ('script','fetch') else None)
        p.reload()
        p.wait_for_selector('#historyList')
        p.click('#scout')
        p.fill('#minimum',str(scout_minimum()))
        p.wait_for_selector('#lines tbody tr')
        p.click('#archive')
        p.wait_for_function('Object.keys(collegeYears).length>0')
        p.click('#home')
        p.click('#homePro')
        p.wait_for_selector('#shotLoad')
        for prefix in ('program-','bundle-scout-','college-','nba-'):
            self.assertTrue(any(urlsplit(url).path.split('/')[-1].startswith(prefix) for url in urls),(prefix,urls))
        for url in urls:
            query=parse_qs(urlsplit(url).query)
            if p.url.startswith('file:'):
                self.assertFalse(query)
            else:
                self.assertEqual(query.get('build'),[p.evaluate('release.built')])

    def test_ledger_views(self):
        p = self.page
        self.assertEqual(p.evaluate('typeof ledgerViews'), 'object')
        p.click('#compare')
        p.wait_for_selector('#chart circle')
        p.click('#lines th:nth-child(2) button')
        self.assertEqual(p.locator('#lines th').nth(1).get_attribute('aria-sort'), 'descending')
        p.fill('#games', '999')
        self.assertIn('No chart values', p.inner_text('#chart'))
        self.assertIn('No results', p.inner_text('#lines'))

    def test_rate_windows(self):
        self.assertEqual(self.page.evaluate('typeof nbaMetrics'), 'object')
        self.assertEqual(self.page.evaluate("""()=>{
          const r={games:10,minutes:36,points:10,poss:50,tracking_gp:2,drives:6,season:2026};
          nbaMetrics.derive(r,2027);
          const old=[r.points36,r.points100,r.drives_g];
          nbaMetrics.derive(r,2026);
          return [...old,r.points100];
        }"""), [10,20,3,None])

    def test_game_module(self):
        p = self.page
        self.assertEqual(p.evaluate('typeof nbaGamesIndex'), 'object')
        self.assertEqual(p.evaluate("""()=>{
          const {index,participation}=nbaGamesIndex;
          const game=['g','LAL',null,null,null,10], logs=[0,1,2,3,4].map(i=>['g','LAL',i,60,2]);
          const d={games:[game],logs}, first=index(d);
          const classify=(rows,id)=>participation(game,rows,id);
          return [first===index(d),first.byPlayer.get(2)[0]===logs[2],
            classify(logs,6), classify(logs.slice(1),6), classify(logs.slice(1),2),
            classify([...logs,['g','LAL',5,60,null]],6), classify([],6),
            classify([...logs,['g','LAL',5,60,1]],6)];
        }"""), [True, True, 'Without', 'Unknown', 'With', 'Unknown', 'Unknown', 'Unknown'])

    def test_only_visible_rows(self):
        p = self.page
        p.click('#homePro')
        p.select_option('#homeNBA', 'DEN')
        p.wait_for_selector('#rotation[data-team=DEN]')
        rows = p.locator('#units .teamLine')
        more = p.locator('#units summary')
        extra = int(more.inner_text().split()[1])
        self.assertEqual(rows.count(), 4)
        for _ in range(2):
            more.click()
            p.wait_for_function('n=>document.querySelectorAll("#units .teamLine").length===n', arg=4+extra)
            more.click()
        self.assertEqual(rows.count(), 4+extra)

    def test_career_art_without_lab(self):
        p = self.page
        p.click('#compare')
        p.wait_for_selector('#lines tbody tr')
        self.assertFalse(p.evaluate('!!researchData.pro'))
        logos = p.locator('#lines tbody tr').filter(has_text='Cooper Flagg').filter(has_text='NBA').locator('img.club')
        seasons=lab("SELECT season FROM nba_players WHERE name='Cooper Flagg' ORDER BY season")
        self.assertEqual(logos.count(), len(seasons))
        before = logos.evaluate_all('els=>els.map(i=>i.src)')
        if len(before)>1:
            self.assertNotEqual(before[0],before[1])
        p.click('#nba')
        p.fill('#nbaMin','0')
        p.wait_for_selector('#nbaTable tbody tr')
        p.click('#compare')
        self.assertEqual(before, logos.evaluate_all('els=>els.map(i=>i.src)'))

    def test_lineup_search_reuses_members(self):
        p = self.page
        p.click('#nba')
        p.select_option('#nbaYear', '2026')
        p.select_option('#nbaMode','lineups')
        p.wait_for_selector('#nbaWith option:nth-child(2)',state='attached')
        p.evaluate('window.firstMember=document.querySelector("#nbaWith option:nth-child(2)")')
        p.fill('#nbaSearch','jokic')
        p.wait_for_function('document.querySelector("#nbaTable tbody")?.innerText.includes("Jokić")')
        self.assertTrue(p.evaluate('window.firstMember.isConnected'))
        p.select_option('#nbaTeam','DEN')
        p.wait_for_function('!window.firstMember.isConnected')
        self.assertIn('Jokić',p.text_content('#nbaWith'))

    def test_game_index_reused(self):
        p = self.page
        p.click('#nba')
        p.select_option('#nbaYear','2026')
        p.fill('#nbaSearch','jokic')
        p.click('#nbaTable tbody button')
        p.click('#nbaCard [data-games]')
        p.wait_for_selector('#nbaGames tbody tr')
        p.keyboard.press('Escape')
        # Guard the season array against a second full scan, not the row objects.
        p.evaluate("""() => {
          const d=window.nbaSeasons[2026];window.reads=0;
          d.logs=new Proxy(d.logs,{get(a,key){
            if(typeof key==='string' && Number.isInteger(Number(key))) window.reads++;
            return Reflect.get(a,key);
          }});
        }""")
        p.select_option('#nbaMode','teams')
        p.select_option('#nbaTeam','DEN')
        p.click('#nbaTable tbody button')
        p.click('#nbaCard [data-games]')
        p.wait_for_selector('#nbaGames tbody tr')
        self.assertIn('82 logged games',p.inner_text('#nbaGames'))
        self.assertEqual(p.evaluate('window.reads'),0)
