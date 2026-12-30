"""Bounded loopback browser smoke test. No external URLs or live server allowed."""
import asyncio
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from math import ceil
from threading import Thread
from time import perf_counter

from playwright.async_api import async_playwright
import dev
from publish_nba import ASSET


class PreviewServer(ThreadingHTTPServer):
    # Local test fixture only: allow a burst of six connections per browser.
    request_queue_size = 128


class Preview(SimpleHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def do_GET(self):
        name=self.path.split('?',1)[0].removeprefix('/') or 'index.html'
        if not ASSET.fullmatch(name) or (dev.LOCAL.parent/'team-review'/name).is_symlink():
            self.send_error(404)
            return
        super().do_GET()


async def batch(browser,url,count):
    pages=await asyncio.gather(*(browser.new_page(viewport={'width':390,'height':844}) for _ in range(count)))
    async def journey(p):
        p.set_default_timeout(30000)
        errors=[]
        p.on('pageerror',lambda err:errors.append(str(err)))
        start=perf_counter()
        await p.goto(url,wait_until='domcontentloaded')
        await p.wait_for_selector('#historyList')
        home=perf_counter()
        size=await p.evaluate('''performance.getEntriesByType('navigation')[0].encodedBodySize+
            performance.getEntriesByType('resource').filter(e=>e.initiatorType==='script').reduce((s,e)=>s+e.encodedBodySize,0)''')
        await p.select_option('#homeCollege','150')
        await p.wait_for_selector('#form a[href*="college:150"]')
        await p.select_option('#homeCollege','153')
        await p.wait_for_selector('#form a[href*="college:153"]')
        warm=perf_counter()
        await p.select_option('#homeCollege','150')
        await p.wait_for_selector('#form a[href*="college:150"]')
        switched=perf_counter()
        await p.click('#compare')
        await p.wait_for_selector('#lines tbody tr')
        players=perf_counter()
        await p.click('#nba')
        await p.wait_for_selector('#nbaTable tbody tr')
        end=perf_counter()
        # Drain late portraits before closing contexts, outside the interactive timing.
        await p.wait_for_load_state('networkidle')
        await p.evaluate('Promise.all([...document.images].map(i=>i.decode().catch(()=>null)))')
        if errors:
            raise AssertionError(errors)
        return home-start,switched-warm,players-switched,end-players,size
    results=await asyncio.gather(*(journey(p) for p in pages),return_exceptions=True)
    await asyncio.gather(*(p.close() for p in pages))
    good=[r for r in results if isinstance(r,tuple)]
    print(f'{len(good)}/{count} completed',end=' ')
    if good:
        values=[sorted(col)[ceil(.95*len(good))-1] for col in zip(*good)]
        print('p95 seconds: Home %.3f, warm switch %.3f, Players %.3f, Lab %.3f; Home non-media bytes %d'%tuple(values),flush=True)
    if len(good)!=count:
        raise RuntimeError(str(next(r for r in results if isinstance(r,Exception)))[:400])


async def main():
    folder=dev.LOCAL.parent/'team-review'
    if not (folder/'index.html').exists():
        raise FileNotFoundError('Build private team preview first')
    with PreviewServer(('127.0.0.1',0),partial(Preview,directory=str(folder))) as server:
        Thread(target=server.serve_forever,daemon=True).start()
        try:
            async with async_playwright() as pw:
                browser=await pw.chromium.launch()
                for count in (1,5,10,20):
                    await batch(browser,f'http://127.0.0.1:{server.server_port}/',count)
                await browser.close()
        finally:
            server.shutdown()


if __name__=='__main__':
    asyncio.run(main())
