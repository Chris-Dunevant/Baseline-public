"""Measure incremental loopback payloads: .venv/bin/python -B qa_route_budget.py /absolute/build

Warm = already visited in this tab (application cache). Playwright request
routing disables Chromium's HTTP cache. Timings stop at visible content;
body counts include subsequent requests through a quiet half-second.
"""
import argparse
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
from pathlib import Path
from threading import Thread
from time import perf_counter

from playwright.sync_api import sync_playwright
from publish_nba import files

HOME_LIMIT = 2_000_000


@contextmanager
def preview(build, bodies):
    # No directory serving, redirects, HEAD fallback or private manifest access.
    manifest = json.loads((build / 'asset-checks.json').read_text())
    assets = {p.name: p for p in files(build) if p.name in manifest['assets']}
    if 'index.html' not in assets:
        raise ValueError('Missing allowlisted index.html')

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            name = self.path.partition('?')[0].removeprefix('/') or 'index.html'
            path = assets.get(name)
            if not path or path.is_symlink():
                self.send_error(404)
                return
            body = path.read_bytes()
            bodies.append((name, len(body)))
            self.send_response(200)
            self.send_header('Content-Type', mimetypes.guess_type(name)[0] or 'application/octet-stream')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Content-Security-Policy', "connect-src 'self' blob: data:")
            self.end_headers()
            self.wfile.write(body)

    with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f'http://127.0.0.1:{server.server_port}/', manifest['built']
        finally:
            server.shutdown()
            thread.join()


def journey(page, url, bodies, nba=False):
    errors = []
    routes = {}

    def local_only(route):
        if route.request.url.startswith(url):
            route.continue_()
        else:
            errors.append('Blocked external request: ' + route.request.url)
            route.abort()

    page.context.route('**/*', local_only)
    pending = set()
    page.on('request', pending.add)
    page.on('requestfinished', pending.discard)
    page.on('requestfailed', pending.discard)
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.on('requestfailed', lambda request: errors.append(f'{request.url}: {request.failure}'))
    page.on('response', lambda r: errors.append(f'{r.status}: {r.url}') if not r.ok else None)

    def measure(key, action, ready):
        offset = len(bodies)
        start = perf_counter()
        action()
        page.wait_for_selector(ready, state='visible')
        elapsed = perf_counter() - start
        # The document's networkidle event may already have fired on Home.
        # Drain delayed portraits separately after each in-page transition.
        deadline = perf_counter() + 30
        while not errors:
            count = len(bodies)
            page.wait_for_timeout(500)
            if not pending and count == len(bodies):
                break
            if perf_counter() > deadline:
                raise TimeoutError(f'{key} did not settle')
        if errors:
            raise RuntimeError(errors)
        batch = bodies[offset:]
        data = [(name, size) for name, size in batch if not name.startswith('art-')]
        total = sum(size for _, size in batch)
        non_media = sum(size for _, size in data)
        routes[key] = dict(usable_ms=round(elapsed * 1000, 1), requests=len(batch),
                           body_bytes=total, non_media_bytes=non_media,
                           media_bytes=total - non_media, non_media_files=data)

    def team(key, program):
        # Choosing a team clears the last page at once, so this form is the new team's, with or without a game.
        measure(key, lambda: page.select_option('#homeCollege', program), '#form')

    if nba:
        measure('nba_home', lambda: page.goto(url + '#team=nba:DEN', wait_until='domcontentloaded'),
                '#units')
        return routes
    measure('home', lambda: page.goto(url, wait_until='domcontentloaded'),
            '#form')
    team('first_switch', '150')
    team('return_home', '153')
    team('warm_switch', '150')
    measure('players', lambda: page.click('#compare'), '#lines tbody tr td')
    def open_lab():
        page.click('#nba')
        page.fill('#nbaMin', '0')

    measure('nba_lab', open_lab, '#nbaTable tbody tr td')
    return routes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', type=Path)
    build = parser.parse_args().build
    if not build.is_absolute() or not build.is_dir() or build.is_symlink():
        parser.error('Expected an absolute private build directory, not a symlink')
    bodies = []
    with preview(build, bodies) as (url, built), sync_playwright() as pw:
        browser = pw.chromium.launch(args=['--no-proxy-server'])
        try:
            routes = {}
            for nba in (False, True):
                page = browser.new_page(viewport={'width': 390, 'height': 844}, service_workers='block')
                routes |= journey(page, url, bodies, nba)
                page.close()
        finally:
            browser.close()
    passed = all(routes[k]['non_media_bytes'] < HOME_LIMIT for k in ('home', 'nba_home'))
    print(json.dumps(dict(built=built, home_limit_exclusive=HOME_LIMIT, passed=passed, routes=routes)))
    return 0 if passed else 1


if __name__ == '__main__':
    raise SystemExit(main())
