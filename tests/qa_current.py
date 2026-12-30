"""End-to-end checks for the provisional season on the dashboard."""
from playwright.sync_api import sync_playwright
from qa_review import OUT, lab, release, scout_minimum, with_a_game
from qa_team_rankings import EAST

year=release()['year']
import sys
import duckdb

url=sys.argv[1] if len(sys.argv)>1 else (OUT/'index.html').as_uri()
with sync_playwright() as pw:
    browser=pw.chromium.launch()
    page=browser.new_page(viewport={'width':360,'height':800})
    errors=[]
    page.on('pageerror',lambda e: errors.append(str(e)))
    page.goto(url)
    page.click('#compare')
    page.wait_for_selector('#lines tbody tr')
    if lab("SELECT count(*) FROM nba_players WHERE season=? AND name='Cooper Flagg'",year)[0][0]:
        assert f'{year-1}–{year%100:02}' in page.inner_text('#lines'), 'No current player season'
    page.click('#scout')
    page.wait_for_selector('#board')
    assert page.input_value('#season')==str(year)
    page.fill('#minimum',str(scout_minimum()))
    rows,conferences=lab('''SELECT count(*) FILTER(gp>=?),count(distinct conference) FROM scouting
        WHERE season=? AND (gp>=10 OR conference IS NOT NULL)''',scout_minimum(),year)[0]
    assert page.locator('#lines tbody tr').count()==min(30,rows)
    assert page.locator('#conf option').count()==conferences+1
    assert page.locator('#lines .club').count()>=min(25,rows)
    assert page.locator('#lines .conference-logo').count()>=min(25,rows)
    page.wait_for_function("[...document.querySelectorAll('#lines .conference-logo')].every(i=>i.naturalWidth>0)")
    page.click('#nba')
    page.fill('#nbaMin','0')
    page.wait_for_selector('#nbaTable tbody tr')
    assert page.input_value('#nbaYear')==str(year)
    page.select_option('#nbaMode','teams')
    for conference in ('Eastern Conference','Western Conference'):
        page.select_option('#nbaTeam',conference)
        assert page.locator('#nbaTable .conference-logo').count()==lab(f"SELECT count(*) FROM nba_teams WHERE season=? AND team {'IN' if conference[0]=='E' else 'NOT IN'} {tuple(EAST)}",year)[0][0]
        page.wait_for_function("[...document.querySelectorAll('#nbaTable .conference-logo')].every(i=>i.naturalWidth>0)")
    club=with_a_game('nba','CHA')
    page.select_option('#nbaTeam',club)
    page.click('#nbaTable tbody button')
    page.click('#nbaCard [data-games]')
    page.wait_for_selector('#nbaGames tbody tr')
    latest=lab("SELECT max(game_date) FROM nba_game WHERE season=? AND team=?",year,club)[0][0]
    assert str(latest) in page.inner_text('#nbaGames')
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    assert not errors,errors
    browser.close()
with duckdb.connect(str(OUT/'lab.duckdb'),read_only=True) as db:
    for table in ('scouting','team_boxes','games','nba_players','nba_teams','nba_logs','players'):
        print(table,db.sql('select count(*) from '+table+f' where season={year}').fetchall())
        assert db.sql('select max(season) from '+table).fetchall()==[(year,)]
    assert db.sql('select max(season) from moves').fetchall()==[(release()['transferOrigin'],)]
