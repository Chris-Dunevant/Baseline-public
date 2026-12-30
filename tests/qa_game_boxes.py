"""Game evidence on a matched preview (REVIEW_BUILD and REVIEW_URL)."""
import csv
from qa_review import DashboardCase, OUT, few_finals, lab, release
from qa_team_page import tenths
from qa_what_changed import college_team, college_games, nba_games

YEAR = release()['year']


class GameBoxes(DashboardCase):
    def test_windows_against_team_results(self):
        import duckdb
        p=self.page
        sources={
            f'college:{college_team()}':('collegeLeaders',f'''SELECT game_id,game_date,team_id club,opponent_team_id rival,
                team_score pts,field_goals_made fgm,field_goals_attempted fga FROM team_boxes WHERE season={YEAR}''',college_team()),
            'nba:DEN':('shotLoad',f'''SELECT game_id,game_date,team club,opponent rival,team_points pts,
                sum(fgm) fgm,sum(fga) fga FROM nba_logs WHERE season={YEAR} GROUP BY ALL''','DEN')}
        with duckdb.connect(str(OUT/'lab.duckdb'),read_only=True) as db:
            for route,(selector,sql,club) in sources.items():
                p.goto(p.url.split('#')[0]+'#team='+route)
                p.wait_for_selector('#'+selector)
                n=db.execute(f'SELECT count(*) FROM ({sql}) WHERE club=?',[club]).fetchone()[0]
                if n<5:
                    self.assertIn(few_finals(n),p.inner_text('#form'))
                    continue
                p.click('#changeToggle')
                expected=db.execute(f'''WITH sides AS ({sql}), recent AS (
                    SELECT a.game_id,a.game_date,a.fgm,a.fga,b.fgm om,b.fga oa,
                        (SELECT avg((x.pts>y.pts)::int) FROM sides x JOIN sides y
                         ON x.game_id=y.game_id AND x.club=y.rival AND x.rival=y.club
                         WHERE x.club=b.club AND x.game_date<a.game_date) strength,
                        row_number() OVER(ORDER BY a.game_date DESC,a.game_id DESC) n
                    FROM sides a JOIN sides b ON a.game_id=b.game_id AND a.rival=b.club AND a.club=b.rival
                    WHERE a.club=?)
                    SELECT if(count(*)=5,100*sum(fgm)/sum(fga),null),if(count(*)=5,100*sum(om)/sum(oa),null),if(count(strength)=5,100*avg(strength),null)
                    FROM recent WHERE n<=10 GROUP BY n<=5 ORDER BY (n<=5) DESC''',[club]).fetchall()
                for key,values in zip(('FG%','Opp FG%','Opp win %'),zip(*expected)):
                    cells=p.get_by_role('rowheader',name=key,exact=True).locator('..').locator('td').all_inner_texts()
                    # Opponents who had not played yet have no record, and the page counts the rest.
                    self.assertEqual([c.split()[0] if v is None else c for c,v in zip(cells,values)],
                                     ['—' if v is None else tenths(v)+'%' for v in values],(route,key))

    def test_short_and_tied_leaders(self):
        result=self.page.evaluate("""() => {
          const played=[3,2,1].map(id=>({id,pts:7,seconds:id===1?30:60}));
          const parent=document.createElement('div'),ids=[];
          const render=rows=>gameBoxes.leaders(parent,{played:rows,totals:{pm:0}},(_,p)=>ids.push(p.id));
          render(played);render(played.slice(-1));render([]);
          return [ids,parent.textContent];
        }""")
        self.assertEqual(result[0],[2,3,1])
        self.assertIn('Team +/− 0',result[1])
        self.assertIn('No logged scorers',result[1])

    def test_short_time_estimates(self):
        p=self.page
        result=p.evaluate('''() => {
          const players=Array.from({length:6},(_,i)=>[i,'Player',i===0?30:2394,2,1,1,0,0,0,1,1,0,0,0,0,null,null,null,null,null,false]);
          const side={pts:12,players};
          const boxes=gameBoxes.college({g:[side,{pts:10,players:[]}]});
          const {usage,assist}=boxes.get('g')[0].players[0];
          return [usage,assist];
        }''')
        self.assertEqual(result,[None,None])

    def test_college_export(self):
        p=self.page
        p.set_viewport_size({'width':320,'height':780})
        # Prefer the reviewed Duke–Texas Tech fixture when it is in the active box files.
        game,team,rival,pid,name,pts,ast,seconds,fgm,fga,tpm,tpa,ftm,fta,neutral=lab("""
            SELECT game_id,team_id,opponent_team_id,athlete_id,athlete_display_name,points,assists,
                (minutes*60)::INT,field_goals_made,field_goals_attempted,three_point_field_goals_made,
                three_point_field_goals_attempted,free_throws_made,free_throws_attempted,neutral_site
            FROM games JOIN schedules USING(season,game_id) JOIN registry USING(season,team_id)
            WHERE season=? AND conference IS NOT NULL AND starter AND field_goals_attempted>0
            ORDER BY (season=2027 AND game_id=401909692 AND athlete_id=5041937) DESC,
                neutral_site DESC,points DESC,game_id,athlete_id LIMIT 1""",YEAR)[0]
        p.goto(p.url.split('#')[0]+f'#team=college:{team}&game={game}')
        p.wait_for_selector('#boxDownload')
        if YEAR==2027 and game==401909692:
            self.assertIn('Period scores unavailable',p.inner_text('#linkedGame'))
        if neutral:
            self.assertIn('neutral',p.inner_text('#linkedGame'))
        self.assertTrue(p.evaluate('document.documentElement.scrollWidth<=innerWidth'))
        with p.expect_download() as dl:
            p.click('#boxDownload')
        with dl.value.path().open(encoding='utf-8-sig') as f:
            rows=list(csv.DictReader(f))
        player=next(r for r in rows if r['Source player ID']==str(pid))
        self.assertEqual([player[k] for k in ('Role','PTS','AST','Seconds','FGM','FGA','3PM','3PA','FTM','FTA','Plus/minus')],
                         ['Starter',*map(str,(pts,ast,seconds,fgm,fga,tpm,tpa,ftm,fta)),''])
        self.assertAlmostEqual(float(player['TS%']),50*pts/(fga+.44*fta))
        self.assertEqual({r['Team ID'] for r in rows},{str(team),str(rival)})
        self.assertTrue(all(not r['PTS'] and not r['Seconds'] for r in rows if r['Role']=='DNP'))
        p.locator('#linkedGame tbody button').filter(has_text=name).first.click()
        p.wait_for_selector('#modal[open]')
        self.assertIn(name,p.text_content('#who'))

    def test_full_season(self):
        p=self.page
        p.goto(p.url.split('#')[0]+'#team=nba:DEN')
        p.wait_for_selector('#shotLoad')
        n=lab("SELECT count(*) FROM nba_game WHERE season=? AND team='DEN'",YEAR)[0][0]
        if n<=10:
            self.assertFalse(p.locator('#seasonResults').count())
            self.assertEqual(p.locator('#form a[href*=\"&game=\"]').count(),n)
            return
        self.assertTrue(p.is_visible('#seasonResults summary'))
        p.click('#seasonResults summary')
        p.wait_for_selector('#seasonResults a[href*="&game="]')
        games=p.locator('#form a[href*="&game="]')
        self.assertEqual(games.count(),p.evaluate(f'nbaSeasons[{YEAR}].games.filter(g=>g[1]==="DEN").length'))
        last=games.last.get_attribute('href')
        games.last.click()
        p.wait_for_selector('#boxDownload')
        self.assertTrue(p.url.endswith(last))
        p.go_back()
        p.wait_for_function('h=>document.activeElement.hash===h',arg=last)
        self.assertTrue(p.is_visible('#seasonResults a[href^="#team=nba:"]:not([href*="&game="])'))

    def test_change_and_workload(self):
        p=self.page
        p.goto(p.url.split('#')[0]+'#team=nba:DEN')
        p.wait_for_selector('#shotLoad')
        self.assertTrue(p.is_visible('#changeTable'))
        games=lab(f'''SELECT sum(three_pm),sum(three_pa),sum(fgm),sum(fga) FROM nba_logs WHERE season={YEAR} AND team='DEN'
            GROUP BY game_date,game_id ORDER BY game_date DESC,game_id DESC LIMIT 10''')
        (pm,pa,made,tried),(pm2,pa2,made2,tried2)=[[sum(c) for c in zip(*part)] if part else [0]*4 for part in (games[:5],games[5:])]
        gap=f'— {len(games)-5}/5'
        for metric,last,before in [('3PM',f'{pm/5:.1f}',f'{pm2/5:.1f}'),('3PA',f'{pa/5:.1f}',f'{pa2/5:.1f}'),
                                   ('FG%',tenths(100*made/tried)+'%',tenths(100*made2/tried2)+'%' if tried2 else gap)]:
            cells=p.locator('#changeTable tbody tr').filter(has=p.get_by_text(metric,exact=True)).locator('td').all_inner_texts()
            self.assertEqual(cells[:2],[last,before if len(games)==10 else gap])
        used=lab("SELECT count(DISTINCT nba_id) FROM nba_logs WHERE season=? AND team='DEN'",YEAR)[0][0]
        self.assertEqual(p.locator('#shotLoad .workShares').count(),min(9,used))
        jokic=p.locator('#shotLoad .teamLine').filter(has_text='Jokić').inner_text()
        shares=lab(f'''SELECT unnest(['PTS','REB','AST','3PA']),unnest([sum(points) FILTER(nba_id=203999),sum(rebounds) FILTER(nba_id=203999),
            sum(assists) FILTER(nba_id=203999),sum(three_pa) FILTER(nba_id=203999)]),unnest([sum(points),sum(rebounds),sum(assists),sum(three_pa)])
            FROM nba_logs WHERE season={YEAR} AND team='DEN' ''')
        for metric,n,d in shares:
            self.assertIn(f'{metric} {tenths(100*n/d)}%',jokic)
        p.goto(p.url.split('#')[0]+f'#team=college:{college_team()}')
        p.wait_for_selector('#collegeLeaders')
        used=lab(f'SELECT count(DISTINCT athlete_id) FROM games WHERE season={YEAR} AND team_id=?',college_team())[0][0]
        self.assertEqual(p.locator('#collegeLeaders .workShares').count(),min(9,used))
        n=len(college_games(college_team()))
        if n>=5:
            p.click('#changeToggle')
            self.assertIn('Paint',p.inner_text('#changeTable'))
        self.assertEqual(p.locator('#form .gameStar').count(),2*min(n,5))
        self.assertTrue(p.evaluate('document.documentElement.scrollWidth<=innerWidth'))

    def test_recent_leaders(self):
        p=self.page
        p.goto(p.url.split('#')[0]+'#team=nba:DEN')
        p.wait_for_selector('#shotLoad')
        self.assertEqual(p.locator('#form .gameStar').count(),2*min(5,len(nba_games('DEN'))))
        first=p.locator('#form .gameStar').first.inner_text()
        for field in ('PTS','MIN','FG ','3P ','FT ','TS','USG','AST%','Team +/−','+/−'):
            self.assertIn(field,first)
        for label,n in [('AST',3),('REB',4),('STL',0),('BLK',0)]:
            field=label.lower()
            self.assertNotIn(label,p.evaluate('p=>gameBoxes.highlights(p)',{field:n}))
            self.assertIn(label,p.evaluate('p=>gameBoxes.highlights(p)',{field:n+1}))

    def test_nba_evidence(self):
        p=self.page
        p.goto(p.url.split('#')[0]+'#team=nba:DEN')
        game,rival,pts,allowed=lab(f'''SELECT game_id,opponent,points,allowed FROM nba_game WHERE season={YEAR} AND team='DEN'
            ORDER BY game_date DESC,game_id DESC''')[0]
        link=p.locator(f'#form a[href$="game={game}"]').first
        link.click()
        p.wait_for_selector('#linkedGame tbody tr')
        self.assertEqual(p.locator('#linkedGame caption').count(),2)
        self.assertTrue(p.evaluate('document.documentElement.scrollWidth<=innerWidth'))
        self.assertEqual(p.locator('#linkedGame tfoot [data-stat=pm]').all_inner_texts(),[f'{pts-allowed:+d}',f'{allowed-pts:+d}'])
        with p.expect_download() as save:
            p.click('#boxDownload')
        with save.value.path().open(encoding='utf-8-sig') as f:
            rows=list(csv.DictReader(f))
        self.assertEqual({r['Game ID'] for r in rows},{game})
        for club,score in [('DEN',pts),(rival,allowed)]:
            team=[r for r in rows if r['Team ID']==club]
            self.assertEqual(team[-1]['Role'],'Total')
            self.assertEqual(sum(int(r['PTS']) for r in team[:-1]),score)
            self.assertEqual(int(team[-1]['PTS']),score)
        first=p.locator('#linkedGame tbody button').first
        name=first.inner_text()
        first.click()
        p.wait_for_selector('#profile[open]')
        self.assertIn(name,p.inner_text('#profileTitle'))
        p.keyboard.press('Escape')
        p.click('#linkedGame > a')
        p.wait_for_function('g=>document.activeElement.hash?.endsWith("game="+g)',arg=game)
