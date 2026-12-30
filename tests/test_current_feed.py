"""Replay the pinned responses through the collector. No network access."""
from datetime import datetime, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import current

NOW = datetime(2026, 12, 23, 15, tzinfo=timezone.utc)


# Kept after promotion: its two bulk feeds stop a day before its scoreboards.
SNAPSHOT = current.RAW.with_name('2027-through-2026-12-21')


@unittest.skipUnless((SNAPSHOT/'current.json').is_file(), 'No archived December 21 snapshot')
class Collector(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.target = Path(temp.name)/'candidate'
        self.pins = json.loads((SNAPSHOT/'current.json').read_text())
        self.saved = {url: SNAPSHOT/name for name, (url, _) in self.pins.items()}
        self.requests = []

    def get(self, url):
        self.requests.append(url)
        if url in self.saved:
            return self.saved[url].read_bytes()
        # Finals on the last bulk day: ten NBA games are in the pinned logs.
        self.assertIn('dates=20261220', url)
        n = 10 if '/nba/' in url else 0
        return json.dumps({'events': [{'id': str(i), 'season': {'year': 2027, 'type': 2}, 'competitions': [{'notes': []}], 'name': 'A at B', 'status': {'type': {'name': 'STATUS_FINAL', 'state': 'post'}}} for i in range(n)]}).encode()

    def test_replay_rebuilds_the_reviewed_manifest(self):
        import current_feed
        warnings = current_feed.collect(self.target, '2026-12-21', self.get, NOW)
        made = json.loads((self.target/'current.json').read_text())
        self.assertEqual(sorted(map(tuple, made.values())), sorted(map(tuple, self.pins.values())))
        self.assertEqual({k for k in made if k not in self.pins}, {'cbb-20261221.json', 'nba-20261221.json'})
        self.assertEqual({p.name for p in self.target.iterdir()}, {*made, 'current.json'})
        # Two NBA and three college games were still being played when the day was captured.
        self.assertEqual(sum('Unfinished' in w for w in warnings), 5)
        with patch.object(current, 'RAW', self.target), patch.object(current, 'PINS', self.target/'current.json'):
            for league in current.FEEDS:
                self.assertEqual([d for d, _ in current.boards(league)], ['2026-12-21'])
                self.assertTrue(list(current.finals(league)))

    def test_incomplete_last_bulk_day_is_reported(self):
        import current_feed
        def get(url):
            body = self.get(url)
            if '/nba/scoreboard?dates=20261220' in url:
                board = json.loads(body)
                board['events'].append({**board['events'][0], 'id': 'late'})
                return json.dumps(board).encode()
            return body
        warnings = current_feed.collect(self.target, '2026-12-21', get, NOW)
        self.assertTrue(any('10 of 11 NBA finals' in w for w in warnings), warnings)

    def test_playoff_bulk_and_boards_do_not_change_regular_coverage(self):
        import current_feed
        import duckdb
        logs = self.target.parent/'mixed.parquet'
        with duckdb.connect() as lab:
            lab.sql(f"""SELECT * FROM '{SNAPSHOT}/player_game_logs.parquet' UNION ALL
                (SELECT * REPLACE ('0042600101' AS game_id, 'playoffs' AS season_type, '2026-12-21' AS game_date)
                 FROM '{SNAPSHOT}/player_game_logs.parquet' LIMIT 1)""").write_parquet(str(logs))
        def get(url):
            if url == self.pins['player_game_logs.parquet'][0]:
                return logs.read_bytes()
            body = self.get(url)
            if '/nba/scoreboard' in url:
                events = json.loads(body)['events']
                if '20261220' in url:
                    events.append({**events[0], 'id': 'extra', 'season': dict(type=3, year=2027)})
                else:
                    for event in events:
                        event['season']['type'] = 3
                return json.dumps(dict(events=events)).encode()
            return body
        warnings = current_feed.collect(self.target, '2026-12-21', get, NOW)
        self.assertTrue((self.target/'nba-20261221.json').is_file())
        self.assertFalse(any('NBA' in w for w in warnings), warnings)
        self.assertFalse(any('/nba/summary' in url for url in self.requests))

    def test_failure_leaves_nothing_behind(self):
        import current_feed
        def get(url):
            if 'summary' in url:
                raise OSError('interrupted')
            return self.get(url)
        with self.assertRaisesRegex(OSError, 'interrupted'):
            current_feed.collect(self.target, '2026-12-21', get, NOW)
        self.assertEqual(list(self.target.parent.iterdir()), [])

    def test_game_day_ends_at_three_eastern(self):
        import current_feed
        # The nightly job starts at 3:00: 08:00 UTC in winter, 07:00 in summer time.
        for hour, minute, month, day in [(8, 0, 12, '2026-12-22'), (7, 59, 12, '2026-12-21'), (7, 0, 3, '2026-03-22'), (6, 59, 3, '2026-03-21')]:
            now = datetime(2026, month, 22, hour, minute, tzinfo=timezone.utc)
            self.assertEqual(current_feed.game_day(now).isoformat(), day)

    def test_refuses_today_and_existing_folder(self):
        import current_feed
        # 03:00 UTC on the 22nd is still the evening of the 21st in the east.
        with self.assertRaisesRegex(ValueError, 'finished'):
            current_feed.collect(self.target, '2026-12-21', self.get, datetime(2026, 12, 22, 3, tzinfo=timezone.utc))
        self.target.mkdir()
        with self.assertRaises(FileExistsError):
            current_feed.collect(self.target, '2026-12-21', self.get, NOW)
        self.assertEqual(self.requests, [])
