"""Report cold resource bytes and warm filter latency; compare on the same machine."""
from pathlib import Path
from statistics import median
from playwright.sync_api import sync_playwright
import sys
from research import OUT


def benchmark(page, url):
    page.goto(url)
    page.wait_for_selector('#historyList')
    page.click('#homePro')
    page.select_option('#homeNBA', 'DEN')
    page.wait_for_selector('#rotation[data-team=DEN]')
    print('Denver initial rows:', page.locator('#units .teamLine').count())
    page.click('#compare')
    page.wait_for_selector('#lines tbody tr')
    assets = page.evaluate('Array.from(document.scripts,s=>s.src.split("/").pop()).filter(n=>n.startsWith("bundle-"))')
    assert 'bundle-careers.js' in assets
    from urllib.parse import unquote, urlsplit
    root = Path(unquote(urlsplit(url).path)).parent
    print('Players scripts:', assets, 'bytes:', sum((root/name).stat().st_size for name in assets))
    page.click('#nba')
    page.fill('#nbaMin','0')
    page.wait_for_selector('#nbaTable tbody tr')
    page.select_option('#nbaYear','2026')
    page.select_option('#nbaMode','lineups')
    page.wait_for_selector('#nbaTable tbody tr')
    # Include DOM work and forced layout, exclude network and Python round trips.
    times = page.evaluate("""async () => {
      const search=document.querySelector('#nbaSearch'), values=[];
      for(let i=0;i<24;i++){
        const start=performance.now();
        search.value=i%2?'jokic':'curry';
        search.dispatchEvent(new Event('input'));
        await Promise.resolve();
        const row=document.querySelector('#nbaTable tbody tr');
        if(!row?.offsetWidth)throw Error('Filter returned no visible lineup');
        values.push(performance.now()-start);
      }
      return values.slice(4);
    }""")
    print('Warm lineup filter median ms:', round(median(times),2), 'samples:',len(times))
    print('Remaining lineups:',page.inner_text('#nbaCount'))


if __name__ == '__main__':
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        benchmark(b.new_page(viewport={'width':390,'height':844}),
                  Path(sys.argv[1]).resolve().as_uri() if len(sys.argv)>1 else (OUT/'index.html').as_uri())
        b.close()
