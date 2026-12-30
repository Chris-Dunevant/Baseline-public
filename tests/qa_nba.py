"""Smoke test the generated lab locally or against a static deployment."""
import sys
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
import dev

url = sys.argv[1] if len(sys.argv)>1 else (dev.LOCAL.parent/'research/index.html').as_uri()
with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={'width':1440,'height':940})
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.on('requestfailed',lambda r:errors.append(r.url))
    page.goto(url)
    page.set_default_timeout(5000)
    assert page.locator('#nba').count(), 'No NBA lab'
    page.click('#nba')
    # Full-season shooting, tracking and participation fixtures.
    page.select_option('#nbaYear','2026')
    page.wait_for_selector('#nbaTable tbody tr')
    output = Path(tempfile.gettempdir())/'nba-qa'
    output.mkdir(exist_ok=True)
    page.wait_for_function('[...document.querySelectorAll("#nbaLab img")].every(el=>el.naturalWidth>0)')
    page.screenshot(path=str(output/'lab.png'))
    print('Screenshots:', output)
    assert page.locator('#nbaTable img.portrait').count()>10
    assert page.locator('#nbaTable img.club').count()==25
    assert page.locator('#nbaChart circle').count()>100
    assert page.locator('#nbaTable tbody tr').count()==25
    page.fill('#nbaSearch','Jokic')
    assert 'Jokić' in page.inner_text('#nbaTable')
    page.click('#nbaTable tbody button')
    assert 'Denver' in page.inner_text('#nbaCard') or 'DEN' in page.inner_text('#nbaCard')
    page.locator('#nbaCard [data-games]').click()
    page.wait_for_selector('#nbaGames tbody tr')
    assert 'Corner 3' in page.inner_text('#nbaCard')
    page.locator('#nbaGames select').nth(0).select_option('5')
    page.locator('#nbaGames select').nth(2).select_option(index=1)
    assert 'Without' in page.inner_text('#nbaGames')
    assert page.locator('#nbaGames table').last.locator('tbody tr').count()==5
    page.get_by_role('button',name='Compare season +').click()
    assert 'Jokić' in page.inner_text('#nbaPins')
    page.select_option('#nbaShow','pct')
    assert 'Percentile' in page.inner_text('#nbaCaption')
    page.select_option('#nbaSet','Tracking')
    assert 'TOUCHES' in page.inner_text('#nbaTable').upper()
    page.select_option('#nbaShow','values')
    page.click('#nbaPins button')
    page.select_option('#nbaMode','teams')
    page.select_option('#nbaYear','2026')
    page.select_option('#nbaTeam','BOS')
    assert 'Celtics' in page.inner_text('#nbaTable')
    page.click('#nbaTable tbody button')
    page.click('#nbaCard [data-games]')
    page.wait_for_selector('#nbaGames tbody tr')
    assert page.locator('#nbaGames table').last.locator('tbody tr').count()==82
    page.keyboard.press('Escape')
    page.select_option('#nbaMode','lineups')
    page.wait_for_selector('#nbaTable tbody tr')
    page.select_option('#nbaTeam','DEN')
    page.select_option('#nbaWith','203999')
    assert 'Jokić' in page.inner_text('#nbaTable')
    page.select_option('#nbaMode','players')
    page.select_option('#nbaYear','1997')
    page.fill('#nbaSearch','Michael Jordan')
    assert 'CHI' in page.inner_text('#nbaTable')
    with page.expect_download() as dl:
        page.click('#export')
    assert 'Jordan' in dl.value.path().read_text(encoding='utf-8-sig')
    page.click('#nbaTable tbody button')
    page.click('#nbaCard [data-games]')
    page.wait_for_selector('#nbaGames tbody tr')
    assert 'logged points' in page.inner_text('#nbaGames')
    page.keyboard.press('Escape')
    page.set_viewport_size({'width':390,'height':844})
    page.evaluate('scrollTo(0,0)')
    page.wait_for_timeout(150)
    page.screenshot(path=str(output/'mobile.png'))
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    assert page.evaluate('document.querySelector("nav").scrollWidth<=document.querySelector("nav").clientWidth')
    assert len(set(page.locator('#nbaChart text').all_text_contents()[:5]))==5
    page.click('#compare')
    page.wait_for_selector('#lines tbody tr')
    assert 'Cooper Flagg' in page.inner_text('#lines')
    assert not errors, errors
    browser.close()
    print('NBA search, chart, detail, logs, team and lineup filters, CSV, mobile and return navigation passed')
