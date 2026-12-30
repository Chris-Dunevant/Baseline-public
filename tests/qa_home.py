"""Verify the team homepage against a real research build or deployed URL."""
import sys
from playwright.sync_api import sync_playwright
from qa_review import OUT, lab, payload, release

year=release()['year']

with sync_playwright() as pw:
    browser=pw.chromium.launch()
    page=browser.new_page(viewport={'width':390,'height':844})
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.on('requestfailed',lambda r:errors.append(r.url))
    page.set_default_timeout(7000)
    page.goto(sys.argv[1] if len(sys.argv)>1 else (OUT/'index.html').as_uri())
    assert page.locator('#teamHome').is_visible(), 'Team home must open first'
    page.wait_for_selector('#historyList')
    assert page.input_value('#homeCollege')=='153'
    assert page.locator('#homeCollege option').count()==lab('SELECT count(*) FROM registry WHERE season=? AND conference IS NOT NULL',year)[0][0]
    assert 'North Carolina Tar Heels' in page.inner_text('h1')
    assert page.evaluate('(([gp,w])=>`${w}–${gp-w}`)(data.home.peers[153])') in page.inner_text('#teamHome')
    page.fill('#historyDate','2026-12-22')
    history=page.inner_text('#historyList')
    assert 'East Carolina' in history and '99–51' in history and '2025' in history
    page.fill('#historyDate','2026-07-01')
    assert 'No games' in page.inner_text('#historyList')
    assert 'Coby White' in page.text_content('#alumni')
    assert 'Louisville' in page.text_content('#departures')
    page.select_option('#homeCollege','150')
    page.wait_for_function("document.querySelector('h1').textContent.includes('Duke Blue Devils') && document.querySelector('#alumni')?.textContent.includes('Cooper Flagg')")
    page.locator('#alumni button').first.click()
    page.wait_for_selector('#lines tbody tr')
    assert page.is_visible('#lines')
    page.click('#home')
    assert page.input_value('#homeCollege')=='150'
    page.click('#homePro')
    assert page.locator('#homeNBA option').count()==30
    page.select_option('#homeNBA','DEN')
    page.wait_for_selector('#units')
    groups=payload(f'nba-{year}.js')['groups']
    roster={}
    for club,pid in lab('SELECT DISTINCT team,nba_id FROM nba_logs WHERE season=?',year):
        roster.setdefault(club,set()).add(pid)
    def units(code):
        return sorted((g for g in groups if g[0]==code and g[2]==5 and g[5]>0 and g[8] is not None),key=lambda g:-g[4])
    top=units('DEN')[0]
    assert f'{top[5]} poss.' in page.inner_text('#units')
    assert f'{abs(top[8]):.1f}' in page.inner_text('#units')
    for width in (320,375,768,1440):
        page.set_viewport_size({'width':width,'height':840})
        for mode in ('#homeSchool','#homePro'):
            page.click(mode)
            page.wait_for_selector('#rotation' if mode=='#homePro' else '#historyList')
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'), (width,mode)
    for code in page.locator('#homeNBA option').evaluate_all('els=>els.map(el=>el.value)'):
        page.select_option('#homeNBA',code)
        page.wait_for_function("code=>document.querySelector('#rotation')?.dataset.team===code",arg=code)
        listed=units(code)
        assert page.locator('#units .teamLine').count()==min(4,len(listed)),code
        total=sum(g[5] for g in listed)
        eligible=sum(100<=sum(g[5] for g in listed if f'-{pid}-' in g[1])<=total-100 for pid in roster[code])
        assert page.locator('#rotation .teamLine').count()==min(6,eligible),code
        if not eligible:
            assert 'Not enough shared possessions to compare.' in page.inner_text('#rotation')
    page.reload()
    assert page.input_value('#homeNBA')==code and page.input_value('#homeCollege')=='150'
    page.click('#homeSchool')
    page.wait_for_selector('#historyList')
    assert not errors,errors
    print('Home: UNC, archive, alumni, transfers, Duke, 30 NBA teams, responsive layout and saved choices passed')
    browser.close()
