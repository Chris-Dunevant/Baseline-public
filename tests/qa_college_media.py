import dev,duckdb,os
from playwright.sync_api import sync_playwright
from pathlib import Path
import sys

folder=dev.LOCAL.parent/'research'
url=sys.argv[1] if len(sys.argv)>1 else (folder/'index.html').as_uri()
with duckdb.connect(str(folder/'lab.duckdb'),read_only=True) as lab:
    players=lab.sql('SELECT count(*),count(logo),count(distinct school) FROM college_media WHERE season<=2026').fetchall()[0]
    scouts=lab.sql('SELECT count(*),count(path),count(distinct (season,team_id)) FROM scouting LEFT JOIN college_logos USING(season,team_id) WHERE gp>=10 AND season<=2026').fetchall()[0]
    print('College rows, covered, schools:',players,'Scouting rows, covered, team-seasons:',scouts)
    print('Scout logo coverage:',lab.sql((dev.ROOT/'sql/college_scout_coverage.sql').read_text(encoding='utf8')).fetchall())
    assert players==(90739,90739,370)
    assert scouts[0]==86289 and scouts[1]>86000
    print('Unmatched on board:',lab.sql('SELECT s.school,s.season,count(*) FROM scouting s ANTI JOIN college_logos USING(season,team_id) WHERE gp>=10 GROUP BY ALL ORDER BY 1,2').fetchall())
with sync_playwright() as pw:
    browser=pw.chromium.launch()
    page=browser.new_page()
    page.set_default_timeout(5000)
    errors=[]
    page.on('pageerror',lambda error:errors.append(str(error)))
    page.goto(url)
    page.click('#compare')
    page.select_option('#level','College')
    page.wait_for_function('document.querySelectorAll("#lines .club").length===2')  # Duke and Georgia
    page.wait_for_function('[...document.querySelectorAll("#lines .club")].every(img=>img.naturalWidth>0)')
    duke=page.locator('#lines tr').filter(has_text='Duke').locator('img').get_attribute('src')
    page.click('#scout')
    page.select_option('#season','2025')
    page.fill('#find','Cooper Flagg')
    page.locator('#lines tbody tr').filter(has_text='Duke').wait_for()
    assert page.locator('#lines .club').get_attribute('src')==duke
    page.click('#lines tbody button')
    assert page.locator('#school .club').get_attribute('src')==duke
    page.keyboard.press('Escape')
    page.fill('#find','')
    page.select_option('#season','2026')
    page.wait_for_function('$("season").value==="2026"&&data.scout[0][SC.season]===2026&&document.querySelectorAll("#lines .club").length>=25')
    page.wait_for_function('[...document.querySelectorAll("#lines .club")].every(img=>img.naturalWidth>0)')
    print('First page: ',page.locator('#lines .club').count(),'logos')
    assert page.locator('#lines .club').count()>=25
    page.screenshot(path=str(Path(os.environ['TMPDIR'])/'college-scout.png'))
    page.set_viewport_size({'width':390,'height':844})
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    assert not errors,errors
    browser.close()
print('Season logos match in player comparisons, scouting and player detail')
