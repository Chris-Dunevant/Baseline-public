from contextlib import closing
import unittest
import dev

class CurrentSeason(unittest.TestCase):
    @unittest.skipUnless((dev.LOCAL.parent/'current.sqlite').is_file(), 'Current-season database is not in this repository')
    def test_snapshot(self):
        target=dev.LOCAL.parent/'current.sqlite'
        self.assertTrue(target.exists(), 'Build the current-season database')
        with closing(dev.readonly(target)) as db:
            def query(sql): return db.execute(sql).fetchall()
            self.assertEqual(query('select count(*),sum(games),sum(wins) from nba_team where season=2027'),[(30,864,432)])
            self.assertEqual(query('select count(*) from nba_game where season=2027'),[(864,)])
            self.assertFalse(query('select team from nba_game where season=2027 group by team,game_date having count(*)>1'))
            self.assertFalse(query('select team from nba_team t where season=2027 and points<>(select sum(points) from nba_game g where g.team=t.team and g.season=t.season)'))
            self.assertGreater(query('select count(*) from college where season=2027')[0][0],5000)
            self.assertEqual(query('select count(distinct team_id) from college_logo where season=2027'),[(365,)])
            self.assertEqual(query('select max(season) from nba where player_id=127998'),[(2027,)])
            self.assertEqual(query('pragma foreign_key_check'),[])

    @unittest.skipUnless((dev.ROOT/'media/2027/index.json').is_file(), 'Artwork is not in this repository')
    def test_checked_current_media(self):
        manifest = dev.ROOT/'media/2027/index.json'
        self.assertTrue(manifest.is_file())
        import json, hashlib
        rows = json.loads(manifest.read_text())
        self.assertEqual(sum(k.startswith('nba-') for k in rows),30)
        self.assertGreaterEqual(sum(k.startswith('college-') for k in rows),360)
        for k, (url,digest) in rows.items():
            image = manifest.with_name(k+'.webp').read_bytes()
            self.assertEqual(image[8:12],b'WEBP')
            self.assertEqual(hashlib.sha256(image).hexdigest(),digest)

    def test_overlay_rejects_unreviewed_year_before_reading_inputs(self):
        from unittest.mock import patch
        import current
        with patch.object(current, 'SEASON', 2028), patch.object(current, 'PINS', dev.ROOT/'no-pins.json'):
            with self.assertRaisesRegex(ValueError, 'reviewed'):
                current.build()

    def test_invalid_release_does_not_fall_back_to_archive(self):
        import current
        for year, active, origin in [(2027, None, 2025), (2026, 2027, 2025), (2027, 2027, 2026)]:
            with self.assertRaises(ValueError):
                current.release_database(dict(schema=2,year=year,active=active,completed=2026,transferOrigin=origin))


class Returning(unittest.TestCase):
    """A returning player without a stored link joins the one earlier career the game logs prove."""
    # Career: name and college seasons with the ESPN team.
    CAREERS = {1: ('Abdi Bashir', {2024: 10, 2025: 10, 2026: 20}), 2: ('Two Owners', {2024: 10}), 3: ('Two Owners', {2026: 20}),
               4: ('Long Gone', {2024: 10}), 5: ('Old Hand', {y: 10 for y in range(2021, 2027)}), 6: ('Dos Escuelas', {2026: 10}),
               7: ('José Núñez', {2025: 20}), 8: ('Bill Stone', {2025: 10, 2026: 10}), 9: ('Same Man', {2025: 10, 2026: 20}),
               10: ('Has A Link', {2026: 10}), 11: ('Sam Twin', {2026: 10}), 12: ('Five Years', {y: 10 for y in range(2022, 2027)})}
    # ESPN number: this season's name, then earlier seasons, teams and names.
    NUMBERS = {501: ('Abdi Bashir Jr.', [(2024, 10, 'Abdi Bashir'), (2025, 10, 'Abdi Bashir Jr.'), (2026, 20, 'Abdi Bashir Jr.')]),
               502: ('Two Owners', [(2024, 10, 'Two Owners'), (2026, 20, 'Two Owners')]),
               504: ('Long Gone', [(2024, 10, 'Long Gone')]), 505: ('Old Hand', [(y, 10, 'Old Hand') for y in range(2021, 2027)]),
               506: ('Dos Escuelas', [(2026, 10, 'Dos Escuelas'), (2026, 20, 'Dos Escuelas')]),
               507: ('Jose Nunez III', [(2025, 20, 'Jose Nunez')]),
               508: ('William Stone', [(2025, 10, 'Bill Stone'), (2026, 10, 'William Stone')]),
               509: ('Same Man', [(2025, 10, 'Same Man')]), 519: ('Same Man', [(2026, 20, 'Same Man')]),
               510: ('Has A Link', [(2026, 10, 'Has A Link')]),
               511: ('Sam Twin', [(2026, 10, 'Sam Twin')]), 521: ('Sam Twin', [(2026, 10, 'Sam Twin')]),
               512: ('Five Years', [(y, 10, 'Five Years') for y in range(2022, 2027)]),
               513: ('Someone Else', [(2026, 10, 'Not Listed')]), 514: ('Abdi Bashir', []),
               515: ('Another Person', [(2025, 20, 'José Nuñez')])}

    def found(self, only, stored=()):
        import sqlite3
        import duckdb
        import current
        db, logs = sqlite3.connect(':memory:'), duckdb.connect()
        self.addCleanup(db.close)
        self.addCleanup(logs.close)
        db.executescript('''CREATE TABLE player(player_id,name);CREATE TABLE college(player_id,season);
            CREATE TABLE v_college_media(player_id,season,team_id);''')
        for pid, (name, seasons) in self.CAREERS.items():
            db.execute('INSERT INTO player VALUES(?,?)', (pid, name))
            for season, team in seasons.items():
                db.execute('INSERT INTO college VALUES(?,?)', (pid, season))
                db.execute('INSERT INTO v_college_media VALUES(?,?,?)', (pid, season, team))
        logs.execute('CREATE TABLE games(season INTEGER,game_date DATE,team_id INTEGER,athlete_id INTEGER,athlete_display_name VARCHAR)')
        for number in only:
            for season, team, name in self.NUMBERS[number][1]:
                logs.execute('INSERT INTO games VALUES(?,?,?,?,?)', [season, f'{season-1}-12-01', team, number, name])
        return current.earlier_careers(db, logs, {n: self.NUMBERS[n][0] for n in only}, set(stored))

    def test_verified_career_is_joined(self):
        self.assertEqual(self.found([501]), ({501: 1}, {}))

    def test_only_a_different_name_is_new(self):
        import current
        for then, now in [('Abdi Bashir', 'Abdi Bashir Jr.'), ('José Núñez III', 'Jose Nunez'), ("D.J. O'Neal", 'DJ ONeal')]:
            self.assertEqual(current.plain_name(then), current.plain_name(now))
        self.assertNotEqual(current.plain_name('Solomon Ball'), current.plain_name('Solo Ball'))

    def test_a_name_alone_joins_nothing(self):
        self.assertEqual(self.found([514]), ({}, {514: 'no earlier games'}))

    def test_accents_suffixes_and_a_known_spelling_agree(self):
        self.assertEqual(self.found([507, 508]), ({507: 7, 508: 8}, {}))

    def test_doubtful_careers_stay_apart(self):
        for numbers, reason in [((502,), 'number belongs to two careers'), ((504,), 'more than two seasons ago'),
                                ((505,), 'more than six seasons'), ((506,), 'two schools on one date'),
                                ((513,), 'no verified match'), ((511, 521), 'no verified match'), ((515,), 'different name'),
                                ((509, 519), 'career already has this season')]:
            with self.subTest(reason=reason):
                self.assertEqual(self.found(numbers), ({}, dict.fromkeys(numbers, reason)))

    def test_limits_are_inclusive(self):
        self.assertEqual(self.found([507, 512])[0], {507: 7, 512: 12})

    def test_a_stored_link_keeps_its_career(self):
        self.assertEqual(self.found([510], stored=[10]), ({}, {510: 'career already has this season'}))
