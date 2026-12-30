"""Playwright mobile regression checks against local data and current dashboard sources."""
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright

import dev
import dashboard_data
import os
import sys


def render(target):
    assets = Path(os.environ.get('REVIEW_BUILD', dev.LOCAL.parent / 'research'))
    snapshot = (assets / 'index.html').read_text(encoding='utf8')
    payload = snapshot.split('const data=', 1)[1].split('\n', 1)[0].rstrip(';')
    template = dashboard_data.template(dev.ROOT)
    template = template.replace('<title>', f'<base href="{assets.as_uri()}/"><title>')
    target.write_text(template.replace('@STAMP@', '2000-01-01').replace('@DATA@', payload), encoding='utf8')


def main():
    with TemporaryDirectory() as tmp, sync_playwright() as pw:
        target = Path(tmp) / 'index.html'
        render(target)
        browser = pw.chromium.launch()
        page = browser.new_page(is_mobile=True, has_touch=True, viewport={'width': 320, 'height': 740})
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.set_default_timeout(5000)
        page.goto(sys.argv[1] if len(sys.argv)>1 else target.as_uri())
        for width in (320, 360, 375, 390, 430, 560, 561, 601, 768, 1280):
            page.set_viewport_size({'width': width, 'height': 812})
            for index,view in enumerate(('compare','scout','recruiting','transfers','quality','nba')):
                opener = {'recruiting': '#paths', 'transfers': '#paths', 'quality': '#methods'}.get(view)
                if opener:
                    page.locator(opener).tap()
                page.locator('#'+view).tap()
                nba = index == 5
                if nba:
                    page.fill('#nbaMin','0')
                elif view=='scout':
                    page.fill('#minimum','1')
                page.wait_for_selector('#nbaTable tbody tr' if nba else '#lines tbody tr')
                summary = '#nbaRanks' if nba else '#summary'
                assert page.locator(summary).evaluate("""el =>
                    el.scrollWidth <= el.clientWidth && [...el.querySelectorAll('.stat, button')]
                        .every(row => row.scrollWidth <= row.clientWidth + 1)"""), (width, summary, index)
                table = page.locator('#nbaTable' if nba else '#lines')
                assert table.locator('tbody tr').count(), (width, index)
                assert table.evaluate("""el => {
                    const [first, ...rest] = el.querySelector('tbody tr').cells;
                    const available = el.clientWidth - first.offsetWidth;
                    el.scrollLeft = el.scrollWidth;
                    const end = rest.at(-1).getBoundingClientRect().right;
                    const pinned = first.getBoundingClientRect().left;
                    el.scrollLeft = 0;
                    return end <= innerWidth && pinned >= 0 &&
                        rest.every(c => c.offsetWidth <= available + 1);
                }"""), (width, index, 'columns obscured by sticky names')
                pager = page.locator('#nbaPages' if nba else '#pages')
                if pager.is_visible():
                    assert pager.evaluate("""el => {
                        const [prev, next] = el.querySelectorAll('button');
                        return prev.offsetTop === next.offsetTop;
                    }"""), (width, index, 'wrapped pagination')
                if width <= 560:
                    small = page.locator('nav button:visible, main button:visible, '
                                         '.filters select:visible, .filters input:not([type=checkbox]):visible').evaluate_all(
                        "els => els.filter(e => e.offsetHeight < 44).map(e => e.id || e.tagName)")
                    assert not small, (width, index, 'short tap targets', small[:8])
                    assert table.evaluate("el => el.querySelector('th').offsetHeight <= 80"), (width, index, 'stacked letters')
                    assert page.locator('.filters :is(input, select):visible').evaluate_all(
                        "els => els.every(e => parseFloat(getComputedStyle(e).fontSize) >= 16)"
                    ), (width, index, 'small input text risks focus zoom')
                    for a, b in [('#level', '#metric'), ('#games', '#reset'), ('#season', '#conf'),
                                 ('#nbaTeam', '#nbaSearch'), ('#nbaX', '#nbaY')]:
                        if page.locator(a).is_visible():
                            assert page.locator(a).bounding_box()['y'] == page.locator(b).bounding_box()['y'], (width, a, b)
                    if nba:
                        assert page.locator('#nbaReset').bounding_box()['y'] == page.locator('#nbaMin').bounding_box()['y']
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), (width, index)
                assert page.locator('nav').evaluate('e => e.scrollWidth <= e.clientWidth'), width
                if index in (1, 5):
                    table.locator('tbody button').first.tap()
                    dialog = page.locator('dialog[open]')
                    assert dialog.evaluate('e => e.scrollWidth <= e.clientWidth'), (width, index)
                    dialog.get_by_text('Close', exact=False).first.tap()
                    dialog.wait_for(state='hidden')
                if index == 1:
                    assert page.locator('#chart svg').evaluate("""svg => {
                        const left = svg.querySelector('rect').getBoundingClientRect().left;
                        return [...svg.querySelectorAll('text')].slice(0, 5).every(
                            t => t.getBoundingClientRect().right < left);
                    }"""), (width, 'scouting bars overlap ticks')
            if width <= 560:
                page.select_option('#nbaYear','2026')
                for mode in ('teams', 'lineups', 'players'):
                    page.select_option('#nbaMode', mode)
                    page.wait_for_selector('#nbaTable tbody tr')
                    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), (width, mode)
                    assert page.locator('#nbaRanks').evaluate('e => e.scrollWidth <= e.clientWidth'), (width, mode)
            print(f'{width}px: all tabs passed')
        assert not errors, errors
        browser.close()


if __name__ == '__main__':
    main()
