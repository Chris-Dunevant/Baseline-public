"""Supplement days come from the reviewed manifest, not constants in the importer."""
from contextlib import closing
from datetime import date, timedelta
from functools import wraps
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import backfill
import current
import dev
import pipeline

FEEDS = {'cbb': 'mens-college-basketball', 'nba': 'nba'}


# Kept after promotion: its two bulk feeds stop a day before its scoreboards.
SNAPSHOT = current.RAW.with_name('2027-through-2026-12-21')


def needs_media(test):
    @wraps(test)
    def wrapped(self, *args, **kwargs):
        if not (dev.ROOT/'media/2027/index.json').is_file():
            self.skipTest('Artwork is not in this repository')
        return test(self, *args, **kwargs)
    return wrapped


@unittest.skipUnless((SNAPSHOT/'current.json').is_file(), 'No archived December 21 snapshot')
class SupplementDays(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.raw = Path(temp.name)/'raw'
        self.raw.mkdir()
        self.pins = json.loads((SNAPSHOT/'current.json').read_text())
        for name in self.pins:
            (self.raw/name).symlink_to(SNAPSHOT/name)
        self.manifest = Path(temp.name)/'pins.json'
        for name, value in [('RAW', self.raw), ('PINS', self.manifest), ('DB', Path(temp.name)/'current.sqlite')]:
            patcher = patch.object(current, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        # The historical archive is unaffected by supplement days and slow to rebuild.
        patcher = patch.object(backfill, 'ROOT', Path(temp.name)/'none')
        patcher.start()
        self.addCleanup(patcher.stop)
        self.save()
        self.first = {league: current.boards(league)[0][0] for league in FEEDS}

    def save(self):
        self.manifest.write_text(json.dumps(self.pins))

    def write(self, name, value, url):
        path = self.raw/name
        path.unlink(missing_ok=True)
        path.write_text(json.dumps(value))
        self.pins[name] = [url, hashlib.sha256(path.read_bytes()).hexdigest()]
        self.save()

    def board(self, league, day, events, name=None):
        url = f'https://site.api.espn.com/apis/site/v2/sports/basketball/{FEEDS[league]}/scoreboard?dates={day.replace("-", "")}&limit=500'
        self.write(name or f'{league}-{day.replace("-", "")}.json', {'events': events}, url)

    def add_day(self, league, new_id):
        """Close the pinned day, then replay one of its finals a day later under a new ID."""
        first = self.first[league]
        events = json.loads((self.raw/f'{league}.json').read_text())['events']
        done = [e for e in events if e['status']['type']['state'] == 'post']
        self.board(league, first, done, f'{league}.json')
        source = next(e for e in done if e['status']['type']['name'] == 'STATUS_FINAL')
        later = (date.fromisoformat(first)+timedelta(1)).isoformat()
        moved = str(date.fromisoformat(source['date'][:10])+timedelta(1))+source['date'][10:]
        detail = json.loads((self.raw/f'{league}-{source["id"]}.json').read_text())
        detail['header']['competitions'][0]['id'] = new_id
        self.write(f'{league}-{new_id}.json', detail, 'fixture')
        self.board(league, later, [{**source, 'id': new_id, 'date': moved}])
        return later, [c['team']['abbreviation'] for c in detail['header']['competitions'][0]['competitors']]

    @needs_media
    def test_second_day_builds_without_code_changes(self):
        def counts():
            with closing(sqlite3.connect(current.DB)) as db:
                return db.execute('SELECT count(*),max(game_date) FROM nba_game WHERE season=2027').fetchone(), \
                    dict(db.execute('SELECT team,games FROM nba_team WHERE season=2027'))
        cutoffs = current.build()
        self.assertEqual(cutoffs, dict(ratingsThrough='2026-12-20', contextThrough='2026-12-20', roundedDay='2026-12-21'))
        (sides, last), games = counts()
        self.assertEqual((sides, last), (864, '2026-12-21'))
        later, clubs = self.add_day('nba', '999000001')
        self.add_day('cbb', '999000002')
        cutoffs = current.build()
        self.assertEqual(cutoffs, dict(ratingsThrough='2026-12-20', contextThrough='2026-12-20', roundedDay='2026-12-21 to 2026-12-22'))
        (more, last), updated = counts()
        self.assertEqual((more, last), (sides+2, later))
        clubs = {current.CODES.get(c, c) for c in clubs}
        self.assertEqual({t for t in games if updated[t] != games[t]}, clubs)
        extras = json.loads((self.raw/'final-nba_extras.json').read_bytes())
        with closing(sqlite3.connect(current.DB)) as db:
            logged = {f'{g}:{t}:{i}' for g, t, i in db.execute("SELECT game_id,team,nba_id FROM nba_appearance WHERE season=2027 AND game_id='999000001'")}
        added = {k: v for k, v in extras.items() if k.startswith('999000001:')}
        self.assertEqual(set(added), logged)
        for club in clubs:
            side = [v for k, v in added.items() if k.split(':')[1] == club]
            self.assertEqual(sum(v[3] for v in side), 5)
            self.assertTrue(all(isinstance(n, int) for v in side for n in v[:3]))
        import duckdb
        self.assertEqual(duckdb.sql(f"SELECT count(*) FROM '{self.raw}/final-team_box.parquet' WHERE game_date=DATE '{later}'").fetchall(), [(2,)])

    def test_college_postseason_supplement_keeps_phase_and_headline(self):
        import duckdb
        later, _ = self.add_day('cbb', '999000002')
        events = json.loads((self.raw/'cbb-20261222.json').read_bytes())['events']
        headline = "NCAA Men's Basketball Championship - First Round"
        events[0]['season']['type'] = 3
        events[0]['competitions'][0]['notes'] = [dict(type='event', headline=headline)]
        self.board('cbb', later, events)
        with duckdb.connect() as lab:
            current.college(lab)
            for table in ('team_box', 'player_box'):
                self.assertEqual(lab.sql(f'SELECT DISTINCT season_type FROM {table} WHERE game_id=999000002').fetchall(), [(3,)])
            self.assertEqual(lab.sql('SELECT notes_headline FROM team_box WHERE game_id=999000002').fetchall(), [(headline,)]*2)
            # The bulk schedule may lack the game, or list it before its headline is known.
            lab.execute('''CREATE TABLE schedules AS SELECT * FROM (VALUES (2027,1,true,false,'Kept'))
                t(season,game_id,conference_competition,neutral_site,notes_headline)''')
            for _ in range(2):
                current.add_headlines(lab)
                self.assertEqual(lab.sql('SELECT game_id,notes_headline FROM schedules WHERE game_id IN (1,999000002) ORDER BY 1').fetchall(), [(1, 'Kept'), (999000002, headline)])
                lab.execute('UPDATE schedules SET notes_headline=NULL WHERE game_id=999000002')

    @needs_media
    def test_postseason_boards_need_no_summary_and_do_not_extend_rounded_day(self):
        later, _ = self.add_day('nba', '999000001')
        event = json.loads((self.raw/'nba-20261222.json').read_bytes())['events'][0]
        event['season']['type'] = 3
        del self.pins['nba-999000001.json']
        (self.raw/'nba-999000001.json').unlink()
        self.board('nba', later, [event])
        self.assertEqual(current.build()['roundedDay'], '2026-12-21')

    def test_missing_day_is_rejected(self):
        self.add_day('nba', '999000001')
        del self.pins['nba.json']
        self.save()
        with self.assertRaisesRegex(ValueError, 'nba supplement dates'):
            current.build()

    def test_day_already_in_bulk_feed_is_rejected(self):
        self.board('cbb', '2026-12-20', [])
        with self.assertRaisesRegex(ValueError, 'cbb supplement dates'):
            current.build()

    def test_unfinished_game_blocks_only_an_earlier_day(self):
        self.assertTrue(list(current.finals('nba')))  # The pinned day itself was captured mid-evening.
        self.board('nba', '2026-12-22', [])
        with self.assertRaisesRegex(ValueError, 'Unfinished'):
            list(current.finals('nba'))

    def test_scoreboard_for_another_day_is_rejected(self):
        events = json.loads((self.raw/'nba.json').read_text())['events']
        self.board('nba', '2026-12-22', events, 'nba.json')
        with self.assertRaisesRegex(ValueError, 'different day'):
            list(current.finals('nba'))

    def test_unknown_players_are_listed_together(self):
        _, clubs = self.add_day('nba', '999000001')
        name = 'nba-999000001.json'
        detail = json.loads((self.raw/name).read_text())
        for side in detail['boxscore']['players']:
            row = next(r for r in side['statistics'][0]['athletes'] if r['stats'] and not r['didNotPlay'])
            row['athlete'].update(id='1', displayName='Unknown '+side['team']['abbreviation'])
        self.write(name, detail, 'fixture')
        with self.assertRaisesRegex(ValueError, 'Review NBA players.*'+'.*'.join('Unknown' for _ in clubs)):
            current.build()

    def replace_parquet(self, name, sql):
        import duckdb
        content = self.raw/'changed.parquet'
        with duckdb.connect() as db:
            db.sql(sql.format(self.raw/name)).write_parquet(str(content))
        (self.raw/name).unlink()
        content.rename(self.raw/name)
        self.pins[name][1] = hashlib.sha256((self.raw/name).read_bytes()).hexdigest()
        self.save()

    @needs_media
    def test_totals_already_including_the_day_are_not_added_twice(self):
        """The NBA publishes season totals before game logs, so totals can lead by a day."""
        def totals():
            with closing(sqlite3.connect(current.DB)) as db:
                return db.execute('SELECT team,games,wins,points FROM nba_team WHERE season=2027 ORDER BY 1').fetchall(), \
                    db.execute('SELECT sum(games),sum(points) FROM nba WHERE season=2027').fetchone(), \
                    db.execute('SELECT count(*),sum(points) FROM nba_appearance WHERE season=2027').fetchone()
        current.build()
        teams, players, logs = totals()
        won, points = {}, {}
        for _, _, side, other, _, _ in current.finals('nba'):
            club = current.CODES.get(side['team']['abbreviation'], side['team']['abbreviation'])
            points[club] = int(side['score'])
            won[club] = int(int(side['score']) > int(other['score']))
        def case(values):
            return 'CASE (SELECT any_value(team_abbreviation) FROM \''+str(self.raw/'nba-stats-player_stats_base.parquet')+'\' p WHERE p.team_id=t.team_id) '+' '.join(f"WHEN '{k}' THEN {v}" for k, v in values.items())+' ELSE 0 END'
        played = dict.fromkeys(points, 1)
        for table, extra in [('base', f', pts+{case(points)} AS pts'), ('advanced', '')]:
            self.replace_parquet(f'nba-stats-team_stats_{table}.parquet', f"SELECT * REPLACE (gp+{case(played)} AS gp, w+{case(won)} AS w{extra}) FROM '{{}}' t")
        # Kam Jones debuted that day, so totals that include it must list him.
        for table, extra in [('base', ', 2 AS pts'), ('advanced', '')]:
            self.replace_parquet(f'nba-stats-player_stats_{table}.parquet', f"""SELECT * FROM '{{0}}' UNION ALL
                (SELECT * REPLACE (1642880 AS player_id, 'Kam Jones' AS player_name, 1 AS gp{extra})
                 FROM '{{0}}' WHERE team_abbreviation='MIL' ORDER BY player_id LIMIT 1)""")
        cutoffs = current.build()
        after, bulk_players, same_logs = totals()
        self.assertEqual(after, teams)
        self.assertEqual(same_logs, logs)
        # Player totals come only from the bulk file; the day's box is not added again.
        import duckdb
        with duckdb.connect() as db:
            self.assertEqual(bulk_players, db.execute(f"SELECT sum(gp),sum(pts) FROM '{self.raw}/nba-stats-player_stats_base.parquet'").fetchone())
        self.assertEqual(cutoffs, dict(ratingsThrough='2026-12-21', contextThrough='2026-12-20', roundedDay='2026-12-21'))

    @needs_media
    def test_postseason_cannot_move_cutoff_duplicate_players_or_displace_lineups(self):
        def snapshot():
            cutoffs = current.build()
            with closing(sqlite3.connect(current.DB)) as db:
                return cutoffs, [db.execute(f'SELECT count(*) FROM {table} WHERE season=2027').fetchone()
                                 for table in ('nba_game', 'nba_appearance', 'nba_lineup')]
        expected = snapshot()
        self.replace_parquet('player_game_logs.parquet', """SELECT * FROM '{0}' UNION ALL
            (SELECT * REPLACE ('0042600101' AS game_id, 'playoffs' AS season_type,
             DATE '2027-04-20' AS game_date) FROM '{0}' LIMIT 1)""")
        self.replace_parquet('player_bio.parquet', "SELECT * FROM '{0}' UNION ALL SELECT * REPLACE ('Playoffs' AS season_type) FROM '{0}'")
        self.replace_parquet('lineups_advanced.parquet', "SELECT * FROM '{0}' UNION ALL SELECT * REPLACE ('Playoffs' AS season_type, 9999 AS min) FROM '{0}'")
        self.assertEqual(snapshot(), expected)

    def test_unknown_or_inconsistent_bulk_phase_holds_build(self):
        for name, change in [('player_game_logs', "'0092600101' AS game_id"), ('shots', "'4' AS season_type_id"),
                             ('player_boxscores', 'NULL AS season_type_id')]:
            with self.subTest(name=name):
                file = name+'.parquet'
                self.replace_parquet(file, "SELECT * REPLACE ("+change+") FROM '{0}'")
                with self.assertRaisesRegex(ValueError, 'NBA phase.*'+name):
                    current.build()
                (self.raw/file).unlink()
                (self.raw/file).symlink_to(SNAPSHOT/file)
                self.pins[file] = json.loads((SNAPSHOT/'current.json').read_text())[file]

    def test_rollover_uses_last_regular_game(self):
        import qa_rollover
        self.replace_parquet('player_game_logs.parquet', """SELECT * FROM '{0}' UNION ALL
            (SELECT * REPLACE ('0042600101' AS game_id, 'playoffs' AS season_type,
             '2027-04-20' AS game_date) FROM '{0}' LIMIT 1)""")
        self.assertEqual(qa_rollover.bulk_cutoff(), '2026-12-20')

    def test_unknown_bulk_college_phase_is_rejected(self):
        import duckdb
        self.replace_parquet('mbb-team_box.parquet', "SELECT * REPLACE (99 AS season_type) FROM '{0}'")
        with duckdb.connect() as lab, self.assertRaisesRegex(ValueError, 'college phase'):
            current.college(lab)

    @needs_media
    def test_lineups_keep_the_historical_group_limit(self):
        self.replace_parquet('lineups_advanced.parquet', "SELECT * FROM '{0}' UNION ALL SELECT * REPLACE (group_id||'x' AS group_id, 0.5 AS min) FROM '{0}'")
        current.build()
        with closing(sqlite3.connect(current.DB)) as db:
            self.assertEqual(db.execute('SELECT size,count(*),min(minutes)>=5 FROM nba_lineup WHERE season=2027 GROUP BY 1').fetchall(), [(n, 2000, 1) for n in (2, 3, 4, 5)])

    @needs_media
    def test_build_upgrades_its_own_copy_of_an_older_archive(self):
        archive = current.DB.with_name('dev.sqlite')
        with closing(dev.readonly(dev.LOCAL)) as source, closing(sqlite3.connect(archive)) as db:
            source.backup(db)
        before = archive.read_bytes()
        # Add a later migration. Replaying a real one would fail once the archive holds its corrections.
        root = archive.with_name('checkout')
        root.mkdir()
        for file in dev.ROOT.iterdir():
            if file.name != 'migrations':
                (root/file.name).symlink_to(file)
        shutil.copytree(dev.ROOT/'migrations', root/'migrations')
        version = len(list((root/'migrations').glob('*.sql')))+2
        (root/f'migrations/{version:03}_later.sql').write_text('CREATE TABLE later(x);\n')
        with patch.object(dev, 'LOCAL', archive), patch.object(dev, 'ROOT', root):
            current.build()
            with closing(dev.readonly(current.DB)) as db:
                self.assertEqual(pipeline.pending(db), [])
                self.assertEqual(db.execute('SELECT count(*) FROM later').fetchone(), (0,))
        self.assertEqual(archive.read_bytes(), before)

    def test_totals_must_match_the_schedule(self):
        import duckdb
        content = self.raw/'stale.parquet'
        for table in ('team_stats_base', 'team_stats_advanced'):
            name = f'nba-stats-{table}.parquet'
            duckdb.sql(f"SELECT * REPLACE (CASE WHEN team_id=(SELECT min(team_id) FROM '{self.raw/name}') THEN gp-1 ELSE gp END AS gp) FROM '{self.raw/name}'").write_parquet(str(content))
            (self.raw/name).unlink()
            content.rename(self.raw/name)
            self.pins[name][1] = hashlib.sha256((self.raw/name).read_bytes()).hexdigest()
        self.save()
        with self.assertRaisesRegex(ValueError, 'Team schedule does not match totals'):
            current.build()
