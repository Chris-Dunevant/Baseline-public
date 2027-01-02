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

    def test_college_usage_and_pts100_match_box_estimates(self):
        """College roster usage % and points/100 match the Methods minutes-estimated box formula."""
        sc = {k: i for i, k in enumerate(self.data['scoutColumns'])}
        for tid, school_name in self.data['home']['schools']:
            prog = load_js_assignment(self.site / f'program-{tid}.js')
            by_player = defaultdict(lambda: [0.0, 0.0, 0.0, 0.0])  # p_plays, est_team_plays, pts, est_poss
            for own, opp in prog['boxes'].values():
                ot, oppt = own['totals'], opp['totals']
                team_secs = sum(p[2] for p in own['players'])
                team_used = ot['fga'] + 0.475 * ot['fta'] + ot['tov']
                poss = (
                    (ot['fga'] + 0.475 * ot['fta'] + ot['tov'] - ot['orb'])
                    + (oppt['fga'] + 0.475 * oppt['fta'] + oppt['tov'] - oppt['orb'])
                ) / 2.0
                for p in own['players']:
                    frac = 5.0 * p[2] / team_secs
                    acc = by_player[p[0]]
                    acc[0] += p[10] + 0.475 * p[14] + p[8]  # fga + 0.475 * fta + tov
                    acc[1] += team_used * frac
                    acc[2] += p[3]
                    acc[3] += poss * frac
            for r in prog['roster']:
                aid = r[sc['athlete_id']]
                p_plays, est_team_plays, pts, est_poss = by_player[aid]
                expected_usg = round(100.0 * p_plays / est_team_plays, 1)
                expected_pts100 = round(100.0 * pts / est_poss, 1)
                self.assertEqual(r[sc['usage_pct']], expected_usg, f"{school_name} / {r[sc['name']]}")
                self.assertEqual(r[sc['pts100']], expected_pts100, f"{school_name} / {r[sc['name']]}")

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

        # Unsupported tabs are hidden in the demo HTML; Methods and definitions stays accessible.
        for hidden_id in ('paths', 'archive', 'scout', 'recruiting', 'transfers', 'quality'):
            self.assertRegex(self.index, rf'id="{hidden_id}"[^>]*\bhidden\b', hidden_id)
        self.assertIn('<footer><a id="methods" href="#view=methods">Methods and definitions</a>', self.index)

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
        hidden_views = ('scout', 'recruiting', 'transfers', 'quality', 'archive')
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
        self.assertIn('Select a player for shot mix, game logs and comparison.', self.index)
        self.assertNotIn('+ includes other teams.', self.index)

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

    def test_saved_storage_list_covers_all_js_writes(self):
        scripts = '\n'.join(re.findall(r'<script>(.*?)</script>', self.index, re.S))
        self.assertIn('<span id="savedItems"></span>', self.index)
        block = re.search(r'const savedStorage=\[(.*?)\];', scripts, re.S)
        self.assertIsNotNone(block)
        exact, patterns = set(), []
        for entry in re.finditer(r"\['([^']+)',\[([^\]]+)\]\]", block.group(1)):
            for token in re.finditer(r"'([^']+)'|/([^/]+)/", entry.group(2)):
                if token.group(1):
                    exact.add(token.group(1))
                else:
                    patterns.append(re.compile(token.group(2)))
        self.assertTrue(exact and patterns)
        owns = lambda k: k in exact or any(p.search(k) for p in patterns)

        # Direct property or bracket writes to storage would bypass setItem checks.
        self.assertEqual(
            re.findall(r'\b(?:localStorage|sessionStorage)\s*(?:\[[^\]]+\]|\.[A-Za-z_$][\w$]*)\s*=(?!=)', scripts),
            [],
        )

        # Grep every storage.setItem call in the page JS and resolve its key(s).
        written = set()
        for m in re.finditer(r'\b(?:localStorage|sessionStorage)\.setItem\(\s*([^,\n]+),', scripts):
            expr = m.group(1).strip()
            if re.fullmatch(r"['\"][^'\"]+['\"]", expr):
                written.add(expr[1:-1])
            elif expr == "'pathways.'+key":
                # Helper save(key, value) in createTeamHome / teamFinder.
                start = scripts.index('function teamFinder(')
                end = scripts.index('function createScoutBoard(')
                home_js = scripts[start:end]
                for call in re.finditer(r'(?<!function )(?<!\.)\bsave\(\s*([^,\n]+),', home_js):
                    arg = call.group(1).strip()
                    if re.fullmatch(r"['\"][^'\"]+['\"]", arg):
                        written.add('pathways.' + arg[1:-1])
                    elif arg in ('el.id', 'select.id'):
                        written.update(('pathways.homeCollege', 'pathways.homeNBA'))
                    else:
                        self.fail(f'Unrecognized home save() key: {arg}')
            elif re.fullmatch(r'[A-Za-z_$][\w$]*', expr):
                decls = re.findall(rf'\bconst\s+{re.escape(expr)}\s*=\s*([^;,\n]+)', scripts[:m.start()])
                self.assertTrue(decls, f'Could not resolve storage key variable {expr}')
                rhs = decls[-1].strip()
                if re.fullmatch(r"['\"][^'\"]+['\"]", rhs):
                    written.add(rhs[1:-1])
                elif rhs == "'baseline.layout.v1.'+league":
                    written.update(('baseline.layout.v1.college', 'baseline.layout.v1.nba'))
                elif rhs == "'baseline.film.v1.'+key(r)":
                    written.add('baseline.film.v1.2026:810001:9001')
                else:
                    self.fail(f'Unrecognized storage key initializer for {expr}: {rhs}')
            else:
                self.fail(f'Unrecognized storage.setItem key expression: {expr}')

        self.assertTrue(written)
        for key in sorted(written):
            self.assertTrue(owns(key), f'Storage key written by JS is missing from savedStorage: {key}')
        for key in sorted(exact):
            self.assertIn(key, written, f'Unused exact key in savedStorage: {key}')
        for foreign in ('baseline.other', 'pathways.preferences', 'baseline.film.v1.other', 'baseline.layout.v1.other'):
            self.assertFalse(owns(foreign), f'Foreign key must not match savedStorage: {foreign}')

    def test_clear_saved_data_from_the_footer(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright not installed')
        url = (self.site / 'index.html').as_uri()
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            for theme in ('light', 'dark'):
                page = browser.new_page(viewport={'width': 390, 'height': 844}, color_scheme=theme)
                page.set_default_timeout(8000)
                page.goto(url)
                page.wait_for_selector('#collegeLeaders button')
                # Write every storage key through the real UI (plus scouting board key which is hidden in demo).
                page.click('#theme')
                page.select_option('#homeCollege', '9002')
                page.wait_for_selector('#collegeLeaders button')
                page.click('#teamFinder summary')
                page.click('#favoriteTeam')
                page.click('#customizeTeam summary')
                page.fill('#layoutName', 'My College')
                page.click('#saveLayout')
                page.locator('#collegeLeaders button').first.click()
                page.wait_for_selector('#modal[open]')
                page.click('#filmLog summary')
                page.fill('#filmNote', 'Check spacing')
                page.keyboard.press('Escape')
                page.click('#homePro')
                page.wait_for_selector('#shotLoad button')
                page.select_option('#homeNBA', 'BCH')
                page.wait_for_selector('#shotLoad button')
                page.click('#customizeTeam summary')
                page.fill('#layoutName', 'My NBA')
                page.click('#saveLayout')
                page.click('#compare')
                page.wait_for_selector('#lines tbody tr')
                page.click('#saveCompare')
                page.goto(url + '#team=college:9001')
                page.wait_for_selector('#collegeLeaders button')
                page.evaluate("""() => {
                    localStorage.setItem('baseline.scout.v1', '{"pins":[]}');
                    localStorage.setItem('baseline.other', 'keep1');
                    localStorage.setItem('pathways.preferences', 'keep2');
                    localStorage.setItem('another.site', 'keep3');
                }""")
                keys_before = set(page.evaluate('Object.keys(localStorage)'))
                expected_site_keys = {
                    'baseline.theme', 'baseline.layout.v1.college', 'baseline.layout.v1.nba',
                    'pathways.league', 'pathways.homeCollege', 'pathways.homeNBA',
                    'pathways.recent', 'pathways.favorites', 'pathways.comparison', 'baseline.scout.v1',
                }
                self.assertTrue(expected_site_keys <= keys_before, (theme, expected_site_keys - keys_before))
                film_keys = [k for k in keys_before if re.fullmatch(r'baseline\.film\.v1\.\d+:\d+:\d+', k)]
                self.assertEqual(len(film_keys), 1, (theme, keys_before))
                self.assertTrue(page.is_visible('#methods'))
                self.assertFalse(page.is_visible('#definitions'))
                methods_link = page.locator('#methods')
                methods_link.focus()
                page.keyboard.press('Enter')
                page.wait_for_selector('#definitions:visible')
                self.assertIn('private film notes', page.inner_text('#savedItems'))
                clear = page.locator('#clearSaved')
                self.assertGreaterEqual(clear.bounding_box()['height'], 44)
                self.assertEqual(page.evaluate('document.documentElement.scrollWidth-innerWidth'), 0)
                # Declining keeps everything; notes cannot be recovered.
                page.once('dialog', lambda d: d.dismiss())
                clear.press('Enter')
                self.assertIsNotNone(page.evaluate('k => localStorage.getItem(k)', film_keys[0]))
                page.once('dialog', lambda d: d.accept())
                with page.expect_navigation():
                    clear.press('Enter')
                page.wait_for_selector('#definitions:visible')
                self.assertEqual(
                    sorted(page.evaluate('Object.keys(localStorage)')),
                    ['another.site', 'baseline.other', 'pathways.preferences'],
                )
                self.assertEqual(page.inner_text('#clearStatus'), 'Saved data cleared.')
                self.assertTrue(page.is_visible('#clearStatus'))
                self.assertEqual(page.get_attribute('html', 'data-theme'), theme)
                page.close()
            browser.close()

    def test_scroll_restores_on_reload_and_back(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright not installed')
        url = (self.site / 'index.html').as_uri()
        with sync_playwright() as pw:
            names = ['chromium'] + (['webkit'] if Path(pw.webkit.executable_path).exists() else [])
            for name in names:
                browser = getattr(pw, name).launch()
                page = browser.new_page(viewport={'width': 390, 'height': 844})
                page.set_default_timeout(8000)
                settle = '() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))'

                # Fresh game opened by link lands at the top of its box score.
                page.goto(url + '#view=nba')
                page.wait_for_selector('#nbaTable tbody button')
                page.locator('#nbaTable tbody button').first.click()
                page.wait_for_selector('#nbaCard[open]')
                page.locator('#nbaCard button[data-games]').click()
                page.wait_for_selector('#nbaGames a[href*="&game="]')
                page.locator('#nbaGames a[href*="&game="]').first.click()
                page.wait_for_selector('#linkedGame table')
                page.evaluate(settle)
                top = page.locator('#linkedGame').bounding_box()['y']
                self.assertLessEqual(abs(top), 2, (name, 'open top', top))

                # Back, Forward and Reload on the game page keep visitor scroll (immediate link click saves before leaving).
                page.evaluate('window.scrollTo(0, 260)')
                page.locator('#homeConf a').click()
                page.wait_for_selector('#standings tbody tr')
                page.go_back()
                page.wait_for_selector('#linkedGame table')
                page.evaluate(settle)
                self.assertAlmostEqual(page.evaluate('window.scrollY'), 260, delta=5, msg=(name, 'game back'))

                page.go_back()
                page.wait_for_selector('#nbaTable tbody button')
                page.go_forward()
                page.wait_for_selector('#linkedGame table')
                page.evaluate(settle)
                self.assertAlmostEqual(page.evaluate('window.scrollY'), 260, delta=5, msg=(name, 'game forward'))

                page.reload()
                page.wait_for_selector('#linkedGame table')
                page.evaluate(settle)
                self.assertAlmostEqual(page.evaluate('window.scrollY'), 260, delta=5, msg=(name, 'game reload'))

                # Forward to a game when #kicker sits above the viewport on NBA Lab and wraps onto a second line on the game page.
                game_hash = page.evaluate('location.hash')
                page.goto(url + '#view=nba')
                page.wait_for_selector('#nbaTable tbody button')
                kicker_y = page.evaluate("Math.ceil(document.querySelector('#kicker').getBoundingClientRect().bottom + window.scrollY)")
                page.evaluate(f'window.scrollTo(0, {kicker_y})')
                page.wait_for_timeout(220)
                page.goto(url + game_hash)
                page.wait_for_selector('#linkedGame table')
                page.evaluate(settle)
                page.evaluate(f'window.scrollTo(0, {kicker_y})')
                page.locator('#homeConf a').click()
                page.wait_for_selector('#standings tbody tr')
                page.go_back()
                page.wait_for_selector('#linkedGame table')
                page.evaluate(settle)
                page.go_back()
                page.wait_for_selector('#nbaTable tbody button')
                page.evaluate(settle)
                page.go_forward()
                page.wait_for_selector('#linkedGame table')
                page.evaluate(settle)
                self.assertAlmostEqual(page.evaluate('window.scrollY'), kicker_y, delta=5, msg=(name, 'game forward scroll anchor'))

                # Reload and Back on Players, NBA Lab, NBA team and NBA standings.
                for h, sel, y in (
                    ('#view=compare', '#lines tbody tr', 280),
                    ('#view=nba', '#nbaTable tbody button', 280),
                    ('#team=nba:HBR', '#shotLoad button', 320),
                    ('#standings=nba:eastern-conference', '#standings tbody tr', 160),
                ):
                    page.goto(url + h)
                    page.wait_for_selector(sel)
                    page.evaluate(f'window.scrollTo(0, {y})')
                    page.wait_for_timeout(220)
                    page.reload()
                    page.wait_for_selector(sel)
                    page.evaluate(settle)
                    self.assertAlmostEqual(page.evaluate('window.scrollY'), y, delta=5, msg=(name, h, 'reload'))

                    # Leave without scrolling away, then press Back.
                    away = '#team=college:9001' if not h.startswith('#team=college') else '#view=compare'
                    page.goto(url + away)
                    page.wait_for_selector('#collegeLeaders button' if away.startswith('#team') else '#lines tbody tr')
                    page.go_back()
                    page.wait_for_selector(sel)
                    page.evaluate(settle)
                    self.assertAlmostEqual(page.evaluate('window.scrollY'), y, delta=5, msg=(name, h, 'back'))

                # Visitor who scrolls during a slow load is not pulled back.
                page.goto(url + '#view=compare')
                page.wait_for_selector('#lines tbody tr')
                page.evaluate('window.scrollTo(0, 280)')
                page.wait_for_timeout(220)
                page.add_init_script("""(() => {
                    const set = Object.getOwnPropertyDescriptor(HTMLScriptElement.prototype, 'src').set;
                    Object.defineProperty(HTMLScriptElement.prototype, 'src', {
                        set(v) {
                            if (String(v).includes('bundle-careers')) setTimeout(() => set.call(this, v), 350);
                            else set.call(this, v);
                        }
                    });
                })()""")
                page.reload()
                page.wait_for_selector('#loadStatus:not([hidden])')
                page.mouse.wheel(0, 120)
                page.wait_for_selector('#lines tbody tr')
                page.evaluate(settle)
                self.assertLess(page.evaluate('window.scrollY'), 50, (name, 'slow load scroll canceled'))
                browser.close()

    def test_film_brief_keeps_tab_focus_inside_dialog(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright not installed')
        url = (self.site / 'index.html').as_uri()
        with sync_playwright() as pw:
            names = ['chromium'] + (['webkit'] if Path(pw.webkit.executable_path).exists() else [])
            for name in names:
                browser = getattr(pw, name).launch()
                page = browser.new_page(viewport={'width': 390, 'height': 844})
                page.set_default_timeout(8000)
                page.goto(url + '#team=college:9001')
                page.wait_for_selector('#collegeLeaders button')
                page.locator('#collegeLeaders button').first.click()
                page.wait_for_selector('#modal[open]')
                page.click('#filmLog summary')
                page.wait_for_selector('#makeBrief:not([disabled])')
                page.locator('#makeBrief').focus()
                page.keyboard.press('Enter')
                page.wait_for_selector('#filmBrief[open]')
                for key, count in (('Tab', 8), ('Shift+Tab', 8)):
                    seen_in_brief = []
                    body_run = 0
                    for step in range(count):
                        page.keyboard.press(key)
                        state = page.evaluate("() => ({tag: document.activeElement?.tagName, dialog: document.activeElement?.closest('dialog[open]')?.id || '', text: document.activeElement?.textContent?.trim()?.slice(0, 20) || ''})")
                        if state['tag'] == 'BODY':
                            body_run += 1
                            self.assertLessEqual(body_run, 1, (name, key, step, 'stuck on BODY'))
                        else:
                            body_run = 0
                            self.assertEqual(state['dialog'], 'filmBrief', (name, key, step, state))
                            seen_in_brief.append(state['text'])
                    self.assertIn('Close ×', seen_in_brief, (name, key, seen_in_brief))
                    self.assertIn('Print / PDF', seen_in_brief, (name, key, seen_in_brief))
                page.keyboard.press('Escape')
                self.assertFalse(page.evaluate("() => document.querySelector('#filmBrief').open"))
                self.assertTrue(page.evaluate("() => document.querySelector('#modal').open"))
                self.assertEqual(page.evaluate("() => document.activeElement?.id"), 'makeBrief', name)
                browser.close()

    def test_failed_lineups_leave_no_old_chart_and_players_recover(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright not installed')
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={'width': 390, 'height': 844})
            page.set_default_timeout(8000)
            page.goto((self.site / 'index.html').as_uri() + '#view=nba')
            page.wait_for_selector('#nbaChart circle')
            # A page opened from disk cannot have its requests stopped, so the script asks for a file that is missing.
            page.evaluate("""() => {
                const src = Object.getOwnPropertyDescriptor(HTMLScriptElement.prototype, 'src');
                Object.defineProperty(HTMLScriptElement.prototype, 'src', {...src,
                    set(v) { src.set.call(this, /nba-\\d+\\.js/.test(v) ? 'missing.js' : v); }});
            }""")
            page.select_option('#nbaMode', 'lineups')
            page.wait_for_selector('#nbaTable[data-error]')
            self.assertEqual(page.locator('#nbaChart circle').count(), 0)
            page.set_viewport_size({'width': 700, 'height': 390})
            page.wait_for_timeout(200)
            self.assertEqual(page.locator('#nbaChart circle').count(), 0)
            self.assertFalse(page.locator('#nbaPages').is_visible())  # Next would show the table before.
            page.select_option('#nbaX', index=2)
            self.assertEqual(page.locator('#nbaChart circle').count(), 0)
            # Asked again: nothing old may come back while the file is on its way.
            page.evaluate("$('nbaSearch').dispatchEvent(new Event('input')); window.onresize()")
            self.assertEqual(page.locator('#nbaChart circle').count(), 0)
            page.select_option('#nbaMode', 'players')
            page.wait_for_selector('#nbaChart circle')
            page.evaluate('window.scrollTo(0, 240)')
            page.wait_for_timeout(400)
            self.assertEqual(page.evaluate('history.state.y'), 240)
            browser.close()

    def test_failed_lineups_retry_recovers_season(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright not installed')
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={'width': 1280, 'height': 800})
            page.set_default_timeout(8000)
            page.goto((self.site / 'index.html').as_uri() + '#view=nba')
            page.wait_for_selector('#nbaChart circle')
            page.evaluate("""() => {
                window._failNba = true;
                const src = Object.getOwnPropertyDescriptor(HTMLScriptElement.prototype, 'src');
                Object.defineProperty(HTMLScriptElement.prototype, 'src', {...src,
                    set(v) { src.set.call(this, window._failNba && /nba-\\d+\\.js/.test(v) ? 'missing.js' : v); }});
            }""")
            page.select_option('#nbaMode', 'lineups')
            page.wait_for_selector('#nbaTable[data-error]')
            self.assertEqual(page.locator('#nbaRanks button').count(), 0)
            retry = page.locator('#nbaTable button', has_text='Retry')
            self.assertEqual(retry.count(), 1)
            page.evaluate('window._failNba = false')
            retry.click()
            page.wait_for_selector('#nbaTable tbody tr')
            self.assertGreater(page.locator('#nbaChart circle').count(), 0)
            self.assertGreater(page.locator('#nbaRanks button').count(), 0)
            self.assertIsNone(page.evaluate("document.querySelector('#nbaTable').dataset.error ?? null"))
            browser.close()

    def test_nba_card_retry_restores_game_log_and_shot_mix(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright not installed')
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={'width': 1280, 'height': 800})
            page.set_default_timeout(8000)
            page.goto((self.site / 'index.html').as_uri() + '#view=nba')
            page.wait_for_selector('#nbaTable tbody button')
            page.evaluate("""() => {
                window._failNba = true;
                const src = Object.getOwnPropertyDescriptor(HTMLScriptElement.prototype, 'src');
                Object.defineProperty(HTMLScriptElement.prototype, 'src', {...src,
                    set(v) { src.set.call(this, window._failNba && /nba-\\d+\\.js/.test(v) ? 'missing.js' : v); }});
            }""")
            page.locator('#nbaTable tbody button').first.click()
            page.wait_for_selector('#nbaCard[open]')
            page.locator('#nbaCard button', has_text='Games & splits').click()
            page.wait_for_function("() => document.querySelector('#nbaGames')?.textContent.includes('unavailable')")
            page.wait_for_function("() => document.querySelector('#shotMix')?.textContent.includes('unavailable')")
            retry = page.locator('#nbaGames button', has_text='Retry')
            self.assertEqual(retry.count(), 1)
            self.assertEqual(page.locator('#shotMix button', has_text='Retry').count(), 1)
            page.evaluate('window._failNba = false')
            retry.click()
            page.wait_for_selector('#nbaGames tbody tr')
            page.wait_for_selector('#shotMix h3')
            self.assertNotIn('unavailable', page.inner_text('#shotMix'))
            browser.close()

    def test_team_page_link_navigation_and_back_focus(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright not installed')
        url = (self.site / 'index.html').as_uri()
        with sync_playwright() as pw:
            names = [n for n in ('chromium', 'webkit', 'firefox') if Path(getattr(pw, n).executable_path).exists()]
            for name in names:
                browser = getattr(pw, name).launch()
                page = browser.new_page(viewport={'width': 1280, 'height': 800})
                page.set_default_timeout(8000)
                # First load must not move focus.
                page.goto(url + '#team=college:9001')
                page.wait_for_selector('#collegeLeaders button')
                self.assertEqual(page.evaluate('document.activeElement.tagName'), 'BODY', name)

                # Controls that stay on the page keep focus on theme and league changes.
                page.locator('#theme').focus()
                page.keyboard.press('Enter')
                self.assertEqual(page.evaluate('document.activeElement.id'), 'theme', name)
                page.locator('#homePro').focus()
                page.keyboard.press('Enter')
                page.wait_for_selector('#shotLoad button')
                self.assertEqual(page.evaluate('document.activeElement.id'), 'homePro', name)
                page.locator('#homeSchool').focus()
                page.keyboard.press('Enter')
                page.wait_for_selector('#collegeLeaders button')
                self.assertEqual(page.evaluate('document.activeElement.id'), 'homeSchool', name)

                # Conference standings link -> heading; Back -> standings link.
                st = page.locator('#homeConf a')
                st.focus()
                page.keyboard.press('Enter')
                page.wait_for_selector('#standings tbody tr')
                self.assertEqual(page.evaluate('document.activeElement.tagName'), 'H1', name)
                page.go_back()
                page.wait_for_selector('#collegeLeaders button')
                self.assertTrue(page.evaluate("!!document.activeElement?.closest('#homeConf a')"), name)

                # Opponent link inside #linkedGame -> heading; Back -> opponent link (or #linkedGame).
                page.goto(url + '#team=nba:HBR&game=D4026053')
                page.wait_for_selector('#linkedGame a[href="#team=nba:BCH"]')
                opp = page.locator('#linkedGame a[href="#team=nba:BCH"]').first
                opp.focus()
                page.keyboard.press('Enter')
                page.wait_for_function("() => document.querySelector('h1')?.textContent.includes('Birchwood')")
                self.assertEqual(page.evaluate('document.activeElement.tagName'), 'H1', name)
                page.go_back()
                page.wait_for_selector('#linkedGame a[href="#team=nba:BCH"]')
                self.assertTrue(
                    page.evaluate("() => document.activeElement?.getAttribute('href') === '#team=nba:BCH' || document.activeElement?.id === 'linkedGame'"),
                    name,
                )

                # If the visitor moves focus while a team loads, focus stays where they put it.
                page.goto(url + '#team=college:9001&game=6026053')
                page.wait_for_selector('#linkedGame a[href="#team=college:9002"]')
                page.evaluate("""() => {
                    const src = Object.getOwnPropertyDescriptor(HTMLScriptElement.prototype, 'src');
                    Object.defineProperty(HTMLScriptElement.prototype, 'src', {...src,
                        set(v) {
                            if (String(v).includes('program-9002')) setTimeout(() => src.set.call(this, v), 250);
                            else src.set.call(this, v);
                        }});
                }""")
                page.locator('#linkedGame a[href="#team=college:9002"]').first.focus()
                page.keyboard.press('Enter')
                page.locator('#siteSearch').focus()
                page.wait_for_function("() => document.querySelector('h1')?.textContent.includes('Bayview') && document.querySelector('#collegeLeaders button')")
                self.assertEqual(page.evaluate('document.activeElement.id'), 'siteSearch', name)
                browser.close()

    def test_fresh_team_from_game_opens_at_top_while_back_and_reload_keep_scroll(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright not installed')
        url = (self.site / 'index.html').as_uri()
        with sync_playwright() as pw:
            names = ['chromium'] + (['webkit'] if Path(pw.webkit.executable_path).exists() else [])
            for name in names:
                browser = getattr(pw, name).launch()
                page = browser.new_page(viewport={'width': 390, 'height': 844})
                page.set_default_timeout(8000)
                settle = '() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))'

                # NBA game box opens at #linkedGame; following opponent opens opponent at scrollY = 0.
                page.goto(url + '#team=nba:HBR&game=D4026053')
                page.wait_for_selector('#linkedGame a[href="#team=nba:BCH"]')
                page.evaluate(settle)
                game_y = page.evaluate('Math.floor(window.scrollY)')
                self.assertGreater(game_y, 200, (name, 'game open scroll', game_y))

                page.locator('#linkedGame a[href="#team=nba:BCH"]').first.click()
                page.wait_for_function("() => document.querySelector('h1')?.textContent.includes('Birchwood')")
                page.evaluate(settle)
                self.assertEqual(page.evaluate('Math.floor(window.scrollY)'), 0, (name, 'nba opp top'))

                # Back restores the game box scroll position; reload keeps it too.
                page.go_back()
                page.wait_for_selector('#linkedGame table')
                page.evaluate(settle)
                self.assertAlmostEqual(page.evaluate('window.scrollY'), game_y, delta=5, msg=(name, 'back to game'))
                page.reload()
                page.wait_for_selector('#linkedGame table')
                page.evaluate(settle)
                self.assertAlmostEqual(page.evaluate('window.scrollY'), game_y, delta=5, msg=(name, 'reload game'))

                # Cached college opponent from a college game box also opens at scrollY = 0.
                page.goto(url + '#team=college:9002')
                page.wait_for_selector('#collegeLeaders button')
                page.goto(url + '#team=college:9001&game=6026053')
                page.wait_for_selector('#linkedGame a[href="#team=college:9002"]')
                page.evaluate(settle)
                self.assertGreater(page.evaluate('window.scrollY'), 200, (name, 'college game scroll'))
                page.locator('#linkedGame a[href="#team=college:9002"]').first.click()
                page.wait_for_function("() => document.querySelector('h1')?.textContent.includes('Bayview')")
                page.evaluate(settle)
                self.assertEqual(page.evaluate('Math.floor(window.scrollY)'), 0, (name, 'cached college opp top'))
                browser.close()

    def test_back_twice_from_scouting_brief_opponent_closes_all_dialogs_topmost_first(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright not installed')
        url = (self.site / 'index.html').as_uri()
        with sync_playwright() as pw:
            names = ['chromium'] + (['webkit'] if Path(pw.webkit.executable_path).exists() else [])
            for name in names:
                browser = getattr(pw, name).launch()
                page = browser.new_page(viewport={'width': 390, 'height': 844})
                page.set_default_timeout(8000)
                page.goto(url + '#view=nba')
                page.wait_for_selector('#nbaTable tbody button')
                page.click('#home')
                page.wait_for_selector('#collegeLeaders button')
                page.locator('#collegeLeaders button').first.click()
                page.wait_for_selector('#modal[open]')
                page.click('#filmLog summary')
                page.wait_for_selector('#filmLog tbody input[type=checkbox]')
                page.locator('#filmLog tbody input[type=checkbox]').first.check()
                page.click('#makeBrief')
                page.wait_for_selector('#filmBrief[open] ol a.evidenceLink')
                # Opponent link is the second link in the queued game item (date is first).
                page.locator('#filmBrief ol li a.evidenceLink').nth(1).click()
                page.wait_for_selector('#collegeLeaders button')
                self.assertEqual(page.evaluate('[...document.querySelectorAll("dialog[open]")].length'), 0, name)
                # First Back reopens both dialogs with the brief on top.
                page.go_back()
                page.wait_for_selector('#filmBrief[open]')
                self.assertTrue(page.evaluate('document.querySelector("#modal").open'), name)
                self.assertTrue(page.evaluate('document.querySelector("#modal").inert'), name)
                # Record close order for the second Back to NBA Lab.
                page.evaluate("""() => {
                    window._closedOrder = [];
                    const orig = HTMLDialogElement.prototype.close;
                    HTMLDialogElement.prototype.close = function(...a) {
                        window._closedOrder.push(this.id);
                        return orig.apply(this, a);
                    };
                }""")
                page.go_back()
                page.wait_for_selector('#nbaTable tbody button')
                self.assertEqual(page.evaluate('window._closedOrder'), ['filmBrief', 'modal'], name)
                self.assertEqual(page.evaluate('[...document.querySelectorAll("dialog[open]")].length'), 0, name)
                self.assertFalse(page.evaluate('document.querySelector("#modal").inert'), name)
                browser.close()

    def test_reopened_stacked_dialog_behind_profile_stays_usable(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright not installed')
        url = (self.site / 'index.html').as_uri()
        with sync_playwright() as pw:
            names = ['chromium'] + (['webkit'] if Path(pw.webkit.executable_path).exists() else [])
            for name in names:
                browser = getattr(pw, name).launch()
                page = browser.new_page(viewport={'width': 390, 'height': 844})
                page.set_default_timeout(8000)
                page.goto(url + '#view=nba')
                page.wait_for_selector('#nbaTable tbody button')
                page.locator('#nbaTable tbody button').first.click()
                page.wait_for_selector('#nbaCard[open]')
                page.locator('#nbaCard button', has_text='Career profile').click()
                page.wait_for_selector('#profile[open] a.evidenceLink')
                page.locator('#profile a.evidenceLink').first.click()
                page.wait_for_selector('#shotLoad')
                page.go_back()
                page.wait_for_selector('#profile[open]')
                self.assertTrue(page.evaluate("() => document.querySelector('#nbaCard').open"), name)
                self.assertFalse(page.evaluate("() => document.querySelector('#nbaCard').inert"), name)
                page.locator('#profile button', has_text='Close').click()
                page.wait_for_function("() => !document.querySelector('#profile').open")
                self.assertTrue(page.evaluate("() => document.querySelector('#nbaCard').open"), name)
                self.assertFalse(page.evaluate("() => document.querySelector('#nbaCard').inert"), name)
                page.locator('#nbaCard button', has_text='Close').click()
                self.assertFalse(page.evaluate("() => document.querySelector('#nbaCard').open"), name)
                browser.close()

    def test_scroll_save_stops_on_load_error_and_resumes_after_retry(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright not installed')
        url = (self.site / 'index.html').as_uri()
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={'width': 390, 'height': 844})
            page.set_default_timeout(8000)
            page.add_init_script("""(() => {
                window._saveSoonCount = 0;
                window._failCareers = true;
                const origTimeout = window.setTimeout;
                window.setTimeout = function(fn, ms, ...a) {
                    if (ms === 150) window._saveSoonCount++;
                    return origTimeout.call(this, fn, ms, ...a);
                };
                const set = Object.getOwnPropertyDescriptor(HTMLScriptElement.prototype, 'src').set;
                Object.defineProperty(HTMLScriptElement.prototype, 'src', {
                    set(v) {
                        if (window._failCareers && String(v).includes('bundle-careers')) set.call(this, 'missing-careers.js');
                        else set.call(this, v);
                    }
                });
            })()""")
            page.goto(url + '#view=compare')
            page.wait_for_selector('#loadStatus button')
            # Let any already-queued timer fire once, then confirm saveSoon stops.
            page.wait_for_timeout(200)
            before = page.evaluate('window._saveSoonCount')
            page.wait_for_timeout(500)
            after = page.evaluate('window._saveSoonCount')
            self.assertEqual(after, before, (before, after))
            self.assertIsNone(page.evaluate('history.state?.y ?? null'))
            # After Retry succeeds, scroll saving resumes and stores y.
            page.evaluate('window._failCareers = false')
            page.click('#loadStatus button')
            page.wait_for_selector('#lines tbody tr')
            page.wait_for_timeout(250)
            self.assertEqual(page.evaluate('history.state?.y'), 0)
            browser.close()

    def test_restricted_history_state_still_starts(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright not installed')
        url = (self.site / 'index.html').as_uri()
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={'width': 390, 'height': 844})
            page.set_default_timeout(8000)
            errors = []
            page.on('pageerror', lambda err: errors.append(str(err)))
            page.add_init_script("""(() => {
                const blocked = () => { throw new DOMException('Blocked', 'SecurityError'); };
                Object.defineProperty(History.prototype, 'state', { get: blocked });
                History.prototype.replaceState = blocked;
                History.prototype.pushState = blocked;
            })()""")
            for h, sel in (
                ('', '#collegeLeaders button'),
                ('#view=nba', '#nbaTable tbody button'),
                ('#view=compare', '#lines tbody tr'),
                ('#standings=college:all', '#standings tbody tr'),
            ):
                page.goto(url + h)
                page.wait_for_selector(sel)
                self.assertFalse(page.evaluate("document.body.classList.contains('booting')"), h)
            self.assertEqual(errors, [])
            browser.close()

    def test_nba_chart_points_keyboard_list(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright not installed')
        url = (self.site / 'index.html').as_uri()
        fmt_num = lambda v: f'{v:.2f}'.rstrip('0').rstrip('.')
        p_fields, p_rows = self.data['nba']['players']
        players_by_name = {dict(zip(p_fields, r))['name']: dict(zip(p_fields, r)) for r in p_rows}
        t_fields, t_rows = self.data['nba']['teams']
        teams_by_name = {dict(zip(t_fields, r))['name']: dict(zip(t_fields, r)) for r in t_rows}
        with sync_playwright() as pw:
            names = ['chromium'] + (['webkit'] if Path(pw.webkit.executable_path).exists() else [])
            for engine in names:
                browser = getattr(pw, engine).launch()
                page = browser.new_page(viewport={'width': 390, 'height': 844})
                page.set_default_timeout(8000)
                page.goto(url + '#view=nba')
                page.wait_for_selector('#nbaChart circle')
                for mode in ('players', 'teams', 'lineups'):
                    if mode != 'players':
                        page.select_option('#nbaMode', mode)
                        page.wait_for_selector('#nbaChart circle')
                    circles = page.locator('#nbaChart circle').count()
                    self.assertGreater(circles, 0, (engine, mode))
                    self.assertEqual(page.locator('#nbaChart circle[tabindex]').count(), 0, (engine, mode))
                    self.assertEqual(page.locator('#nbaChart li button').count(), 0, (engine, mode))
                    summary = page.locator('#nbaChart summary')
                    summary.focus()
                    page.keyboard.press('Enter')
                    page.wait_for_selector('#nbaChart li button')
                    self.assertEqual(page.locator('#nbaChart li button').count(), circles, (engine, mode))
                    first = page.locator('#nbaChart li button').first
                    name = first.inner_text()
                    first_li = page.locator('#nbaChart li').first.inner_text()
                    if mode == 'players':
                        row = players_by_name[name]
                        self.assertIn(f"USG% {fmt_num(row['usage_pct'])}", first_li, (engine, mode, first_li))
                        self.assertIn(f"TS% {fmt_num(row['ts_pct'])}", first_li, (engine, mode, first_li))
                    elif mode == 'teams':
                        row = teams_by_name[name]
                        self.assertIn(f"Off Rtg {fmt_num(row['off_rating'])}", first_li, (engine, mode, first_li))
                        self.assertIn(f"Def Rtg {fmt_num(row['def_rating'])}", first_li, (engine, mode, first_li))
                    first.focus()
                    self.assertIn(name, page.inner_text('#nbaHover'), (engine, mode))
                    self.assertEqual(page.evaluate('Math.max(0, document.documentElement.scrollWidth - innerWidth)'), 0, (engine, mode))
                    # Turning the phone / resizing keeps "Chart points as text" open and keeps focus on the same entry.
                    vb_before = page.locator('#nbaChart svg').get_attribute('viewBox')
                    page.set_viewport_size({'width': 844, 'height': 390})
                    page.wait_for_function('old => document.querySelector("#nbaChart svg")?.getAttribute("viewBox") !== old', arg=vb_before)
                    self.assertTrue(page.evaluate('document.querySelector("#nbaChart details").open'), (engine, mode))
                    self.assertEqual(page.evaluate('document.activeElement?.closest("#nbaChart li button")?.textContent'), name, (engine, mode))
                    self.assertIn(name, page.inner_text('#nbaHover'), (engine, mode))
                    page.set_viewport_size({'width': 390, 'height': 844})
                    page.wait_for_function('old => document.querySelector("#nbaChart svg")?.getAttribute("viewBox") === old', arg=vb_before)
                    self.assertTrue(page.evaluate('document.querySelector("#nbaChart details").open'), (engine, mode))
                    self.assertEqual(page.evaluate('document.activeElement?.closest("#nbaChart li button")?.textContent'), name, (engine, mode))
                    page.keyboard.press('Enter')
                    page.wait_for_selector('#nbaCard[open]')
                    self.assertIn(name, page.inner_text('#nbaCardTitle'), (engine, mode))
                    page.keyboard.press('Escape')
                browser.close()

    def test_small_controls_meet_24px_without_widening_tables(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright not installed')
        url = (self.site / 'index.html').as_uri()
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            for vp in ({'width': 390, 'height': 844}, {'width': 1280, 'height': 800}):
                page = browser.new_page(viewport=vp)
                page.set_default_timeout(8000)
                page.goto(url + '#team=college:9001')
                page.wait_for_selector('#collegeLeaders button')
                page.locator('#collegeLeaders button').first.click()
                page.wait_for_selector('#modal[open]')
                page.click('#filmLog summary')
                page.wait_for_selector('#filmLog tbody input[type=checkbox]')
                boxes = page.locator('#filmLog tbody input[type=checkbox]').evaluate_all(
                    'els => els.map(e => ({w: e.getBoundingClientRect().width, h: e.getBoundingClientRect().height, name: e.getAttribute("aria-label") || ""}))'
                )
                self.assertTrue(boxes, vp)
                for b in boxes:
                    self.assertGreaterEqual(b['w'], 24, (vp, 'checkbox w', b))
                    self.assertGreaterEqual(b['h'], 24, (vp, 'checkbox h', b))
                    self.assertTrue(b['name'].startswith('Queue '), (vp, 'checkbox name', b))
                self.assertEqual(page.get_by_role('checkbox', name=boxes[0]['name']).count(), 1, vp)
                if vp['width'] == 390:
                    self.assertEqual(page.evaluate("""() => {
                        const t = document.querySelector('#filmLog table'), after = t.scrollWidth;
                        t.querySelectorAll('input').forEach(i => { i.style.width = '22px'; });
                        const before = t.scrollWidth;
                        t.querySelectorAll('input').forEach(i => { i.style.width = ''; });
                        return after - before;
                    }"""), 0)

                for h, sel in (('#view=compare', '#lines table'), ('#view=nba', '#nbaTable table')):
                    page.goto(url + h)
                    page.wait_for_selector(sel + ' thead th button')
                    gp = page.locator(sel + ' thead th button').filter(has_text=re.compile(r'^GP\b')).first
                    box = gp.bounding_box()
                    self.assertGreaterEqual(box['width'], 24, (vp, h, box))
                    self.assertGreaterEqual(box['height'], 24, (vp, h, box))
                    if vp['width'] == 390:
                        self.assertEqual(page.evaluate("""s => {
                            const t = document.querySelector(s), b = [...t.querySelectorAll('thead th button')].find(x => /^GP\\b/.test(x.textContent));
                            const after = t.scrollWidth;
                            b.style.cssText = 'min-width:0;padding-inline:0;margin-inline:0';
                            const before = t.scrollWidth;
                            b.style.cssText = '';
                            return after - before;
                        }""", sel), 0, h)
                page.close()
            browser.close()

    def test_text_scales_with_root_font_size(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright not installed')
        url = (self.site / 'index.html').as_uri()
        checks = (
            ('#team=college:9001', '#collegeLeaders button', (
                ('body', 14), ('.brand', 23), ('nav button', 14), ('#siteSearch', 16),
                ('#sampleNotice', 13), ('#sampleNotice strong', 12), ('h1', 28), ('h2', 16),
                ('.eyebrow', 13), ('.teamPicker select', 16), ('.teamStrip b', 24),
                ('.teamStrip small', 13), ('.teamLine strong', 16),
            )),
            ('#view=compare', '#lines .seasonAction', (
                ('#lines thead th', 13), ('#lines tbody td', 14), ('#lines .seasonAction', 13),
            )),
            ('#view=nba', '#nbaRanks .portrait', (
                ('#nbaRanks b', 16), ('#nbaRanks .portrait', 11),
            )),
        )
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={'width': 1280, 'height': 800})
            page.set_default_timeout(8000)
            for h, wait_sel, pairs in checks:
                page.goto(url + h)
                page.wait_for_selector(wait_sel)
                for scale in (1, 2):
                    page.evaluate('s => { document.documentElement.style.fontSize = s === 1 ? "" : `${s * 100}%`; }', scale)
                    got = page.evaluate('sels => sels.map(s => parseFloat(getComputedStyle(document.querySelector(s)).fontSize))', [s for s, _ in pairs])
                    for (sel, px), actual in zip(pairs, got):
                        self.assertAlmostEqual(actual, px * scale, places=2, msg=(h, sel, scale))
            browser.close()

    def test_phone_reflow_at_200_percent_and_320px(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright not installed')
        url = (self.site / 'index.html').as_uri()
        views = (
            ('#team=college:9001', '#collegeLeaders button'),
            ('#team=nba:HBR', '#shotLoad button'),
            ('#team=nba:HBR&game=D4026001', '#linkedGame table'),
            ('#standings=college:all', '#standings tbody tr'),
            ('#standings=nba:all', '#standings tbody tr'),
            ('#view=compare', '#lines tbody tr'),
            ('#view=nba', '#nbaTable tbody button'),
            ('#view=nba&nbaMode=teams', '#nbaTable tbody button'),
            ('#view=nba&nbaMode=lineups', '#nbaTable tbody button'),
        )
        check_js = """() => {
            const textRect = el => { const r = document.createRange(); r.selectNodeContents(el); return r.getBoundingClientRect(); };
            const overlaps = (boxSel, itemSel) => {
                const hits = [];
                for (const box of document.querySelectorAll(boxSel)) {
                    const rs = [...box.querySelectorAll(itemSel)].map(el => [el.textContent.trim().slice(0, 18), textRect(el)]).filter(([, r]) => r.width > 0 && r.height > 0);
                    for (let i = 0; i < rs.length; i++) for (let j = i + 1; j < rs.length; j++) {
                        const a = rs[i][1], b = rs[j][1];
                        if (a.left < b.right - 0.5 && b.left < a.right - 0.5 && a.top < b.bottom - 0.5 && b.top < a.bottom - 0.5) hits.push([rs[i][0], rs[j][0]]);
                    }
                }
                return hits;
            };
            const portraits = [...document.querySelectorAll('.portrait')].filter(p => {
                const r = p.getBoundingClientRect();
                return r.width > 0 && (p.scrollWidth > p.clientWidth + 1 || p.scrollHeight > p.clientHeight + 1);
            }).map(p => p.textContent);
            const cells = [];
            for (const cell of document.querySelectorAll('table td, table th')) {
                const cr = cell.getBoundingClientRect();
                if (!cr.width || !cr.height) continue;
                const w = document.createTreeWalker(cell, NodeFilter.SHOW_TEXT);
                let node;
                while ((node = w.nextNode())) {
                    if (!node.nodeValue.trim()) continue;
                    const range = document.createRange();
                    range.selectNodeContents(node);
                    for (const r of range.getClientRects()) {
                        if (r.width && (r.right > cr.right + 1 || r.left < cr.left - 1)) {
                            cells.push([cell.closest('[id]')?.id || '', node.nodeValue.trim().slice(0, 24), Math.round((r.right - cr.right) * 10) / 10]);
                        }
                    }
                }
            }
            return {
                overflow: Math.max(0, document.documentElement.scrollWidth - innerWidth),
                strip: overlaps('.teamStrip', 'b'),
                customize: overlaps('#layoutCards > div', 'label, button'),
                portraits,
                cells,
            };
        }"""
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            for width, root in ((390, '32px'), (320, '16px')):
                page = browser.new_page(viewport={'width': width, 'height': 844})
                page.set_default_timeout(8000)
                for h, sel in views:
                    page.goto(url + h)
                    page.wait_for_selector(sel)
                    page.evaluate('r => { document.documentElement.style.fontSize = r; }', root)
                    if h == '#team=college:9001':
                        page.click('#customizeTeam summary')
                    res = page.evaluate(check_js)
                    self.assertEqual(res['overflow'], 0, (width, root, h, res))
                    self.assertEqual(res['strip'], [], (width, root, h, res))
                    self.assertEqual(res['customize'], [], (width, root, h, res))
                    self.assertEqual(res['portraits'], [], (width, root, h, res))
                    self.assertEqual(res['cells'], [], (width, root, h, res))
                page.close()
            browser.close()

    def test_sticky_table_focus_stays_uncovered(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright not installed')
        url = (self.site / 'index.html').as_uri()
        uncovered = """() => {
            const el = document.activeElement;
            if (!el) return {ok: false, text: 'none'};
            const r = el.getBoundingClientRect();
            const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
            return {ok: !!hit && (hit === el || el.contains(hit)), text: el.textContent.trim().slice(0, 20), hit: hit ? hit.tagName : 'null'};
        }"""
        with sync_playwright() as pw:
            names = ['chromium'] + (['webkit'] if Path(pw.webkit.executable_path).exists() else [])
            for name in names:
                browser = getattr(pw, name).launch()
                page = browser.new_page(viewport={'width': 390, 'height': 844})
                page.set_default_timeout(8000)
                page.goto(url + '#view=nba')
                page.wait_for_selector('#nbaTable tbody button')
                page.locator('#nbaTable thead button').last.focus()
                for step in range(24):
                    page.keyboard.press('Tab')
                    res = page.evaluate(uncovered)
                    self.assertTrue(res['ok'], (name, 'nba fwd', step, res))
                page.evaluate("() => { document.querySelector('#nbaTable').scrollLeft = 200; }")
                for step in range(23):
                    page.keyboard.press('Shift+Tab')
                    res = page.evaluate(uncovered)
                    self.assertTrue(res['ok'], (name, 'nba back', step, res))
                page.goto(url + '#view=compare')
                page.wait_for_selector('#lines tbody tr')
                page.evaluate("() => { const l = document.querySelector('#lines'); l.scrollTop = l.scrollHeight; l.scrollLeft = 220; }")
                page.locator('#lines tbody a, #lines tbody button').last.focus()
                for step in range(8):
                    page.keyboard.press('Shift+Tab')
                    res = page.evaluate(uncovered)
                    self.assertTrue(res['ok'], (name, 'compare back', step, res))
                browser.close()

    def test_desktop_filters_do_not_overlap_at_200_percent(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright not installed')
        url = (self.site / 'index.html').as_uri()
        check_js = """() => {
            const overlaps = [];
            for (const sec of document.querySelectorAll('.filters')) {
                if (!sec.offsetParent) continue;
                const els = [...sec.querySelectorAll('input, select, button')].filter(el => el.offsetParent);
                for (let i = 0; i < els.length; i++) {
                    const a = els[i].getBoundingClientRect();
                    const lab = els[i].closest('label');
                    if (lab) {
                        const lr = lab.getBoundingClientRect();
                        if (a.right > lr.right + 1) overlaps.push(['overflow', els[i].id, Math.round(a.right - lr.right)]);
                    }
                    for (let j = i + 1; j < els.length; j++) {
                        const b = els[j].getBoundingClientRect();
                        const ox = Math.min(a.right, b.right) - Math.max(a.left, b.left);
                        const oy = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
                        if (ox > 1 && oy > 1) overlaps.push([els[i].id, els[j].id, Math.round(ox), Math.round(oy)]);
                    }
                }
            }
            return overlaps;
        }"""
        with sync_playwright() as pw:
            names = [n for n in ('chromium', 'webkit', 'firefox') if Path(getattr(pw, n).executable_path).exists()]
            for name in names:
                browser = getattr(pw, name).launch()
                page = browser.new_page(viewport={'width': 1280, 'height': 800})
                page.set_default_timeout(8000)
                for h, sel in (
                    ('#view=compare', '#lines tbody tr'),
                    ('#view=nba', '#nbaTable tbody button'),
                    ('#view=nba&nbaMode=teams', '#nbaTable tbody button'),
                    ('#view=nba&nbaMode=lineups', '#nbaTable tbody button'),
                ):
                    page.goto(url + h)
                    page.wait_for_selector(sel)
                    page.evaluate("() => { document.documentElement.style.fontSize = '200%'; }")
                    self.assertEqual(page.evaluate(check_js), [], (name, h))
                browser.close()

    def test_college_player_search_profile_links_to_team_and_game_log(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright not installed')
        url = (self.site / 'index.html').as_uri()
        with sync_playwright() as pw:
            names = ['chromium'] + (['webkit'] if Path(pw.webkit.executable_path).exists() else [])
            for name in names:
                browser = getattr(pw, name).launch()
                page = browser.new_page(viewport={'width': 390, 'height': 844})
                page.set_default_timeout(8000)
                page.goto(url + '#team=college:9002')
                page.wait_for_selector('#collegeLeaders button')
                page.fill('#siteSearch', 'Caleb Beckett')
                page.wait_for_selector('#siteHit0')
                page.click('#siteHit0')
                page.wait_for_selector('#profile[open]')

                team_link = page.locator('#profile a[href="#team=college:9001"]')
                self.assertEqual(team_link.count(), 1, name)
                game_log = page.locator('#profile button', has_text='Game log')
                self.assertEqual(game_log.count(), 1, name)

                # Game log button opens #modal with #filmLog open and populated.
                game_log.click()
                page.wait_for_selector('#modal[open] #filmLog[open] tbody tr')
                self.assertGreater(page.locator('#filmLog tbody tr').count(), 0, name)
                page.locator('#modal button', has_text='Close').click()
                self.assertFalse(page.evaluate("document.querySelector('#modal').open"), name)
                self.assertTrue(page.evaluate("document.querySelector('#profile').open"), name)

                # School link navigates to the college team page, and Back reopens #profile.
                team_link.click()
                page.wait_for_function("() => !document.querySelector('#profile').open && document.querySelector('h1')?.textContent.includes('Alder State')")
                page.go_back()
                page.wait_for_selector('#profile[open]')
                self.assertEqual(page.evaluate("document.activeElement?.getAttribute('href')"), '#team=college:9001', name)
                browser.close()

    def test_college_profile_game_log_retry_updates_accessible_name(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright not installed')
        url = (self.site / 'index.html').as_uri()
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={'width': 1280, 'height': 800})
            page.set_default_timeout(8000)
            page.goto(url + '#team=college:9002')
            page.wait_for_selector('#collegeLeaders button')
            page.evaluate("""() => {
                window._failProgram = true;
                const src = Object.getOwnPropertyDescriptor(HTMLScriptElement.prototype, 'src');
                Object.defineProperty(HTMLScriptElement.prototype, 'src', {...src,
                    set(v) { src.set.call(this, window._failProgram && /program-9001\\.js/.test(v) ? 'missing-program.js' : v); }});
            }""")
            page.fill('#siteSearch', 'Caleb Beckett')
            page.wait_for_selector('#siteHit0')
            page.click('#siteHit0')
            page.wait_for_selector('#profile[open]')

            game_log = page.locator('#profile button.seasonAction', has_text='Game log')
            self.assertEqual(game_log.count(), 1)
            game_log.click()
            page.wait_for_function(
                "() => document.querySelector('#profile button.seasonAction')?.textContent === 'Game log · Retry'"
            )
            retry_btn = page.get_by_role('button', name=re.compile(r'^Game log · Retry:'))
            self.assertEqual(retry_btn.count(), 1)
            self.assertEqual(retry_btn.inner_text(), 'Game log · Retry')

            page.evaluate('window._failProgram = false')
            retry_btn.click()
            page.wait_for_selector('#modal[open] #filmLog[open] tbody tr')
            page.locator('#modal button', has_text='Close').click()
            page.wait_for_function("() => !document.querySelector('#modal').open")
            restored = page.get_by_role('button', name=re.compile(r'^Game log:'))
            self.assertEqual(restored.count(), 1)
            self.assertEqual(restored.inner_text(), 'Game log')
            browser.close()

    def test_header_tab_order_matches_visual_order(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright not installed')
        url = (self.site / 'index.html').as_uri()
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            for vp, expected_ids in (
                ({'width': 390, 'height': 844}, ['theme', 'siteSearch', 'home', 'compare', 'nba']),
                ({'width': 1280, 'height': 800}, ['siteSearch', 'theme', 'home', 'compare', 'nba']),
                ({'width': 1440, 'height': 900}, ['home', 'compare', 'nba', 'siteSearch', 'theme']),
            ):
                page = browser.new_page(viewport=vp)
                page.set_default_timeout(8000)
                page.goto(url + '#team=college:9001')
                page.wait_for_selector('#collegeLeaders button')
                seen = []
                for _ in range(len(expected_ids)):
                    page.keyboard.press('Tab')
                    seen.append(page.evaluate("""() => {
                        const el = document.activeElement, r = el.getBoundingClientRect();
                        return {id: el.id, x: Math.round(r.left), y: Math.round(r.top)};
                    }"""))
                self.assertEqual([s['id'] for s in seen], expected_ids, vp)
                for a, b in zip(seen, seen[1:]):
                    self.assertTrue(b['y'] > a['y'] + 4 or (abs(b['y'] - a['y']) <= 4 and b['x'] >= a['x']), (vp, a, b))
                page.close()

            # Crossing a breakpoint while focus is in the header must wait until focus leaves the header.
            names = ['chromium'] + (['webkit'] if Path(pw.webkit.executable_path).exists() else [])
            for name in names:
                b = browser if name == 'chromium' else getattr(pw, name).launch()
                page = b.new_page(viewport={'width': 390, 'height': 844})
                page.set_default_timeout(8000)
                page.goto(url + '#team=college:9001')
                page.wait_for_selector('#collegeLeaders button')
                page.locator('#theme').focus()
                page.set_viewport_size({'width': 1000, 'height': 800})
                page.wait_for_timeout(100)
                seen_in_header = []
                for _ in range(6):
                    page.keyboard.press('Tab')
                    in_bar = page.evaluate("() => document.querySelector('header .bar').contains(document.activeElement)")
                    if not in_bar:
                        break
                    seen_in_header.append(page.evaluate('document.activeElement?.id'))
                self.assertEqual(seen_in_header, ['siteSearch', 'home', 'compare', 'nba'], name)
                self.assertFalse(page.evaluate("() => document.querySelector('header .bar').contains(document.activeElement)"), name)
                # After focus leaves the header, the reorder applies to match the new 1000px layout.
                self.assertEqual(
                    page.evaluate("() => [...document.querySelector('header .bar').children].map(e => e.id || e.tagName)"),
                    ['DIV', 'siteFinder', 'stamp', 'theme', 'NAV'],
                    name,
                )
                page.close()
                if b is not browser:
                    b.close()
            browser.close()

    def test_sticky_table_header_focus_stays_uncovered(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright not installed')
        url = (self.site / 'index.html').as_uri()
        uncovered = """() => {
            const el = document.activeElement;
            if (!el) return {ok: false, text: 'none'};
            const r = el.getBoundingClientRect();
            const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
            return {ok: !!hit && (hit === el || el.contains(hit)), text: el.textContent.trim().slice(0, 20), hit: hit ? hit.textContent.trim().slice(0, 20) : 'null'};
        }"""
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={'width': 390, 'height': 844})
            page.set_default_timeout(8000)
            for h, sel in (
                ('#view=nba', '#nbaTable'),
                ('#view=compare', '#lines'),
                ('#standings=college:all', '#standings'),
            ):
                page.goto(url + h)
                page.wait_for_selector(sel + ' thead button')
                btns = page.locator(sel + ' thead button')
                n = btns.count()
                btns.first.focus()
                for step in range(1, n):
                    page.keyboard.press('Tab')
                    res = page.evaluate(uncovered)
                    self.assertTrue(res['ok'], (h, 'fwd', step, res))
                for step in range(n - 1):
                    page.keyboard.press('Shift+Tab')
                    res = page.evaluate(uncovered)
                    self.assertTrue(res['ok'], (h, 'back', step, res))
            browser.close()

    def test_keyboard_focus_survives_sort_pagination_and_chip_removal(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright not installed')
        url = (self.site / 'index.html').as_uri()
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={'width': 1280, 'height': 800})
            page.set_default_timeout(8000)

            # 1. NBA Lab sort header keeps focus on the clicked column button.
            page.goto(url + '#view=nba')
            page.wait_for_selector('#nbaTable thead button')
            gp = page.locator('#nbaTable thead button').nth(3)
            gp.focus()
            gp.press('Enter')
            self.assertEqual(page.evaluate("document.activeElement?.closest('#nbaTable thead button')?.textContent?.split(' ')[0]"), 'GP')

            # 2. NBA Lab pagination moves focus to the opposite button when disabled.
            page.locator('#nbaNext').focus()
            while not page.locator('#nbaNext').is_disabled():
                page.keyboard.press('Enter')
            self.assertEqual(page.evaluate('document.activeElement?.id'), 'nbaPrev')
            while not page.locator('#nbaPrev').is_disabled():
                page.keyboard.press('Enter')
            self.assertEqual(page.evaluate('document.activeElement?.id'), 'nbaNext')

            # 3. NBA Lab pinned comparison removal keeps focus off document.body.
            page.select_option('#nbaMode', 'teams')
            page.wait_for_selector('#nbaTable tbody button')
            for idx in (0, 1):
                page.locator('#nbaTable tbody button').nth(idx).click()
                page.wait_for_selector('#nbaCard[open]')
                page.locator('#nbaCard button', has_text='Compare season').click()
            page.wait_for_selector('#nbaPins:not([hidden])')
            page.locator('#nbaPins button', has_text='×').first.focus()
            page.keyboard.press('Enter')
            self.assertTrue(page.evaluate("document.activeElement?.closest('#nbaPins') !== null && document.activeElement.tagName === 'BUTTON'"))
            page.keyboard.press('Enter')
            self.assertNotEqual(page.evaluate('document.activeElement?.tagName'), 'BODY')

            # 4. Compare Players chip removal moves focus to remaining chip, then #search.
            page.goto(url + '#view=compare')
            page.wait_for_selector('#picks button')
            page.locator('#picks button').first.focus()
            page.keyboard.press('Enter')
            self.assertTrue(page.evaluate("document.activeElement?.closest('#picks button') !== null"))
            page.keyboard.press('Enter')
            self.assertEqual(page.evaluate('document.activeElement?.id'), 'search')
            browser.close()

    def _assert_active_in_viewport(self, page, label):
        box = page.evaluate("""() => {
            const el = document.activeElement;
            const r = el.getBoundingClientRect();
            return {
                tag: el.tagName, id: el.id,
                width: r.width, height: r.height,
                top: r.top, bottom: r.bottom,
                left: r.left, right: r.right,
                vh: innerHeight, vw: innerWidth,
            };
        }""")
        self.assertNotEqual(box['tag'], 'BODY', (label, box))
        self.assertGreater(box['width'], 0, (label, box))
        self.assertGreater(box['height'], 0, (label, box))
        self.assertGreaterEqual(box['top'], 0, (label, box))
        self.assertLessEqual(box['bottom'], box['vh'], (label, box))
        self.assertGreaterEqual(box['left'], 0, (label, box))
        self.assertLessEqual(box['right'], box['vw'], (label, box))
        return box

    def test_nba_pin_removal_keeps_focus_in_viewport_at_390x650(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright not installed')
        url = (self.site / 'index.html').as_uri()
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={'width': 390, 'height': 650})
            page.set_default_timeout(8000)

            page.goto(url + '#view=nba')
            page.wait_for_selector('#nbaTable tbody button')
            # Pin one season, then remove the last pinned chip using Enter.
            page.locator('#nbaTable tbody button').first.click()
            page.wait_for_selector('#nbaCard[open]')
            page.locator('#nbaCard button', has_text='Compare season').click()
            page.wait_for_selector('#nbaPins:not([hidden])')
            chip = page.locator('#nbaPins > button').first
            chip.focus()
            chip.press('Enter')
            box = self._assert_active_in_viewport(page, 'remove last NBA pin')
            self.assertEqual(box['id'], 'nbaMode')

            # Pin one season again, then activate Clear using Enter.
            page.locator('#nbaTable tbody button').first.click()
            page.wait_for_selector('#nbaCard[open]')
            page.locator('#nbaCard button', has_text='Compare season').click()
            page.wait_for_selector('#nbaPins:not([hidden])')
            clear = page.locator('#nbaPins button', has_text='Clear')
            clear.focus()
            clear.press('Enter')
            box = self._assert_active_in_viewport(page, 'clear NBA pins')
            self.assertEqual(box['id'], 'nbaMode')
            browser.close()

    def test_compare_season_button_moves_focus_into_visible_pins_at_390x650(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright not installed')
        url = (self.site / 'index.html').as_uri()
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={'width': 390, 'height': 650})
            page.set_default_timeout(8000)

            page.goto(url + '#view=nba')
            for mode in ('players', 'teams'):
                page.select_option('#nbaMode', mode)
                page.wait_for_selector('#nbaTable tbody button')
                row_btn = page.locator('#nbaTable tbody button').first
                row_btn.focus()
                row_btn.press('Enter')
                page.wait_for_selector('#nbaCard[open]')
                cmp_btn = page.locator('#nbaCard button', has_text='Compare season')
                cmp_btn.focus()
                cmp_btn.press('Enter')
                page.wait_for_selector('#nbaPins:not([hidden])')
                self._assert_active_in_viewport(page, f'compare season ({mode})')
                self.assertTrue(
                    page.evaluate("document.activeElement?.closest('#nbaPins') !== null"),
                    f'Expected focus inside #nbaPins after Compare season + ({mode})',
                )
            browser.close()

    def test_compare_chip_removal_and_search_return_keep_focus_in_viewport_at_390x650(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright not installed')
        url = (self.site / 'index.html').as_uri()
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={'width': 390, 'height': 650})
            page.set_default_timeout(8000)

            # Removing both player comparison chips with Enter lands focus on #search inside the window.
            page.goto(url + '#view=compare')
            page.wait_for_selector('#picks button')
            page.locator('#picks button').first.focus()
            page.keyboard.press('Enter')
            self._assert_active_in_viewport(page, 'remove first compare chip')
            page.keyboard.press('Enter')
            box = self._assert_active_in_viewport(page, 'remove last compare chip')
            self.assertEqual(box['id'], 'search')

            # Dismissing or selecting from #hits while #search is scrolled above the window returns visible focus.
            page.fill('#search', 'a')
            page.wait_for_selector('#hits button')
            last_hit = page.locator('#hits button').last
            last_hit.focus()
            page.evaluate('window.scrollBy(0, 300)')
            last_hit.press('Escape')
            box = self._assert_active_in_viewport(page, 'escape compare search hits')
            self.assertEqual(box['id'], 'search')

            page.fill('#search', 'a')
            page.wait_for_selector('#hits button')
            last_hit = page.locator('#hits button').last
            last_hit.focus()
            page.evaluate('window.scrollBy(0, 300)')
            last_hit.press('Enter')
            box = self._assert_active_in_viewport(page, 'select compare search hit')
            self.assertEqual(box['id'], 'search')
            browser.close()

    def test_profile_back_to_comparison_preserves_scroll(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright not installed')
        url = (self.site / 'index.html').as_uri()
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            for width, height in ((390, 650), (1280, 800)):
                page = browser.new_page(viewport={'width': width, 'height': height})
                page.set_default_timeout(8000)
                page.goto(url + '#view=compare')
                page.wait_for_selector('#lines tbody tr')

                row = page.locator('#lines tbody tr:has([data-season-link])').first
                name_btn = row.locator('td:first-child button')
                name_btn.scroll_into_view_if_needed()
                page.evaluate('window.scrollTo(0, document.documentElement.scrollHeight)')
                before_y = page.evaluate('Math.round(scrollY)')
                self.assertGreater(before_y, 200, (width, height))

                for trigger in ('mouse', 'keyboard'):
                    name_btn.click()
                    page.wait_for_selector('#profile[open]')
                    open_lab = page.locator('#profile button', has_text='Open in NBA Lab').first
                    open_lab.click()
                    page.wait_for_selector('#nbaCard[open]')
                    back_btn = page.locator('#nbaCard button', has_text='Back to comparison')
                    if trigger == 'mouse':
                        back_btn.click()
                    else:
                        back_btn.focus()
                        back_btn.press('Enter')
                    page.wait_for_selector('#lines tbody tr')
                    after_y = page.evaluate('Math.round(scrollY)')
                    self.assertLessEqual(
                        abs(after_y - before_y),
                        2,
                        (width, height, trigger, before_y, after_y),
                    )
                    # The button that opened the profile has the focus again, inside the window.
                    self.assertEqual(
                        page.evaluate('''() => {
                            const el = document.activeElement, r = el.getBoundingClientRect();
                            return [el.textContent, !!el.closest('#lines'), r.top >= 0 && r.bottom <= innerHeight];
                        }'''),
                        [name_btn.inner_text(), True, True],
                        (width, height, trigger),
                    )
                page.close()
            browser.close()

    def test_a_click_without_a_pointer_shows_the_focus(self):
        """A screen reader's press arrives as a whole mouse click, except that its mousedown counts no clicks. No script
        can make a trusted one, so the page's listeners get copies of what Chromium sends before a plain click."""
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright not installed')
        url = (self.site / 'index.html').as_uri()
        shown = '''() => {
            const r = document.activeElement.getBoundingClientRect();
            return document.activeElement !== document.body && r.top >= 0 && r.bottom <= innerHeight;
        }'''
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            for width, height in ((390, 650), (1280, 800)):
                page = browser.new_page(viewport={'width': width, 'height': height})
                page.set_default_timeout(8000)
                page.add_init_script('''
                    window.heard = [];
                    const listen = document.addEventListener;
                    document.addEventListener = function (type, f, ...rest) {
                        heard.push([type, f]);
                        return listen.call(this, type, f, ...rest);
                    };''')
                page.goto(url + '#view=nba')
                for action in ('chip', 'clear'):
                    page.locator('#nbaTable tbody button').first.click()
                    page.wait_for_selector('#nbaCard[open]')
                    page.locator('#nbaCard button', has_text='Compare season').click()
                    page.wait_for_selector('#nbaPins:not([hidden])')
                    page.mouse.click(2, height - 2)  # The last thing used was a pointer.
                    page.evaluate('''action => {
                        const all = [...document.querySelectorAll('#nbaPins button')];
                        const b = all.find(b => (b.textContent === 'Clear') === (action === 'clear'));
                        scrollTo(0, scrollY + b.getBoundingClientRect().top - 100);
                        for (const [name, detail] of [['pointerdown', 0], ['mousedown', 0], ['click', 1]])
                            for (const [type, f] of heard)
                                if (type === name)
                                    f({type, target: b, detail, isTrusted: true, pointerType: 'mouse', timeStamp: performance.now()});
                        b.click();
                    }''', action)
                    self.assertTrue(page.evaluate(shown), (width, height, action))
                page.close()
            browser.close()

    def test_nba_pin_mouse_removal_and_clear_do_not_jump_page(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright not installed')
        url = (self.site / 'index.html').as_uri()
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            for width, height in ((390, 650), (1280, 800)):
                page = browser.new_page(viewport={'width': width, 'height': height})
                page.set_default_timeout(8000)
                page.goto(url + '#view=nba')
                page.wait_for_selector('#nbaTable tbody button')

                for action in ('chip', 'clear'):
                    page.locator('#nbaTable tbody button').first.click()
                    page.wait_for_selector('#nbaCard[open]')
                    page.locator('#nbaCard button', has_text='Compare season').click()
                    page.wait_for_selector('#nbaPins:not([hidden])')
                    target = (
                        page.locator('#nbaPins > button').first
                        if action == 'chip'
                        else page.locator('#nbaPins button', has_text='Clear')
                    )
                    target.scroll_into_view_if_needed()
                    before_y = page.evaluate('Math.round(scrollY)')
                    self.assertLess(
                        page.evaluate("document.getElementById('nbaMode').getBoundingClientRect().bottom"),
                        0,
                        (width, height, action, before_y),
                    )
                    target.click()
                    after_y = page.evaluate('Math.round(scrollY)')
                    self.assertLessEqual(
                        abs(after_y - before_y),
                        2,
                        (width, height, action, before_y, after_y),
                    )
                    self.assertEqual(
                        page.evaluate('document.activeElement?.id'),
                        'nbaMode',
                        (width, height, action),
                    )
                page.close()
            browser.close()

    def test_compare_chip_mouse_removal_does_not_jump_page(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright not installed')
        url = (self.site / 'index.html').as_uri()
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            for width, height in ((390, 650), (1280, 800)):
                page = browser.new_page(viewport={'width': width, 'height': height})
                page.set_default_timeout(8000)
                page.goto(url + '#view=compare')
                page.wait_for_selector('#picks button')

                # Remove first chip, then scroll #search above the viewport while the last chip is visible.
                page.locator('#picks button').first.click()
                page.wait_for_function("document.querySelectorAll('#picks button').length === 1")
                chip = page.locator('#picks button').first
                page.evaluate("""() => {
                    const s = document.getElementById('search').getBoundingClientRect();
                    window.scrollBy(0, Math.ceil(s.bottom) + 40);
                }""")
                before_y = page.evaluate('Math.round(scrollY)')
                self.assertLess(
                    page.evaluate("document.getElementById('search').getBoundingClientRect().top"),
                    0,
                    (width, height, before_y),
                )
                chip_box = chip.bounding_box()
                self.assertIsNotNone(chip_box, (width, height))
                self.assertGreaterEqual(chip_box['y'], 0, (width, height, chip_box))
                self.assertLessEqual(chip_box['y'] + chip_box['height'], height, (width, height, chip_box))

                chip.click()
                after_y = page.evaluate('Math.round(scrollY)')
                max_y = page.evaluate('Math.max(0, Math.round(document.documentElement.scrollHeight - innerHeight))')
                expected_y = min(before_y, max_y)
                if width == 390:
                    self.assertGreaterEqual(max_y, before_y, (width, height, before_y, max_y))
                self.assertLessEqual(
                    abs(after_y - expected_y),
                    2,
                    (width, height, before_y, after_y, expected_y),
                )
                self.assertEqual(
                    page.evaluate('document.activeElement?.id'),
                    'search',
                    (width, height),
                )
                page.close()
            browser.close()

    def test_compare_search_result_mouse_click_does_not_jump_page(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright not installed')
        url = (self.site / 'index.html').as_uri()
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            for width, height in ((390, 650), (1280, 800)):
                page = browser.new_page(viewport={'width': width, 'height': height})
                page.set_default_timeout(8000)
                page.goto(url + '#view=compare')
                page.wait_for_selector('#lines tbody tr')

                # Type with the keyboard, scroll #search above the viewport, then click a result with the mouse.
                page.locator('#search').click()
                page.keyboard.type('a')
                page.wait_for_selector('#hits button')
                last_hit = page.locator('#hits button').last
                page.evaluate("""() => {
                    const s = document.getElementById('search').getBoundingClientRect();
                    window.scrollBy(0, Math.ceil(s.bottom) + 40);
                }""")
                before_y = page.evaluate('Math.round(scrollY)')
                self.assertLess(
                    page.evaluate("document.getElementById('search').getBoundingClientRect().bottom"),
                    0,
                    (width, height, before_y),
                )
                hit_box = last_hit.bounding_box()
                self.assertIsNotNone(hit_box, (width, height))
                self.assertGreaterEqual(hit_box['y'], 0, (width, height, hit_box))
                self.assertLessEqual(hit_box['y'] + hit_box['height'], height, (width, height, hit_box))

                last_hit.click()
                after_y = page.evaluate('Math.round(scrollY)')
                self.assertLessEqual(
                    abs(after_y - before_y),
                    2,
                    (width, height, before_y, after_y),
                )
                self.assertEqual(
                    page.evaluate('document.activeElement?.id'),
                    'search',
                    (width, height),
                )
                page.close()
            browser.close()

    def test_compare_search_hits_dismiss_on_escape_and_blur(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright not installed')
        url = (self.site / 'index.html').as_uri()
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={'width': 390, 'height': 844})
            page.set_default_timeout(8000)
            page.goto(url + '#view=compare')
            page.wait_for_selector('#lines tbody tr')

            # Escape while focused on a suggestion button closes #hits and returns focus to #search.
            page.locator('#search').focus()
            page.keyboard.type('Caleb')
            page.wait_for_selector('#hits button')
            page.keyboard.press('Tab')
            self.assertTrue(page.evaluate("document.activeElement?.closest('#hits button') !== null"))
            page.keyboard.press('Escape')
            self.assertEqual(page.locator('#hits button').count(), 0)
            self.assertEqual(page.evaluate('document.activeElement?.id'), 'search')

            # Moving focus outside #search/#hits dismisses #hits so controls below stay reachable.
            page.fill('#search', 'Caleb')
            page.wait_for_selector('#hits button')
            page.locator('#level').focus()
            self.assertEqual(page.locator('#hits button').count(), 0)

            # Clicking outside dismisses #hits.
            page.fill('#search', 'Caleb')
            page.wait_for_selector('#hits button')
            page.locator('#heading').click()
            self.assertEqual(page.locator('#hits button').count(), 0)
            browser.close()

    def test_compare_search_keeps_short_accessible_name_while_hits_open(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright not installed')
        url = (self.site / 'index.html').as_uri()
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={'width': 390, 'height': 650})
            page.set_default_timeout(8000)
            page.goto(url + '#view=compare')
            page.wait_for_selector('#lines tbody tr')

            page.locator('#search').fill('a')
            page.wait_for_selector('#hits button')
            self.assertGreaterEqual(page.locator('#hits button').count(), 1)

            cdp = page.context.new_cdp_session(page)
            doc = cdp.send('DOM.getDocument')['root']['nodeId']
            search_id = cdp.send('DOM.querySelector', {'nodeId': doc, 'selector': '#search'})['nodeId']
            ax = cdp.send('Accessibility.getPartialAXTree', {'nodeId': search_id, 'fetchRelatives': False})['nodes']
            names = [n.get('name', {}).get('value', '') for n in ax if n.get('role', {}).get('value') == 'searchbox']
            self.assertEqual(names, ['Compare players'])
            browser.close()

    def test_landmarks_include_contentinfo_and_named_asides(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright not installed')
        url = (self.site / 'index.html').as_uri()
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={'width': 1280, 'height': 800}, color_scheme='light')
            page.set_default_timeout(8000)
            cdp = page.context.new_cdp_session(page)
            for h, wait_sel, expect_aside in (
                ('#team=college:9001', '#collegeLeaders button', False),
                ('#view=compare', '#lines tbody tr', True),
                ('#view=nba', '#nbaTable tbody button', True),
            ):
                page.goto(url + h)
                page.wait_for_selector(wait_sel)
                nodes = cdp.send('Accessibility.getFullAXTree')['nodes']
                roles = [(n.get('role', {}).get('value'), n.get('name', {}).get('value', ''))
                         for n in nodes if not n.get('ignored')]
                self.assertTrue(any(r == 'contentinfo' for r, _ in roles), (h, 'missing contentinfo'))
                if expect_aside:
                    asides = [name for r, name in roles if r == 'complementary']
                    self.assertTrue(asides and all(asides), (h, 'unnamed complementary', asides))
            # Emptying #nbaRanks on a failed lineup load must not leave an unnamed complementary landmark.
            page.goto(url + '#view=nba')
            page.wait_for_selector('#nbaTable tbody button')
            page.fill('#nbaSearch', 'zzzzzz_no_match')
            nodes = cdp.send('Accessibility.getFullAXTree')['nodes']
            asides = [n.get('name', {}).get('value', '') for n in nodes
                      if not n.get('ignored') and n.get('role', {}).get('value') == 'complementary']
            self.assertTrue(asides and all(asides) and asides[0] != 'Leaders', ('empty filter', asides))
            page.fill('#nbaSearch', '')
            page.evaluate("""() => {
                const src = Object.getOwnPropertyDescriptor(HTMLScriptElement.prototype, 'src');
                Object.defineProperty(HTMLScriptElement.prototype, 'src', {...src,
                    set(v) { src.set.call(this, /nba-\\d+\\.js/.test(v) ? 'missing.js' : v); }});
            }""")
            page.select_option('#nbaMode', 'lineups')
            page.wait_for_selector('#nbaTable[data-error]')
            nodes = cdp.send('Accessibility.getFullAXTree')['nodes']
            asides = [n.get('name', {}).get('value', '') for n in nodes
                      if not n.get('ignored') and n.get('role', {}).get('value') == 'complementary']
            self.assertEqual(asides, ['Leaders'], ('failed lineups', asides))
            # Consistent light-mode focus outline inside footer and outside-<main> dialogs.
            page.goto(url + '#team=college:9001')
            page.wait_for_selector('#collegeLeaders button')
            page.locator('#collegeLeaders button').first.click()
            page.wait_for_selector('#modal[open]')
            page.keyboard.press('Tab')
            self.assertEqual(page.evaluate('getComputedStyle(document.activeElement).outlineColor'), 'rgb(196, 91, 16)')
            page.keyboard.press('Escape')
            page.locator('#feedback').focus()
            page.keyboard.press('Shift+Tab')
            page.keyboard.press('Tab')
            self.assertEqual(page.evaluate('getComputedStyle(document.activeElement).outlineColor'), 'rgb(196, 91, 16)')
            browser.close()

    def test_data_tables_have_column_header_scopes_and_names(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright not installed')
        url = (self.site / 'index.html').as_uri()
        check_js = """() => {
            const bad = [];
            for (const t of document.querySelectorAll('table')) {
                if (t.closest('[hidden]') || !t.offsetParent) continue;
                const cap = t.querySelector('caption')?.textContent?.trim() || '';
                const lab = t.getAttribute('aria-label')?.trim() || '';
                const by = (t.getAttribute('aria-labelledby') || '').split(/\\s+/).filter(Boolean)
                    .map(id => document.getElementById(id)?.textContent?.trim() || '').join(' ').trim();
                const name = cap || lab || by;
                const missingScope = [...t.querySelectorAll('thead th')]
                    .filter(th => th.getAttribute('scope') !== 'col')
                    .map(th => th.textContent.trim().slice(0, 20));
                if (!name || missingScope.length) {
                    bad.push({parent: t.closest('[id]')?.id || '', name, missingScope});
                }
            }
            return bad;
        }"""
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={'width': 1280, 'height': 800})
            page.set_default_timeout(8000)

            page.goto(url + '#team=college:9001')
            page.wait_for_selector('#collegeLeaders button')
            page.click('#peerTable summary')
            self.assertEqual(page.evaluate(check_js), [], 'college_team')
            page.locator('#collegeLeaders button').first.click()
            page.wait_for_selector('#modal[open]')
            page.click('#filmLog summary')
            page.wait_for_selector('#filmLog table')
            self.assertEqual(page.evaluate(check_js), [], 'filmLog')
            page.keyboard.press('Escape')

            page.goto(url + '#view=compare')
            page.wait_for_selector('#lines tbody tr')
            page.click('#playerMatrix summary')
            self.assertEqual(page.evaluate(check_js), [], 'compare')

            page.goto(url + '#view=nba')
            page.wait_for_selector('#nbaTable tbody button')
            self.assertEqual(page.evaluate(check_js), [], 'nba_players')
            page.locator('#nbaTable tbody button').first.click()
            page.wait_for_selector('#nbaCard[open]')
            page.click('#peerStats summary')
            page.locator('#nbaCard button[data-games]').click()
            page.wait_for_selector('#nbaGames table')
            if page.locator('#rolling summary').count():
                page.click('#rolling summary')
            self.assertEqual(page.evaluate(check_js), [], 'nba_player_card')
            page.keyboard.press('Escape')

            page.goto(url + '#view=nba&nbaMode=teams')
            page.wait_for_selector('#nbaTable tbody button')
            page.locator('#nbaTable tbody button').first.click()
            page.wait_for_selector('#nbaCard[open]')
            page.click('#unitHeat summary')
            page.wait_for_selector('#unitHeat table')
            self.assertEqual(page.evaluate(check_js), [], 'nba_team_card')
            page.locator('#nbaCard button', has_text='Compare season').click()
            page.wait_for_selector('#nbaPins:not([hidden])')
            self.assertEqual(page.evaluate(check_js), [], 'nba_pins')

            page.goto(url + '#team=nba:HBR&game=D4026053')
            page.wait_for_selector('#linkedGame table')
            self.assertEqual(page.evaluate(check_js), [], 'game_box')

            page.goto(url + '#standings=college:all')
            page.wait_for_selector('#standings tbody tr')
            self.assertEqual(page.evaluate(check_js), [], 'standings')

            # Hidden-in-demo Pathways tables (recruit rank table and transfers table) are still bundled.
            page.goto(url + '#view=compare')
            page.wait_for_selector('#lines tbody tr')
            page.evaluate("""() => {
                release.bundles.push('bundle-recruits.js');
                data.recruiting = [['provider','year','band','n','drafted','nba','draft_pct','nba_pct','seasons','ppg'],
                    [['Demo', 2020, '1–25', 1, 1, 1, 100, 100, 3, 12.5]]];
                bundles.recruits = [['Demo', 2020, '1–25', 1, null, 'Sample Recruit', 'Alder State', 2021, 3, 100, 1250]];
                options('provider', ['Demo']);
                options('year', [2020]);
                tab = 2;
                $('recruitDetail').open = true;
                recruitDetail();
            }""")
            page.wait_for_selector('#classRows table')
            self.assertEqual(page.evaluate(check_js), [], 'recruit_detail')

            page.evaluate("""() => {
                data.moves = [['year'], [[2025]]];
                bundles['moves-2025'] = [[1, 'Sample Mover', 'Alder State', 'Bayview', 30, 30, 10, 14, 4, 1.5, 0.8, 25, 30, 1]];
                tab = 3;
                transferList(true);
                $('transferList').open = true;
            }""")
            page.wait_for_selector('#transferRows table')
            self.assertEqual(page.evaluate(check_js), [], 'transfer_list')
            browser.close()

    def test_nba_chart_points_and_mean_lines_meet_non_text_contrast(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright not installed')
        url = (self.site / 'index.html').as_uri()
        contrast_js = """() => {
            const parse = s => s.match(/[0-9.]+/g).slice(0, 3).map(Number);
            const lum = ([r, g, b]) => {
                const f = c => { c /= 255; return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; };
                return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b);
            };
            const cr = (a, b) => { const la = lum(a), lb = lum(b); return (Math.max(la, lb) + 0.05) / (Math.min(la, lb) + 0.05); };
            const bg = parse(getComputedStyle(document.body).backgroundColor);
            const dot = document.querySelector('#nbaChart circle');
            const ds = getComputedStyle(dot);
            const fg = parse(ds.fill), alpha = parseFloat(ds.fillOpacity || '1');
            const blended = fg.map((c, i) => c * alpha + bg[i] * (1 - alpha));
            const mean = document.querySelector('#nbaChart line[stroke-dasharray]');
            const ms = getComputedStyle(mean);
            return {
                dot: Math.round(cr(blended, bg) * 100) / 100,
                mean: Math.round(cr(parse(ms.stroke), bg) * 100) / 100,
            };
        }"""
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            for theme in ('light', 'dark'):
                page = browser.new_page(viewport={'width': 1280, 'height': 800}, color_scheme=theme)
                page.set_default_timeout(8000)
                page.goto(url + '#view=nba')
                page.wait_for_selector('#nbaChart circle')
                ratios = page.evaluate(contrast_js)
                self.assertGreaterEqual(ratios['dot'], 3.0, (theme, ratios))
                self.assertGreaterEqual(ratios['mean'], 3.0, (theme, ratios))
                page.close()
            browser.close()

    def test_demo_saved_notice_omits_hidden_scouting_items(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright not installed')
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={'width': 390, 'height': 844})
            page.set_default_timeout(8000)
            page.goto((self.site / 'index.html').as_uri())
            page.wait_for_selector('#collegeLeaders button')
            self.assertTrue(page.evaluate("document.querySelector('#scout').hidden"))
            page.click('#methods')
            page.wait_for_selector('#definitions:visible')
            text = page.inner_text('#savedItems')
            self.assertNotIn('Scouting', text)
            self.assertIn('private film notes', text)
            browser.close()

    def test_readme_documents_playwright_install_for_tests(self):
        readme = (Path(__file__).resolve().parent.parent / 'README.md').read_text(encoding='utf8')
        section = readme.split('## Run the tests', 1)[1].split('\n## ', 1)[0]
        install_pos = section.find('playwright install chromium')
        test_pos = section.find('python -m unittest discover -s tests')
        self.assertGreaterEqual(install_pos, 0)
        self.assertGreater(test_pos, install_pos)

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

    def test_demo_hides_empty_college_history_and_transfer_cards(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright not installed')
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={'width': 1280, 'height': 900})
            page.set_default_timeout(8000)
            page.goto((self.site / 'index.html').as_uri() + '#team=college:9001')
            page.wait_for_selector('#collegeLeaders button')
            card_ids = page.locator('#teamContent > article').evaluate_all('els => els.map(e => e.id)')
            self.assertEqual(card_ids, ['form', 'collegeLeaders', 'alumni', 'possession'])
            for omitted in ('onThisDay', 'programHistory', 'departures'):
                self.assertEqual(page.locator(f'#{omitted}').count(), 0, omitted)
            page.click('#customizeTeam summary')
            layout_cards = page.locator('#layoutCards > div').evaluate_all('els => els.map(e => e.id)')
            self.assertEqual(layout_cards, ['layout-form', 'layout-collegeLeaders', 'layout-alumni', 'layout-possession'])
            foot = page.inner_text('.homeFoot')
            self.assertIn('are omitted', foot)
            self.assertNotIn('portal entries', foot)
            browser.close()

    def test_demo_nba_notes_match_simulated_data(self):
        for stale in (
            'Only published groups are included',
            'minute shares are not shares of all team minutes',
            '+ includes other teams',
            'A + after a team means totals include multiple teams',
            'multiple NBA teams',
            'No verified photo for this season',
            'no verified photo for this season',
        ):
            self.assertNotIn(stale, self.index, stale)
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright not installed')
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={'width': 1280, 'height': 900})
            page.set_default_timeout(8000)
            url = (self.site / 'index.html').as_uri()
            page.goto(url + '#team=nba:HBR')
            page.wait_for_selector('#units')
            nba_foot = page.inner_text('p.homeFoot')
            self.assertIn('Every five-man unit and pair that shared the floor is included', nba_foot)
            self.assertIn('minute shares cover all team minutes', nba_foot)
            page.goto(url + '#view=nba')
            page.wait_for_selector('#nbaTable tbody tr')
            self.assertEqual(
                page.inner_text('#nbaNote').strip(),
                'Select a player for shot mix, game logs and comparison.',
            )
            page.click('#nbaLab > details summary')
            details_text = page.inner_text('#nbaLab > details')
            self.assertNotIn('multiple teams', details_text)
            self.assertNotIn('verified photo', details_text)
            self.assertIn('Initials are placeholders', details_text)
            browser.close()

    def test_demo_typical_range_description_matches_two_simulated_seasons(self):
        source_html = (Path(__file__).resolve().parent.parent / 'dashboard.html').read_text(encoding='utf8')
        self.assertIn('including college conference tournaments', source_html)
        self.assertNotIn('ten completed regular seasons', self.index)
        self.assertIn(
            'overlapping back-to-back five-game stretches across the two simulated seasons (2024–25 and 2025–26)',
            self.index,
        )
        for league, _, _, first, last in self.data['home']['ranges']:
            self.assertEqual((first, last), (demo.PRIOR_SEASON, demo.CURRENT_SEASON), league)

    def test_demo_methods_visible_and_accurate(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright not installed')
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={'width': 1280, 'height': 900})
            page.set_default_timeout(8000)
            url = (self.site / 'index.html').as_uri()
            page.goto(url)
            page.wait_for_selector('#collegeLeaders button')
            self.assertTrue(page.is_visible('#methods'))
            page.click('#methods')
            page.wait_for_selector('#definitions:visible')
            self.assertEqual(page.inner_text('h1'), 'Methods and definitions')
            self.assertTrue(page.is_visible('#sourceDates'))
            self.assertFalse(page.is_visible('#quality'))
            body = page.inner_text('#definitions')
            dates = page.inner_text('#sourceDates')
            self.assertIn('Fixed sample build, not a live feed.', dates)
            for required in (
                'Here every possession is simulated.',
                'College team rosters pool games using minutes and weight free throws at 0.475 for usage.',
                'NBA Lab computes usage and assist shares from simulated on-court possessions.',
                'overlapping back-to-back five-game stretches across the two simulated seasons (2024–25 and 2025–26)',
                'invented from a fixed random seed',
                'Game logs match season totals exactly.',
            ):
                self.assertIn(required, body, required)
            for forbidden in (
                'ESPN', 'hoopR', 'NBA Stats', 'Sports Reference', 'Bart Torvik',
                '247Sports', 'Rivals', 'RSCI', 'Sumitro', 'FiveThirtyEight', 'Eoin',
                'published ratings', 'ten completed', 'Recruiting follows',
                'Scouting’s SOS', 'zero minutes', 'including overtime', 'Data coverage',
            ):
                self.assertNotIn(forbidden, body, forbidden)
            # Direct #view=methods deep link opens Methods cleanly in a fresh page.
            deep = browser.new_page(viewport={'width': 1280, 'height': 900})
            deep.set_default_timeout(8000)
            deep.goto(url + '#view=methods')
            deep.wait_for_selector('#definitions:visible')
            self.assertEqual(deep.inner_text('h1'), 'Methods and definitions')
            self.assertTrue(deep.is_visible('#sourceDates'))
            self.assertFalse(deep.is_visible('#quality'))
            deep.close()
            browser.close()

    def test_readme_architecture_table_places_nba_lab_and_team_home(self):
        readme = (Path(__file__).resolve().parent.parent / 'README.md').read_text(encoding='utf8')
        section = readme.split('## How it works', 1)[1].split('\n## ', 1)[0]
        rows = {}
        for line in section.splitlines():
            if line.startswith('|') and '---' not in line:
                cells = [c.strip() for c in line.strip('|').split('|')]
                if len(cells) == 2 and cells[0] != 'Step':
                    rows[cells[0]] = cells[1]
        self.assertIn('`nba_lab.py`', rows['Imports checked against recorded SHA-256 fingerprints'])
        self.assertNotIn('`nba_lab.py`', rows['Analytics tables and exports (DuckDB)'])
        self.assertNotIn('`team_home.py`', rows['Analytics tables and exports (DuckDB)'])
        self.assertIn('`research.py`', rows['Analytics tables and exports (DuckDB)'])
        self.assertIn('`team_home.py`', rows['Page assembly and data bundles'])

    def test_demo_builds_without_third_party_packages_and_readme_explains_requirements(self):
        import subprocess
        import sys

        repo = Path(__file__).resolve().parent.parent
        readme = (repo / 'README.md').read_text(encoding='utf8')
        demo_section = readme.split('## Try the demo', 1)[1].split('\n## ', 1)[0]
        test_section = readme.split('## Run the tests', 1)[1].split('\n## ', 1)[0]
        self.assertNotIn('requirements.txt', demo_section)
        self.assertIn('requirements.txt', test_section)
        self.assertIn('not for building the demo', test_section)

        with TemporaryDirectory() as tmp:
            out = Path(tmp) / 'site'
            script = (
                'import importlib.abc, pathlib, sys\n'
                'BLOCKED = {"duckdb", "PIL", "playwright", "tzdata"}\n'
                'class Blocker(importlib.abc.MetaPathFinder):\n'
                '    def find_spec(self, fullname, path, target=None):\n'
                '        if fullname.split(".")[0] in BLOCKED:\n'
                '            raise ModuleNotFoundError(fullname)\n'
                '        return None\n'
                'sys.meta_path.insert(0, Blocker())\n'
                'import demo\n'
                f'demo.build(pathlib.Path({str(out)!r}))\n'
            )
            result = subprocess.run(
                [sys.executable, '-c', script],
                cwd=repo,
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((out / 'index.html').is_file())
            self.assertTrue((out / 'release.json').is_file())


if __name__ == '__main__':
    unittest.main()
