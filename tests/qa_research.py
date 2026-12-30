"""Integration check after refresh. Requires Playwright and Edge."""
import dev
from playwright.sync_api import sync_playwright

folder = dev.LOCAL.parent / 'research'
assert (folder / 'index.html').is_file(), 'missing dashboard'
with sync_playwright() as p:
    import os
    browser = p.chromium.launch(channel='msedge' if os.name=='nt' else None)
    page = browser.new_page()
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.goto((folder / 'index.html').as_uri())
    page.click('#compare')
    page.wait_for_selector('#chart svg')
    assert page.locator('#chart svg').count(), 'Missing trend chart'
    page.fill('#search', 'Zach Edey')
    page.locator('#hits button').first.click()
    assert 'Zach Edey' in page.inner_text('#lines') and 'Cooper Flagg' in page.inner_text('#lines')
    page.select_option('#metric', 'rpg')
    page.select_option('#level', 'NBA')
    assert 'Duke' not in page.inner_text('#lines')
    page.fill('#search', 'xyznonamexyz')
    assert 'No matches' in page.inner_text('#hits')
    page.set_viewport_size({'width':390,'height':844})
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    page.screenshot(path=str(folder/'mobile.png'))
    page.set_viewport_size({'width':1280,'height':900})
    page.reload()
    page.screenshot(path=str(folder/'desktop.png'))
    page.click('#paths')
    page.select_option('#provider','247Sports')
    page.select_option('#year','2019')
    assert '2019' in page.inner_text('#lines')
    page.click('#transfers')
    assert '2025' in page.inner_text('#lines')
    page.click('#scout')
    page.select_option('#season','2025')
    page.fill('#find','Cooper Flagg')
    assert 'Duke' in page.inner_text('#lines')
    page.locator('#lines tbody button').first.click()
    assert page.locator('dialog[open]').count()
    page.keyboard.press('Escape')
    page.fill('#find','')
    page.click('#next')
    assert page.inner_text('#page').startswith('2 /')
    page.locator('#lines th button').nth(5).click()
    assert page.inner_text('#page').startswith('1 /')
    page.check('#surge')
    page.screenshot(path=str(folder/'scout.png'))
    with page.expect_download() as download:
        page.click('#export')
    assert download.value.suggested_filename.endswith('.csv')
    page.click('#methods')
    page.click('#quality')
    assert '2021' in page.inner_text('#lines')
    print(page.inner_text('body')[:500],errors)
    assert not errors
    browser.close()
