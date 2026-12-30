"""Tests for the synthetic static demo site built by demo.py."""
from collections import defaultdict
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest

import dashboard_data
import demo

REAL_NBA_CODES = set(
    'ATL BKN BOS CHA CHH CHI CLE DAL DEN DET GSW HOU IND LAC LAL MEM MIA MIL '
    'NJN NOH NOK NOP NYK OKC ORL PHI PHX POR SAC SAS SEA TOR UTA VAN WAS'.split()
)
REAL_TEAM_NAMES = [
    'Atlanta', 'Hawks', 'Boston', 'Celtics', 'Brooklyn', 'Nets', 'Charlotte', 'Hornets',
    'Chicago', 'Bulls', 'Cleveland', 'Cavaliers', 'Dallas', 'Mavericks', 'Denver', 'Nuggets',
    'Detroit', 'Pistons', 'Golden State', 'Warriors', 'Houston', 'Rockets', 'Indiana', 'Pacers',
    'Clippers', 'Los Angeles', 'Lakers', 'Memphis', 'Grizzlies', 'Miami', 'Heat',
    'Milwaukee', 'Bucks', 'Minnesota', 'Timberwolves', 'New Orleans', 'Pelicans',
    'New York', 'Knicks', 'Oklahoma City', 'Thunder', 'Orlando', 'Magic',
    'Philadelphia', '76ers', 'Sixers', 'Phoenix', 'Suns', 'Portland', 'Trail Blazers', 'Blazers',
    'Sacramento', 'Kings', 'San Antonio', 'Spurs', 'Toronto', 'Raptors', 'Utah', 'Jazz',
    'Washington', 'Wizards', 'North Carolina', 'UNC', 'Duke', 'Kentucky', 'Kansas', 'Iowa',
]


def load_js_assignment(path):
    raw = path.read_text(encoding='utf8').split('=', 1)[1].rstrip(';\n')
    return json.loads(raw)


def load_embedded_data(index_html):
    line = index_html.split('const data=', 1)[1].split('\n', 1)[0].rstrip(';')
    return json.loads(line)


class DemoBuildTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = TemporaryDirectory()
        cls.site = Path(cls._tmp.name) / 'demo-site'
        demo.build(cls.site)
        cls.index = (cls.site / 'index.html').read_text(encoding='utf8')
        cls.data = load_embedded_data(cls.index)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_repeatable_build(self):
        with TemporaryDirectory() as tmp:
            first = Path(tmp) / 'run1'
            second = Path(tmp) / 'run2'
            demo.build(first)
            demo.build(second)
            files1 = sorted(p.name for p in first.iterdir())
            files2 = sorted(p.name for p in second.iterdir())
            self.assertEqual(files1, files2)
            for name in files1:
                self.assertEqual((first / name).read_bytes(), (second / name).read_bytes(), name)

    def test_compressed_bundles_match_js(self):
        for stem in ('bundle-careers', 'bundle-pro', f'nba-{demo.CURRENT_SEASON}'):
            self.assertEqual(
                (self.site / f'{stem}.bin').read_bytes(),
                dashboard_data.compressed(self.site, stem),
                stem,
            )

    def test_nba_numbers_agree(self):
        pro_hist = load_js_assignment(self.site / 'bundle-pro.js')
        careers = load_js_assignment(self.site / 'bundle-careers.js')[1]
        career_nba = {(r[0], r[2]): r for r in careers if r[3] == 'NBA'}

        p_fields = self.data['nba']['players'][0]
        t_fields = self.data['nba']['teams'][0]
        seasons = [
            (demo.CURRENT_SEASON, self.data['nba']['teams'][1], self.data['nba']['players'][1]),
            (demo.PRIOR_SEASON, pro_hist['teams'], pro_hist['players']),
        ]

        for season, team_rows, player_rows in seasons:
            sidecar = load_js_assignment(self.site / f'nba-{season}.js')
            games_by_key = {(g[0], g[1]): g for g in sidecar['games']}
            logs_by_side = defaultdict(list)
            logs_by_player = defaultdict(list)
            for log in sidecar['logs']:
                logs_by_side[(log[0], log[1])].append(log)
                logs_by_player[log[2]].append(log)

            # Every game has two matching sides, exact team points == sum of player points, and full 48*5 minutes.
            for gid, code, day, opp, home, pts, allowed in sidecar['games']:
                self.assertNotEqual(code, 'MIN')
                self.assertNotEqual(pts, allowed)
                other = games_by_key[(gid, opp)]
                self.assertEqual(other[3], code)
                self.assertEqual(other[5], allowed)
                self.assertEqual(other[6], pts)
                self.assertEqual(other[4], 1 - home)

                side_logs = logs_by_side[(gid, code)]
                self.assertGreaterEqual(len(side_logs), 5)
                self.assertEqual(sum(r[4] for r in side_logs), pts)
                self.assertEqual(sum(r[3] for r in side_logs), 48 * 5 * 60)
                for r in side_logs:
                    _, _, nid, secs, p_pts, reb, ast, stl, blk, tov, fgm, fga, tpm, tpa, ftm, fta, _ = r
                    self.assertGreater(secs, 0)
                    self.assertEqual(p_pts, 2 * fgm + tpm + ftm)
                    orb, drb, _, _ = sidecar['extras'][f'{gid}:{code}:{nid}']
                    self.assertEqual(reb, orb + drb)

                ctx = sidecar['context'][f'{gid}:{code}']
                self.assertEqual(sum(ctx['periods']), pts)

            # Team season totals and averages match games and player logs.
            for raw in team_rows:
                t = dict(zip(t_fields, raw))
                self.assertNotEqual(t['team'], 'MIN')
                self.assertIsNone(t['logo'])
                t_games = [g for g in sidecar['games'] if g[1] == t['team']]
                self.assertEqual(t['games'], len(t_games))
                self.assertEqual(t['wins'], sum(1 for g in t_games if g[5] > g[6]))
                self.assertEqual(t['points'], sum(g[5] for g in t_games))
                t_logs = [r for r in sidecar['logs'] if r[1] == t['team']]
                self.assertEqual(t['points'], sum(r[4] for r in t_logs))
                self.assertEqual(t['rebounds'], sum(r[5] for r in t_logs))
                self.assertEqual(t['assists'], sum(r[6] for r in t_logs))
                self.assertAlmostEqual(t['ppg'], t['points'] / t['games'], places=3)
                self.assertAlmostEqual(t['rpg'], t['rebounds'] / t['games'], places=3)
                self.assertAlmostEqual(t['apg'], t['assists'] / t['games'], places=3)
                self.assertAlmostEqual(t['win_pct'], 100.0 * t['wins'] / t['games'], places=3)
                self.assertAlmostEqual(t['net_rating'], t['off_rating'] - t['def_rating'], places=3)

            # Player season totals, averages, shot zones, and career ledger rows agree.
            zones_by_player = defaultdict(lambda: [0, 0])
            for nid, _, _, z_fgm, z_fga in sidecar['zones']:
                zones_by_player[nid][0] += z_fgm
                zones_by_player[nid][1] += z_fga

            for raw in player_rows:
                p = dict(zip(p_fields, raw))
                self.assertIsNone(p['photo'])
                self.assertIsNone(p['logo'])
                p_logs = logs_by_player[p['nba_id']]
                self.assertEqual(p['games'], len(p_logs))
                self.assertAlmostEqual(p['minutes'], sum(r[3] for r in p_logs) / 60.0, places=3)
                self.assertEqual(p['points'], sum(r[4] for r in p_logs))
                self.assertEqual(p['rebounds'], sum(r[5] for r in p_logs))
                self.assertEqual(p['assists'], sum(r[6] for r in p_logs))
                self.assertEqual(p['fgm'], sum(r[10] for r in p_logs))
                self.assertEqual(p['fga'], sum(r[11] for r in p_logs))
                self.assertAlmostEqual(p['ppg'], p['points'] / p['games'], places=3)
                self.assertAlmostEqual(p['rpg'], p['rebounds'] / p['games'], places=3)
                self.assertAlmostEqual(p['apg'], p['assists'] / p['games'], places=3)
                self.assertAlmostEqual(p['mpg'], p['minutes'] / p['games'], places=3)
                self.assertEqual(zones_by_player[p['nba_id']], [p['fgm'], p['fga']])

                c_row = career_nba[(p['player_id'], season)]
                self.assertEqual(c_row[4], p['team'])
                self.assertEqual(c_row[5], p['games'])
                self.assertAlmostEqual(c_row[6], round(p['ppg'], 2), places=2)
                self.assertAlmostEqual(c_row[7], round(p['rpg'], 2), places=2)
                self.assertAlmostEqual(c_row[8], round(p['apg'], 2), places=2)
                self.assertEqual(c_row[11], 0)

    def test_college_numbers_agree(self):
        sc = {k: i for i, k in enumerate(self.data['scoutColumns'])}
        college_totals = load_js_assignment(self.site / f'college-{demo.CURRENT_SEASON}.js')['totals']
        totals_by_key = {(r[0], r[1]): r for r in college_totals}
        careers = load_js_assignment(self.site / 'bundle-careers.js')[1]
        career_col = {(r[1], r[4]): r for r in careers if r[2] == demo.CURRENT_SEASON and r[3] == 'College'}

        all_scores = []
        for tid, school_name in self.data['home']['schools']:
            prog = load_js_assignment(self.site / f'program-{tid}.js')
            m = prog['metrics']
            hist = prog['history']
            self.assertEqual(m['gp'], len(hist))
            self.assertEqual(m['wins'], sum(1 for g in hist if g[2] > g[3]))
            self.assertAlmostEqual(m['scored'], sum(g[2] for g in hist) / len(hist), places=3)
            self.assertAlmostEqual(m['margin'], sum(g[2] - g[3] for g in hist) / len(hist), places=3)
            all_scores.extend(g[2] for g in hist)

            # Peers array agrees with program metrics.
            peer = self.data['home']['peers'][str(tid)]
            self.assertEqual(peer[0], m['gp'])
            self.assertEqual(peer[1], m['wins'])
            self.assertAlmostEqual(peer[2], m['off'], places=4)
            self.assertAlmostEqual(peer[3], m['defense'], places=4)

            # Every box score reconciles player points, shooting, minutes, and periods.
            player_box_sums = defaultdict(lambda: [0, 0, 0, 0, 0, 0, 0, 0])
            for gid, pair in prog['boxes'].items():
                own, opp = pair
                self.assertEqual(own['id'], tid)
                self.assertEqual(sum(own['periods']), own['pts'])
                self.assertEqual(sum(p[2] for p in own['players']), 40 * 5 * 60)
                self.assertEqual(sum(p[3] for p in own['players']), own['pts'])
                self.assertEqual(own['totals']['pts'], own['pts'])
                for p in own['players']:
                    self.assertEqual(p[3], 2 * p[9] + p[11] + p[13])
                    self.assertEqual(p[4], p[16] + p[17])
                    acc = player_box_sums[p[0]]
                    acc[0] += 1
                    acc[1] += p[2]
                    acc[2] += p[3]
                    acc[3] += p[4]
                    acc[4] += p[5]
                    acc[5] += p[12]
                    acc[6] += p[14]

            # Roster rows agree with boxes, college-2026.js totals, and career ledger.
            for r in prog['roster']:
                aid = r[sc['athlete_id']]
                gp, secs, pts, reb, ast, tpa, fta, _ = player_box_sums[aid]
                self.assertEqual(r[sc['gp']], gp)
                self.assertEqual(r[sc['minutes']], int(round(secs / 60.0)))
                self.assertAlmostEqual(r[sc['ppg']], round(pts / gp, 2), places=2)
                self.assertAlmostEqual(r[sc['rpg']], round(reb / gp, 1), places=1)
                self.assertAlmostEqual(r[sc['apg']], round(ast / gp, 1), places=1)
                self.assertAlmostEqual(r[sc['tpa_g']], round(tpa / gp, 2), places=2)
                self.assertAlmostEqual(r[sc['fta_g']], round(fta / gp, 2), places=2)

                tot = totals_by_key[(tid, aid)]
                self.assertEqual(tot[3], gp)
                self.assertEqual(tot[5], pts)
                self.assertEqual(tot[6], reb)
                self.assertEqual(tot[7], ast)

                c_row = career_col[(r[sc['name']], school_name)]
                self.assertEqual(c_row[5], gp)
                self.assertAlmostEqual(c_row[6], r[sc['ppg']], places=2)

        # Field average agrees with all college game scores.
        self.assertAlmostEqual(self.data['home']['field']['college'][0], sum(all_scores) / len(all_scores), places=3)

    def assert_boxes_possible(self, a, b, periods):
        """Two sides of one game, each {pts, fgm, fga, tpm, tpa, ftm, fta, orb, drb, ast, stl, blk, tov, pf}."""
        for own, opp in ((a, b), (b, a)):
            self.assertLessEqual(own['stl'], opp['tov'])
            self.assertLessEqual(own['blk'], (opp['fga'] - opp['tpa']) - (opp['fgm'] - opp['tpm']))
            self.assertLessEqual(own['orb'] + opp['drb'], own['fga'] - own['fgm'] + own['fta'] - own['ftm'])
            self.assertLessEqual(own['ast'], own['fgm'])
            self.assertLessEqual(own['fta'], 2 * opp['pf'])
            for made, tried in (('fgm', 'fga'), ('tpm', 'tpa'), ('ftm', 'fta')):
                self.assertLessEqual(own[made], own[tried])
        used = [x['fga'] + x['fta'] / 2 + x['tov'] - x['orb'] for x in (a, b)]
        self.assertLessEqual(abs(used[0] - used[1]), periods)

    def test_nba_games_are_possible(self):
        keys = ('seconds', 'pts', 'reb', 'ast', 'stl', 'blk', 'tov', 'fgm', 'fga', 'tpm', 'tpa', 'ftm', 'fta', 'pm')
        for season in (demo.PRIOR_SEASON, demo.CURRENT_SEASON):
            d = load_js_assignment(self.site / f'nba-{season}.js')
            sides = defaultdict(lambda: defaultdict(int))
            shared = defaultdict(int)
            for gid, code, nid, *values in d['logs']:
                side = sides[gid, code]
                for key, value in zip(keys, values):
                    side[key] += value
                for key, value in zip(('orb', 'drb', 'pf'), d['extras'][f'{gid}:{code}:{nid}']):
                    side[key] += value
                self.assertLessEqual(values[0], 48 * 60)
                shared[code, nid] += values[0]
            for gid, code, _, opp, _, pts, allowed in d['games']:
                with self.subTest(season=season, game=gid, team=code):
                    self.assert_boxes_possible(sides[gid, code], sides[gid, opp], 4)
                    self.assertEqual(sides[gid, code]['pm'], 5 * (pts - allowed))

            # Every minute has one five-man unit and ten pairs, so the lineup tables add up to the players.
            units = [(g[0], set(g[1].split('-')), g[4]) for g in d['groups'] if g[2] == 5]
            pairs = [(g[0], set(g[1].split('-')), g[4]) for g in d['groups'] if g[2] == 2]
            for (code, nid), seconds in shared.items():
                self.assertEqual(sum(m for team, ids, m in units if team == code and str(nid) in ids), seconds / 60)
            for code, pair, minutes in pairs:
                self.assertEqual(sum(m for team, ids, m in units if team == code and pair <= ids), minutes)

    def test_nba_tracking_is_possible(self):
        teams = {}
        rows = [(demo.CURRENT_SEASON, *self.data['nba']['players'])]
        rows.append((demo.PRIOR_SEASON, rows[0][1], load_js_assignment(self.site / 'bundle-pro.js')['players']))
        for season, fields, players in rows:
            for p in (dict(zip(fields, raw)) for raw in players):
                with self.subTest(season=season, player=p['name']):
                    made = 0
                    for kind in ('catch', 'pull'):
                        if tried := p[kind + '_fga']:
                            points = p[kind + '_efg'] * tried / 50
                            self.assertAlmostEqual(points, round(points), places=2)
                            made += round(points)
                        else:
                            self.assertIsNone(p[kind + '_efg'])
                    self.assertLessEqual(p['catch_fga'] + p['pull_fga'], p['fga'])
                    self.assertLessEqual(made + p['drive_pts'], p['points'])
                    self.assertLessEqual(p['drive_pts'], 3 * p['drives'])
                    self.assertLessEqual(p['assists'], p['potential_ast'])
                    self.assertLessEqual(p['potential_ast'], p['passes'])
                    self.assertLessEqual(p['passes'] + p['fga'] + p['turnovers'], p['touches'])
                    self.assertGreaterEqual(p['ast_created'], 2 * p['assists'])
                    team = teams.setdefault((season, p['team']), [0, 0])
                    team[0] += p['ast_created'] - 2 * p['assists']
                    team[1] += p['three_pm']
        for extra, threes in teams.values():
            self.assertLessEqual(extra, threes)

    def test_college_games_are_possible(self):
        for tid, _ in self.data['home']['schools']:
            for gid, (own, opp) in load_js_assignment(self.site / f'program-{tid}.js')['boxes'].items():
                with self.subTest(game=gid, team=tid):
                    self.assert_boxes_possible(own['totals'], opp['totals'], 4)
                    for side in (own, opp):
                        self.assertEqual(side['totals']['reb'], side['totals']['orb'] + side['totals']['drb'])
                        self.assertLessEqual(max(p[2] for p in side['players']), 40 * 60)

    def test_player_names_are_not_shared(self):
        careers = load_js_assignment(self.site / 'bundle-careers.js')[1]
        self.assertEqual(len({r[0] for r in careers}), len({r[1] for r in careers}))
        by_team = defaultdict(set)
        for _, name, season, level, team, *_ in careers:
            if season == demo.CURRENT_SEASON:
                by_team[(level, team)].add(name)
        for key, names in by_team.items():
            firsts = [n.split()[0] for n in names]
            lasts = [n.split()[-1] for n in names]
            self.assertEqual(len(firsts), len(set(firsts)), (key, firsts))
            self.assertEqual(len(lasts), len(set(lasts)), (key, lasts))

    def test_no_real_team_names_codes_or_outside_links(self):
        self.assertIn('const teamLinks={};', self.index)
        self.assertIn('Sample data', self.index)
        self.assertEqual(self.data['collegeLogos'], [])
        self.assertEqual(self.data['conferenceLogos'], {})

        # Unsupported tabs are hidden in the demo HTML.
        for hidden_id in ('paths', 'archive', 'scout', 'recruiting', 'transfers', 'quality', 'methods'):
            self.assertRegex(self.index, rf'id="{hidden_id}"[^>]*\bhidden\b', hidden_id)

        forbidden_domains = ('instagram.com', 'reddit.com', 'sportslogos.net', 'databallr.com')
        for path in sorted(self.site.iterdir()):
            if path.suffix == '.bin':
                continue
            text = path.read_text(encoding='utf8')
            for domain in forbidden_domains:
                self.assertNotIn(domain, text, f'{domain} in {path.name}')
            for code in REAL_NBA_CODES:
                self.assertIsNone(
                    re.search(rf'(?<!\w){code}(?!\w)', text),
                    f'Real NBA code {code} found in {path.name}',
                )
            for name in REAL_TEAM_NAMES:
                self.assertIsNone(
                    re.search(rf'(?i)(?<!\w){re.escape(name)}(?!\w)', text),
                    f'Real team name {name!r} found in {path.name}',
                )

    def test_invented_numbers_are_never_credited_to_a_real_source(self):
        html = (self.site/'index.html').read_text()
        self.assertIn('SAMPLE DATA: this player and every number here are invented.', html)  # In the brief, so it prints too.
        for text in ('Source: hoopR', '· hoopR ${', 'estimated from coordinates', '11.1 percentage points', 'correlated .64', 'come from NBA Stats'):
            self.assertNotIn(text, html)

    def test_hidden_views_skip_restore_initialization(self):
        tabs_match = re.search(r"const tabs=\[([^\]]+)\]\.map\(\$\);", self.index)
        self.assertIsNotNone(tabs_match)
        tab_ids = re.findall(r"'([^']+)'", tabs_match.group(1))
        hidden_views = ('scout', 'recruiting', 'transfers', 'quality', 'archive', 'methods')
        for view in hidden_views:
            self.assertIn(view, tab_ids)
            self.assertRegex(self.index, rf'id="{view}"[^>]*\bhidden\b', view)

        # Extract pageLinks.restore() body by matching braces.
        start = self.index.index('function restore(){')
        depth = 0
        end = start
        for idx in range(self.index.index('{', start), len(self.index)):
            ch = self.index[idx]
            if ch == '{':
                depth += 1
            elif ch == '}':
                depth -= 1
                if depth == 0:
                    end = idx + 1
                    break
        restore_body = self.index[start:end]

        # Hidden tabs must exit restore() before touching view-specific controls (e.g. empty selects in recruitClass()).
        guard = re.search(r'if\([^)]*tabs\[[^\]]+\]\.hidden[^)]*\)\s*return\s+-1\s*;', restore_body)
        self.assertIsNotNone(guard, 'pageLinks.restore() must return -1 for hidden tabs before initializing view controls')
        before_guard = restore_body[:guard.start()]
        self.assertNotIn('pending=params', before_guard)
        self.assertNotIn('recruitClass(', before_guard)
        for view in hidden_views:
            self.assertNotIn(f"view==='{view}'", before_guard, view)

    def test_invented_player_ids_do_not_reuse_old_ranges(self):
        old_pids = set(range(50001, 50065)) | set(range(60001, 60065))
        old_ext = set(range(700001, 700065)) | set(range(800001, 800065))

        careers = load_js_assignment(self.site / 'bundle-careers.js')[1]
        pids = {r[0] for r in careers}
        self.assertTrue(pids)
        self.assertEqual(pids & old_pids, set())
        for cid in demo.DEFAULT_COMPARE_IDS:
            self.assertIn(cid, pids)
            self.assertNotIn(cid, old_pids)

        p_fields = self.data['nba']['players'][0]
        nba_ids = {dict(zip(p_fields, r))['nba_id'] for r in self.data['nba']['players'][1]}
        self.assertEqual(nba_ids & old_ext, set())

        sc = {k: i for i, k in enumerate(self.data['scoutColumns'])}
        college_ids = set()
        for tid, _ in self.data['home']['schools']:
            prog = load_js_assignment(self.site / f'program-{tid}.js')
            college_ids.update(r[sc['athlete_id']] for r in prog['roster'])
        self.assertTrue(college_ids)
        self.assertEqual(college_ids & old_ext, set())

        # Team IDs and codes remain unchanged so saved teams continue to work.
        self.assertEqual(sorted(tid for tid, _ in self.data['home']['schools']), list(range(9001, 9009)))
        self.assertEqual({t[0] for t in self.data['home']['clubs']}, {'HBR', 'BCH', 'FRG', 'MRN', 'CYN', 'RVR', 'PKW', 'SLV'})

    def test_college_footer_matches_data(self):
        self.assertNotIn('one college season', self.index)
        self.assertIn('Team game history covers one season', self.index)
        self.assertIn('player histories go back further', self.index)
        careers = load_js_assignment(self.site / 'bundle-careers.js')[1]
        college_seasons = {r[2] for r in careers if r[3] == 'College'}
        self.assertTrue(any(y < demo.CURRENT_SEASON for y in college_seasons))

    def test_demo_hides_nba_photo_count(self):
        self.assertNotIn('Photos:', self.index)
        self.assertIn('Select a player for shot mix, game logs and comparison. + includes other teams.', self.index)

    def test_demo_college_label_and_print_and_lineup_styles(self):
        self.assertEqual(self.data['home']['collegeLabel'], 'Sample College')
        self.assertIn("data.home.collegeLabel||'NCAA Division I'", self.index)
        self.assertIn('.teamLine button{border:0;padding:0;text-align:left;display:inline-flex;align-items:center}', self.index)
        print_block = self.index.split('@media print{', 1)[1].split('\n}', 1)[0]
        self.assertIn(':root[data-theme=dark]{color-scheme:light;--page:#fff;--text:#10222c;--dim:#4d616c;', print_block)
        self.assertIn('header,.pageActions{display:none!important}', print_block)

    def test_demo_browser_print_lineups_and_college_label(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright not installed')
        url = (self.site / 'index.html').as_uri()
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={'width': 1280, 'height': 900})
            page.set_default_timeout(8000)
            page.goto(url)
            page.wait_for_function("() => !document.body.classList.contains('booting')")
            page.wait_for_selector('#collegeLeaders button')

            # Dark-mode print uses the light palette and hides header + page actions.
            page.click('#theme')
            page.emulate_media(media='print')
            regular = page.evaluate("""() => ({
                bg: getComputedStyle(document.body).backgroundColor,
                fg: getComputedStyle(document.body).color,
                hdr: getComputedStyle(document.querySelector('header')).display,
                actions: getComputedStyle(document.querySelector('.pageActions')).display,
            })""")
            self.assertEqual(regular, {'bg': 'rgb(255, 255, 255)', 'fg': 'rgb(16, 34, 44)', 'hdr': 'none', 'actions': 'none'})
            page.emulate_media(media='screen')
            page.locator('#collegeLeaders button').first.click()
            page.wait_for_selector('#modal[open]')
            page.click('#filmLog summary')
            page.wait_for_selector('#makeBrief:not([disabled])')
            page.click('#makeBrief')
            page.wait_for_selector('#filmBrief[open]')
            page.emulate_media(media='print')
            brief_p = page.evaluate("() => getComputedStyle(document.querySelector('#filmBrief p')).color")
            self.assertEqual(brief_p, 'rgb(77, 97, 108)')
            page.emulate_media(media='screen')
            page.keyboard.press('Escape')
            page.keyboard.press('Escape')
            page.click('#theme')

            # Compare teams and standings label invented schools Sample College, not NCAA Division I.
            page.click('#peerTable summary')
            page.wait_for_selector('#peerGroup')
            peer_text = page.locator('#peerTable').inner_text()
            self.assertIn('Sample College', peer_text)
            self.assertNotIn('NCAA Division I', peer_text)
            page.goto(url + '#standings=college:all')
            page.wait_for_selector('#standingsConference')
            self.assertEqual(page.locator('h1').inner_text(), 'Sample College standings')
            self.assertNotIn('NCAA Division I', page.locator('#standingsView').inner_text())

            # NBA team lineup names flow inline instead of stacking one per line.
            page.goto(url + '#team=nba:HBR')
            page.wait_for_selector('#units .teamLine button')
            tops = page.locator('#units .teamLine').first.locator('button').evaluate_all(
                'bs => [getComputedStyle(bs[0]).display, new Set(bs.map(b => Math.round(b.getBoundingClientRect().top))).size]'
            )
            self.assertEqual(tops[0], 'inline-flex')
            self.assertLess(tops[1], 5)
            browser.close()

    def test_demo_phone_lineups_flow_inline(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright not installed')
        url = (self.site / 'index.html').as_uri()
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={'width': 390, 'height': 844})
            page.set_default_timeout(8000)
            page.goto(url + '#team=nba:HBR')
            page.wait_for_selector('#units .teamLine button')
            page.wait_for_selector('#tandems .teamLine button')
            for theme in ('light', 'dark'):
                page.evaluate('t => { document.documentElement.dataset.theme = t; }', theme)
                self.assertEqual(page.evaluate('Math.max(0, document.documentElement.scrollWidth - innerWidth)'), 0, theme)
                for sel, expected_count in (('#units .teamLine', 5), ('#tandems .teamLine', 2)):
                    rows = page.locator(sel).evaluate_all('''rows => rows.map(row => {
                        const bs = [...row.querySelectorAll('button')].map(b => {
                            const r = b.getBoundingClientRect();
                            return {top: Math.round(r.top), bottom: Math.round(r.bottom), left: r.left, right: r.right, h: r.height};
                        });
                        const lines = new Set(bs.map(b => b.top)).size;
                        const minH = Math.min(...bs.map(b => b.h));
                        let minHGap = Infinity, minVGap = Infinity;
                        for (let i = 1; i < bs.length; i++) {
                            if (bs[i].top === bs[i - 1].top) minHGap = Math.min(minHGap, bs[i].left - bs[i - 1].right);
                            else minVGap = Math.min(minVGap, bs[i].top - bs[i - 1].bottom);
                        }
                        return {count: bs.length, lines, minH, minHGap, minVGap};
                    })''')
                    self.assertTrue(rows, (theme, sel))
                    for info in rows:
                        self.assertEqual(info['count'], expected_count, (theme, sel, info))
                        self.assertLess(info['lines'], expected_count, (theme, sel, info))
                        self.assertGreaterEqual(info['minH'], 24, (theme, sel, info))
                        if info['minHGap'] is not None:
                            self.assertGreaterEqual(info['minHGap'], 4, (theme, sel, info))
                        if info['minVGap'] is not None:
                            self.assertGreaterEqual(info['minVGap'], 0, (theme, sel, info))
            browser.close()

    def test_demo_nba_lab_pins_clear_on_mode_change(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright not installed')
        url = (self.site / 'index.html').as_uri()
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={'width': 1280, 'height': 900})
            page.set_default_timeout(8000)
            page.goto(url)
            page.wait_for_function("() => !document.body.classList.contains('booting')")
            page.click('#nba')
            page.wait_for_selector('#nbaTable tbody button')
            player_name = page.locator('#nbaTable tbody button').first.inner_text()
            page.locator('#nbaTable tbody button').first.click()
            page.wait_for_selector('#nbaCard[open]')
            page.get_by_role('button', name='Compare season +').click()
            self.assertTrue(page.is_visible('#nbaPins'))
            self.assertIn(player_name, page.inner_text('#nbaPins'))

            # Switching to Teams clears player pins so players and teams cannot mix.
            page.select_option('#nbaMode', 'teams')
            page.wait_for_selector('#nbaTable tbody button')
            self.assertFalse(page.is_visible('#nbaPins'))

            team_name = page.locator('#nbaTable tbody button').first.inner_text()
            page.locator('#nbaTable tbody button').first.click()
            page.wait_for_selector('#nbaCard[open]')
            page.get_by_role('button', name='Compare season +').click()
            self.assertTrue(page.is_visible('#nbaPins'))
            pins_text = page.inner_text('#nbaPins')
            self.assertIn(team_name, pins_text)
            self.assertNotIn(player_name, pins_text)

            # Switching to Lineups clears team pins.
            page.select_option('#nbaMode', 'lineups')
            page.wait_for_selector('#nbaTable tbody button')
            self.assertFalse(page.is_visible('#nbaPins'))

            # Switching back to Players keeps pins clear.
            page.select_option('#nbaMode', 'players')
            page.wait_for_selector('#nbaTable tbody button')
            self.assertFalse(page.is_visible('#nbaPins'))
            browser.close()

    def test_demo_copy_game_link_preserves_game_id(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright not installed')
        url = (self.site / 'index.html').as_uri()
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={'width': 1280, 'height': 900})
            page.set_default_timeout(8000)
            for team_hash in ('#team=college:9001', '#team=nba:HBR'):
                page.goto(url + team_hash)
                page.wait_for_selector('#form a[href*="&game="]')
                self.assertEqual(page.inner_text('#copyTeam'), 'Copy team link')
                game_link = page.locator('#form a[href*="&game="]').first
                expected_hash = game_link.get_attribute('href')
                self.assertIn('&game=', expected_hash)
                game_link.click()
                page.wait_for_selector('#linkedGame table')
                self.assertEqual(page.inner_text('#copyTeam'), 'Copy game link')
                page.click('#copyTeam')
                copied = page.input_value('#teamLink')
                self.assertTrue(copied.endswith(expected_hash), (copied, expected_hash))
                page.locator('#linkedGame > a[href^="#team="]').click()
                page.wait_for_function("() => !document.querySelector('#linkedGame')")
                self.assertEqual(page.inner_text('#copyTeam'), 'Copy team link')
                page.click('#copyTeam')
                self.assertTrue(page.input_value('#teamLink').endswith(team_hash))
            browser.close()

    def test_demo_lineup_dialog_title_plain_text_and_buttons_below(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright not installed')
        url = (self.site / 'index.html').as_uri()
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={'width': 390, 'height': 844})
            page.set_default_timeout(8000)
            page.goto(url)
            page.wait_for_function("() => !document.body.classList.contains('booting')")
            page.click('#nba')
            page.select_option('#nbaMode', 'lineups')
            page.wait_for_selector('#nbaTable tbody button')
            expected_name = page.locator('#nbaTable tbody button').first.inner_text()
            page.locator('#nbaTable tbody button').first.click()
            page.wait_for_selector('#nbaCard[open]')
            self.assertEqual(page.locator('#nbaCardTitle button').count(), 0)
            self.assertEqual(page.locator('#nbaCardTitle a').count(), 0)
            self.assertEqual(page.inner_text('#nbaCardTitle'), expected_name)
            title_h = page.locator('#nbaCardTitle').bounding_box()['height']
            self.assertLess(title_h, 200)
            player_buttons = page.locator('#nbaCard > .row').last.locator('button')
            self.assertEqual(player_buttons.count(), 5)
            self.assertTrue(page.eval_on_selector('#nbaCard', 'el => el.scrollWidth <= el.clientWidth'))
            # Team dialog title still links to its team page.
            page.keyboard.press('Escape')
            page.select_option('#nbaMode', 'teams')
            page.wait_for_selector('#nbaTable tbody button')
            page.locator('#nbaTable tbody button').first.click()
            page.wait_for_selector('#nbaCard[open]')
            self.assertEqual(page.locator('#nbaCardTitle a[href^="#team=nba:"]').count(), 1)
            browser.close()

    def test_supplement_tests_skip_without_media_index(self):
        from unittest.mock import patch
        import current
        import dev
        try:
            from tests import test_supplement
        except ImportError:
            import test_supplement

        six = (
            'test_second_day_builds_without_code_changes',
            'test_postseason_boards_need_no_summary_and_do_not_extend_rounded_day',
            'test_totals_already_including_the_day_are_not_added_twice',
            'test_postseason_cannot_move_cutoff_duplicate_players_or_displace_lineups',
            'test_lineups_keep_the_historical_group_limit',
            'test_build_upgrades_its_own_copy_of_an_older_archive',
        )

        class EnteredBody(Exception):
            pass

        def entered(*args, **kwargs):
            raise EnteredBody()

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch.object(dev, 'ROOT', root), \
                 patch.object(current, 'build', entered), \
                 patch.object(dev, 'readonly', entered), \
                 patch.object(test_supplement.SupplementDays, 'add_day', entered), \
                 patch.object(test_supplement.SupplementDays, 'replace_parquet', entered):
                for name in six:
                    with self.subTest(media=False, test=name):
                        case = test_supplement.SupplementDays(name)
                        with self.assertRaises(unittest.SkipTest):
                            getattr(case, name)()

            media_index = root / 'media/2027/index.json'
            media_index.parent.mkdir(parents=True)
            media_index.write_text('{}', encoding='utf8')
            with patch.object(dev, 'ROOT', root), \
                 patch.object(current, 'build', entered), \
                 patch.object(dev, 'readonly', entered), \
                 patch.object(test_supplement.SupplementDays, 'add_day', entered), \
                 patch.object(test_supplement.SupplementDays, 'replace_parquet', entered):
                for name in six:
                    with self.subTest(media=True, test=name):
                        case = test_supplement.SupplementDays(name)
                        with self.assertRaises(EnteredBody):
                            getattr(case, name)()


if __name__ == '__main__':
    unittest.main()
