"""Offline release rehearsal: build both variants in scratch space, never publish."""
from contextlib import ExitStack, closing
import filecmp
import json
from pathlib import Path
import shutil
import tempfile
from unittest.mock import patch

from playwright.sync_api import sync_playwright
import duckdb
import current
import dev
import history
import research


COHORTS = ('moves', 'pairs', 'rates', 'recruiting', 'reconciliation')


def build(root, overlay):
    folder = root / ('overlay' if overlay else 'completed')
    folder.mkdir()
    with ExitStack() as ctx:
        ctx.enter_context(patch.object(research, 'OUT', folder))
        ctx.enter_context(patch.object(history, 'urlopen', side_effect=AssertionError('Missing raw cache')))
        ctx.enter_context(patch.object(current, 'DB', root / 'current.sqlite'))
        if overlay:
            raw = root / 'raw'
            shutil.copytree(current.RAW, raw)
            ctx.enter_context(patch.object(current, 'RAW', raw))
        else:
            ctx.enter_context(patch.object(current, 'PINS', root / 'no-overlay.json'))
        research.build(folder)
    return folder


def bulk_cutoff():
    logs = duckdb.read_parquet(str(current.RAW/'player_game_logs.parquet'))
    return str(logs.filter("season_type='regular-season' AND game_id LIKE '002%'").max('game_date').fetchall()[0][0])


def inspect(browser, folder, completed, active):
    release = json.loads((folder / 'release.json').read_text())
    assert release['completed'] == completed and release['active'] == active
    year = active or completed
    assert release['year'] == year and release['transferOrigin'] < completed
    assert release['contextThrough'] == (bulk_cutoff() if active else None)
    assert not active or release['contextThrough'] <= release['ratingsThrough'] <= release['nbaThrough']
    page = browser.new_page()
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto((folder / 'index.html').as_uri())
    page.wait_for_selector('#historyList')
    def check_label():
        text = page.inner_text('body').lower()
        assert ('in progress' in text) == bool(active), text[:280]
        if not active:
            assert not page.inner_text('#overlayCredit'), 'Stale provisional attribution on completed build'
        else:
            assert f'{active-1}–{active%100:02d}' in page.inner_text('#overlayCredit')
    check_label()
    page.click('#homePro')
    page.wait_for_selector('#rotation')
    check_label()
    page.click('#scout')
    page.wait_for_selector('#board')
    assert int(page.input_value('#season')) == year
    check_label()
    page.click('#nba')
    page.wait_for_selector('#nbaTable tbody tr')
    check_label()
    for mode in ('players', 'teams'):
        page.select_option('#nbaMode', mode)
        page.select_option('#nbaSet', 'Per 100 possessions')
        metrics = page.evaluate('nbaLab.csv()[1].map(row=>row.slice(3))')
        assert metrics and (all(v is None for row in metrics for v in row) if active
                            else any(v is not None for row in metrics for v in row)), mode
    assert not errors, errors
    page.close()
    print('Browser passed:', folder.name, year)


def verify(base, overlay):
    with closing(dev.readonly(dev.LOCAL)) as archive:
        completed = archive.execute('SELECT max(season) FROM college').fetchone()[0]
    for table in COHORTS:
        name = table + '.csv'
        assert filecmp.cmp(base/name, overlay/name, shallow=False), name
    assert filecmp.cmp(base/'bundle-recruits.js',overlay/'bundle-recruits.js',shallow=False)
    print('Identical completed cohorts:', ', '.join(COHORTS))
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        inspect(browser, base, completed, None)
        inspect(browser, overlay, completed, current.SEASON)
        browser.close()


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as temp:
        verify(build(Path(temp), False), build(Path(temp), True))
