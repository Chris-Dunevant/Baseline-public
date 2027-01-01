"""Verify mobile startup and recovery using a staged or deployed HTTP URL."""
import sys
from playwright.sync_api import sync_playwright, expect

with sync_playwright() as pw:
    browser = pw.chromium.launch()
    page = browser.new_page(viewport={'width':402,'height':874}, is_mobile=True, has_touch=True)
    errors=[]
    page.on('pageerror', lambda err: errors.append(str(err)))
    held=[]
    page.route('**/program-*.js*', lambda route: held.append(route), times=1)
    page.goto(sys.argv[1], wait_until='domcontentloaded')
    expect(page.locator('#startup')).to_be_visible(timeout=3000)
    expect(page.locator('#startup')).to_contain_text('SECOND BREAK')
    expect(page.locator('main')).to_be_hidden()
    expect(page.locator('nav')).to_be_hidden()
    assert held
    held[0].abort()
    expect(page.locator('#startupRetry')).to_be_visible()
    page.locator('#startupRetry').tap()
    expect(page.locator('#historyList')).to_be_visible()
    expect(page.locator('#startup')).to_be_hidden()
    expect(page.locator('nav button:visible')).to_have_count(6)
    expect(page.locator('#export')).to_be_hidden()
    assert not errors,errors
    print('402px: startup, hidden shell, interrupted team file, retry and six tabs passed')
    browser.close()
