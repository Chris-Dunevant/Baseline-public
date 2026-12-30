"""Download a candidate snapshot of the current season for review.

Run: .venv/bin/python -B current_feed.py YYYY-MM-DD
Uses the network. `morning_update.py` runs it daily. Writes a new folder beside the
reviewed inputs and never changes them, `current.json` or the dashboard.
"""
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time
from urllib.request import urlopen
from zoneinfo import ZoneInfo

import duckdb

import current

API = 'https://site.api.espn.com/apis/site/v2/sports/basketball/'
LIMITS = {'cbb': '&limit=500&groups=50', 'nba': '&limit=100'}
GAMES = {'cbb': 'mbb-team_box.parquet', 'nba': 'player_game_logs.parquet'}


def fetch(url):
    for wait in (2, 10, None):
        try:
            with urlopen(url, timeout=60) as response:
                body = response.read()
            time.sleep(.2)
            return body
        except OSError:
            if wait is None:
                raise
            time.sleep(wait)


def scoreboard(league, day):
    return f'{API}{current.FEEDS[league]}/scoreboard?dates={day.replace("-", "")}{LIMITS[league]}'


def game_day(now=None):
    """The US game day still in progress. It ends at 3 a.m. Eastern, when the nightly job runs.

    A later game is reported as unfinished, which holds the update until the next night."""
    return ((now or datetime.now(timezone.utc)).astimezone(ZoneInfo('America/New_York'))-timedelta(hours=3)).date()


def collect(target, through, get=fetch, now=None):
    """Save the bulk files and every later day through `through`. Return review notes."""
    today = game_day(now)
    if date.fromisoformat(through) >= today:
        raise ValueError('Choose a finished game day before '+today.isoformat())
    if target.exists():
        raise FileExistsError(target)
    reviewed = json.loads(current.PINS.read_text())
    pins, notes = {}, []
    with TemporaryDirectory(dir=target.parent) as scratch:
        folder = Path(scratch)/'snapshot'
        folder.mkdir()

        def save(name, url):
            body = get(url)
            (folder/name).write_bytes(body)
            pins[name] = [url, hashlib.sha256(body).hexdigest()]
            return body

        for name, (url, _) in reviewed.items():
            if name.endswith('.parquet'):
                save(name, url)
        for league, file in GAMES.items():
            with duckdb.connect() as db:
                rows = db.read_parquet(str(folder/file))
                if league == 'nba':
                    rows = current.regular_games(rows, 'player_game_logs')
                rows.create_view('bulk_games')
                end, logged = db.execute('''SELECT game_date::VARCHAR,count(DISTINCT game_id) FROM bulk_games
                    GROUP BY 1 ORDER BY 1 DESC LIMIT 1''').fetchone()
            # The bulk file can be published before its last evening is over.
            events = json.loads(get(scoreboard(league, end)))['events']
            finals = sum(e['status']['type']['name'] == 'STATUS_FINAL' and current.in_scope(league, e) for e in events)
            if finals > logged:
                notes.append(f'Bulk feed has {logged} of {finals} {league.upper()} finals on {end}')
            day = date.fromisoformat(end)
            while (day := day+timedelta(1)) <= date.fromisoformat(through):
                stamp = day.isoformat()
                name = f'{league}-{stamp.replace("-", "")}.json'
                for event in json.loads(save(name, scoreboard(league, stamp)))['events']:
                    if not current.in_scope(league, event):
                        continue
                    state = event['status']['type']
                    if state['name'] == 'STATUS_FINAL':
                        save(f'{league}-{event["id"]}.json', f'{API}{current.FEEDS[league]}/summary?event={event["id"]}')
                    elif state['state'] != 'post':
                        notes.append(f'Unfinished {league.upper()} game on {stamp}: {event["id"]} {event["name"]}')
        (folder/'current.json').write_text(json.dumps(pins, indent=2, sort_keys=True)+'\n')
        folder.rename(target)
    return notes


if __name__ == '__main__':
    through = date.fromisoformat(sys.argv[1]).isoformat()
    target = current.RAW.with_name(f'{current.SEASON}-through-{through}')
    for note in collect(target, through):
        print('Review:', note)
    print(target)
