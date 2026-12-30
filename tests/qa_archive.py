import sys
from playwright.sync_api import sync_playwright
from research import OUT

with sync_playwright() as pw:
    browser=pw.chromium.launch()
    p=browser.new_page(viewport={'width':360,'height':800})
    errors=[]
    p.on('pageerror',lambda e: errors.append(str(e)))
    p.on('requestfailed',lambda r:errors.append(r.url))
    p.set_default_timeout(6500)
    p.goto(sys.argv[1] if len(sys.argv)>1 else (OUT/'index.html').as_uri())
    assert p.locator('#archive').is_visible(),'Missing season archive'
    p.click('#archive')
    assert p.locator('#archiveYear option').count()==78
    p.select_option('#archiveYear','1950')
    p.fill('#archiveFind','North Carolina')
    p.wait_for_function("document.querySelector('#lines').innerText.includes('Southern')")
    assert '17' in p.inner_text('#lines')
    p.select_option('#archiveMode','games')
    p.wait_for_selector('#lines tbody tr')
    assert '1949-' in p.inner_text('#lines') or '1950-' in p.inner_text('#lines')
    p.fill('#archiveFind','')
    p.select_option('#archiveMode','leaders')
    p.fill('#archiveFind','Paul Arizin')
    assert '735' in p.inner_text('#lines')
    p.select_option('#archiveMode','players')
    assert 'Paul Arizin' in p.inner_text('#lines')
    p.fill('#archiveFind','Nearman')
    assert '383' in p.inner_text('#lines')
    p.fill('#archiveFind','')
    p.select_option('#archiveMode','teams')
    for y in range(1950,2028):
        p.select_option('#archiveYear',str(y))
        p.wait_for_function("y=>document.querySelector('#lines tbody tr td')?.textContent===y",arg=f'{y-1}–{y%100:02}')
        assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
    p.click('#nba')
    p.select_option('#nbaYear','1950')
    p.fill('#nbaSearch','Mikan')
    assert 'MNL' in p.inner_text('#nbaTable') and '27.43' in p.inner_text('#nbaTable')
    p.click('#nbaTable tbody button')
    p.click('#nbaCard [data-games]')
    p.wait_for_selector('#nbaGames tbody tr')
    assert 'null/' not in p.inner_text('#nbaGames')
    p.keyboard.press('Escape')
    p.select_option('#nbaMode','teams')
    assert p.locator('#nbaTable tbody tr').count()==17
    p.select_option('#nbaYear','1996')
    p.select_option('#nbaTeam','CHI')
    assert 'Bulls' in p.inner_text('#nbaTable')
    assert not errors,errors
    print('Historical standings, scores, leaders, UNC, all seasons, 1950 NBA logs and 1996 Bulls passed')
    browser.close()
