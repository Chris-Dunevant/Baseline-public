"""HTTP phone-size player navigation, damaged cache, retry and fallback checks."""
from playwright.sync_api import sync_playwright, expect
import sys
from qa_review import lab, release

with sync_playwright() as pw:
    browser = pw.chromium.launch()
    for scenario in ('normal','fallback','retry'):
        page = browser.new_page(viewport={'width':402,'height':874}, is_mobile=True, has_touch=True)
        errors, requests = [], []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.on('request', lambda req: requests.append(req.url))
        if scenario == 'fallback':
            page.add_init_script('window.DecompressionStream=undefined')
        if scenario == 'retry':
            page.route('**/*careers*', lambda route: route.fulfill(status=200, body='incomplete'))
        page.goto(sys.argv[1])
        page.wait_for_selector('#historyList')
        if scenario != 'retry':
            page.tap('#homePro')
            page.wait_for_selector('#units')
            # A club may not have played yet. Once its lineups are published, they must show.
            if lab('SELECT count(*) FROM nba_lineup WHERE season=? AND team=?', release()['year'], page.input_value('#homeNBA'))[0][0]:
                page.wait_for_selector('#units .teamLine')
            kind = 'bin' if scenario == 'normal' else 'js'
            assert any(f'nba-{release()["year"]}.{kind}?' in u for u in requests), 'Wrong NBA season file'
        page.tap('#compare')
        if scenario == 'retry':
            expect(page.locator('#loadStatus button')).to_be_visible()
            assert not page.is_visible('#export')
            old=set(requests)
            page.unroute('**/*careers*')
            page.tap('#loadStatus button')
        page.wait_for_selector('#lines tbody tr',timeout=10000)
        expect(page.locator('#lines')).to_contain_text('Cooper Flagg')
        if scenario == 'normal':
            assert any('careers.bin?' in u for u in requests), 'No compressed player request'
        if scenario == 'retry':
            assert any('careers' in u and u not in old for u in requests), 'Retry reused a failed URL'
        assert not any('bundle-pro.' in u for u in requests)
        assert not page.locator('script[src*="careers"]').count()
        page.fill('#search','Zach Edey')
        page.locator('#hits button').first.tap()
        expect(page.locator('#lines')).to_contain_text('Zach Edey')
        assert not errors, errors
        print(scenario, page.evaluate('people.size'), 'players; comparison and search passed')
        page.close()
    browser.close()
