"""Check the private Denver / Duke design review, without a web server."""
from playwright.sync_api import sync_playwright
import dev

with sync_playwright() as pw:
    browser = pw.chromium.launch()
    page = browser.new_page()
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto((dev.LOCAL.parent/'team-review/designs.html').as_uri())
    assert page.locator('#layouts button').count() == 8
    for width in (390,402,1280):
        page.set_viewport_size({'width':width,'height':840})
        for team,margin in [('Denver','-0.2'),('Duke','+11.6')]:
            page.select_option('#club',team)
            for i in range(8):
                page.locator('#layouts button').nth(i).click()
                assert team in page.inner_text('h1') and margin in page.inner_text('main')
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'), (team,i,width)
                assert page.locator('main a').get_attribute('href').startswith('index.html#team=')
    assert not errors,errors
    print('Eight designs × Denver/Duke × 390/402/1280 passed')
    browser.close()
