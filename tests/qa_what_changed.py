"""The What changed? report against independent SQL on the build (REVIEW_BUILD and REVIEW_URL)."""
from collections import defaultdict
from functools import cache
import re

from qa_review import DashboardCase, lab, payload, release
from qa_team_page import tenths

YEAR = release()['year']
CELLS = '''() => Object.fromEntries([...document.querySelectorAll('#changeTable tbody tr')].filter(r=>r.cells.length===4)
    .map(r=>[r.cells[0].textContent,[...r.cells].slice(1).map(c=>c.textContent)]))'''
# One full season, prepared the way the page prepares it. Games after the published ratings are left out.
SEASON = '''([league,code]) => {
    const recorded=(games,scale)=>['Est. offense','Est. defense','Est. TO rate','OREB%'].map(label=>gameBoxes.measures(scale).find(m=>m[0]===label))
        .map(([,part])=>gameBoxes.pool(games.filter(g=>part(g).every(Number.isFinite)),part).value);
    if(league==='college')return recorded([...gameBoxes.college(programs[code].boxes).values()],[1,1]);
    const d=nbaSeasons[data.home.year],index=nbaGamesIndex.index(d),clubs=nbaLab.teams.filter(t=>t.season===data.home.year);
    const team=clubs.find(t=>t.team===code),boxes=gameBoxes.nba(d,index,code,clubs,new Map());
    const through=data.release.ratingsThrough||data.release.nbaThrough;
    const rows=index.byTeam.get(code).map(g=>[g[2],g[3],g[5],g[6],null,null,g[0]]);
    return recorded(rows.filter(r=>r[0]<=through).map(r=>boxes.get(r[6])),
        gameBoxes.ratingScale(rows,boxes,[team.off_rating,team.def_rating],through));
}'''


@cache
def college_team():
    """A listed team whose available ten newest games are fully logged on both sides: Duke when it qualifies."""
    found = lab('''WITH logged AS (SELECT game_id,team_id,sum(points) pts,sum(minutes)/5-40 extra FROM games WHERE season=? GROUP BY ALL
            HAVING count(*) FILTER(starter)=5 AND count(starter)=count(*)),
        sides AS (SELECT b.*,extra IS NOT NULL AND b.field_goals_attempted+b.free_throws_attempted+b.total_turnovers+b.offensive_rebounds IS NOT NULL whole
            FROM team_boxes b LEFT JOIN logged l ON l.game_id=b.game_id AND l.team_id=b.team_id AND l.pts=b.team_score
                AND extra>-.5 AND abs(extra-5*round(extra/5))<=.5 WHERE b.season=?),
        recent AS (SELECT a.team_id,a.whole AND b.whole whole,row_number() OVER(PARTITION BY a.team_id ORDER BY a.game_date DESC,a.game_id DESC) n
            FROM sides a JOIN sides b ON a.game_id=b.game_id AND a.team_id=b.opponent_team_id)
        SELECT team_id FROM recent JOIN registry r USING(team_id) WHERE r.season=? AND r.conference IS NOT NULL AND n<=10
        GROUP BY team_id HAVING bool_and(whole) ORDER BY count(*) DESC,team_id<>150,team_id LIMIT 1''', YEAR, YEAR, YEAR)
    return found[0][0]


@cache
def logged_clubs():
    """Clubs whose own games all have starters and offensive rebounds, on both sides. Denver first."""
    extras = payload(f'nba-{YEAR}.js')['extras']
    games, short = defaultdict(set), set()
    for game, team, player in lab('SELECT game_id,team,nba_id FROM nba_logs WHERE season=?', YEAR):
        games[team].add(game)
        if None in extras.get(f'{game}:{team}:{player}', [None]):
            short.add(game)
    return sorted((t for t in games if not games[t] & short), key=lambda t: (t != 'DEN', t))


def nba_team():
    """None on a day when no club qualifies; the checks then cover the college team only."""
    return next(iter(logged_clubs()), None)


@cache
def timed_club():
    """A club whose ten newest logs add up to full games. ESPN rounds minutes, so its games can fall short."""
    logs = defaultdict(list)
    for team, seconds, whole in lab("""SELECT team,sum(seconds),sum(points)=any_value(team_points) FROM nba_logs
            WHERE season=? GROUP BY team,game_id,game_date ORDER BY game_date DESC,game_id DESC""", YEAR):
        extra = float(seconds)/300-48
        logs[team].append(whole and extra > -.5 and abs(extra-5*round(extra/5)) <= .5)
    return next((t for t in logged_clubs() if len(logs[t]) >= 10 and all(logs[t][:10])), None)


def college_games(team):
    """Newest first: date, both scores and every input to the rates, for each side."""
    return lab('''WITH threes AS (SELECT game_id,team_id,sum(three_point_field_goals_made) tpm,sum(three_point_field_goals_attempted) tpa
            FROM games WHERE season=? GROUP BY ALL)
        SELECT a.game_date::VARCHAR,a.game_id::VARCHAR,
            {'pts':a.team_score,'fgm':a.field_goals_made,'fga':a.field_goals_attempted,'fta':a.free_throws_attempted,
             'tov':a.total_turnovers,'orb':a.offensive_rebounds,'drb':a.total_rebounds-a.offensive_rebounds,'tpm':x.tpm,'tpa':x.tpa},
            {'pts':b.team_score,'fgm':b.field_goals_made,'fga':b.field_goals_attempted,'fta':b.free_throws_attempted,
             'tov':b.total_turnovers,'orb':b.offensive_rebounds,'drb':b.total_rebounds-b.offensive_rebounds,'tpm':y.tpm,'tpa':y.tpa}
        FROM team_boxes a JOIN team_boxes b ON a.season=b.season AND a.game_id=b.game_id AND a.team_id=b.opponent_team_id
        JOIN threes x ON x.game_id=a.game_id AND x.team_id=a.team_id JOIN threes y ON y.game_id=b.game_id AND y.team_id=b.team_id
        WHERE a.season=? AND a.team_id=? ORDER BY a.game_date DESC,a.game_id DESC''', YEAR, YEAR, team)


def nba_games(team):
    """The same from player logs. Offensive rebounds are not in the database, so they come from the season file."""
    boards = defaultdict(int)
    for key, extra in payload(f'nba-{YEAR}.js')['extras'].items():
        boards[key.rsplit(':', 1)[0]] += extra[0] or 0
    rows = lab('''WITH sides AS (SELECT game_id,team,opponent,game_date,any_value(team_points) pts,sum(fgm) fgm,sum(fga) fga,sum(fta) fta,
            sum(turnovers) tov,sum(rebounds) reb,sum(three_pm) tpm,sum(three_pa) tpa FROM nba_logs WHERE season=? GROUP BY ALL)
        SELECT a.game_date::VARCHAR,a.game_id,a,b FROM sides a JOIN sides b ON a.game_id=b.game_id AND a.team=b.opponent
        WHERE a.team=? ORDER BY a.game_date DESC,a.game_id DESC''', YEAR, team)
    for _, game, *sides in rows:
        for side in sides:
            side['orb'] = boards[f"{game}:{side['team']}"]
            side['drb'] = side['reb'] - side['orb']
    return rows


def possessions(games):
    return sum((s['fga'] + .475 * s['fta'] + s['tov'] - s['orb']) / 2 for _, _, *pair in games for s in pair)


def windows(sides):
    """Changes between five-game windows as sql/margin_range.sql draws them, worked out game by game."""
    seasons, teams = defaultdict(list), sorted({team for _, team, _ in sides})
    for season, team, margin in sides:
        seasons[season, team].append(margin)
    found = []
    for (season, team), margins in seasons.items():
        for start in range((teams.index(team) + 1 + season) % 10, len(margins) - 9, 10):
            found.append((start + 10, abs(sum(margins[start + 5:start + 10]) - sum(margins[start:start + 5])) / 5))
    return found


@cache
def typical(league, played):
    """The range a team should see after this many finals, from the completed seasons only."""
    last = release()['completed']
    if league == 'nba':
        found = windows(lab('''SELECT season,team,points-allowed FROM nba_game WHERE season BETWEEN ? AND ?
            ORDER BY season,team,game_date,game_id''', last - 9, last))
    else:
        found = windows(lab('''SELECT a.season,a.team_id::VARCHAR,a.team_score-b.team_score FROM team_boxes a
            JOIN team_boxes b ON a.season=b.season AND a.game_id=b.game_id AND a.team_id=b.opponent_team_id
            WHERE a.season_type=2 AND a.season BETWEEN ? AND ? AND (a.season,a.team_id) IN
                (SELECT season,team_id FROM standings WHERE group_name IS NOT NULL)
            ORDER BY a.season,a.team_id,a.game_date,a.game_id''', last - 9, last))
        found = [w for w in found if (w[0] > 20) == (played > 20)]
    sizes = sorted(size for _, size in found)
    at = .8 * (len(sizes) - 1)
    low = sizes[int(at)]
    return float(tenths(round(low + (at - int(at)) * (sizes[int(at) + 1] - low), 9)))


def routes():
    found = [(f'college:{college_team()}', college_games(college_team()))]
    return found + ([(f'nba:{nba_team()}', nba_games(nba_team()))] if nba_team() else [])


def total(games, side, key):
    return sum(g[2 + side][key] for g in games)


def shown(last, before, unit='', count=5):
    if count < 5:
        return [tenths(last) + ('%' if unit else ''), f'— {count}/5', '—']
    delta = tenths(round(last - before, 9))
    sign = '+' if float(delta) > 0 else ''
    return [tenths(v) + ('%' if unit else '') for v in (last, before)] + [('0.0' if float(delta) == 0 else sign + delta) + unit]


class WhatChanged(DashboardCase):
    def open(self, team):
        p = self.page
        p.goto(p.url.split('#')[0] + '#team=' + team)
        p.wait_for_selector('#shotLoad' if team.startswith('nba') else '#collegeLeaders')
        return p

    def window(self, route, games):
        p = self.open(route)
        if len(games) < 5:
            self.assertIn(f'{len(games)} finals this season · 5 needed for a window, 10 to compare.', p.inner_text('#form'))
            self.assertFalse(p.locator('#changeTable').count())
            return None
        return p

    def redraw(self, change, minimum=5):
        """Alter the college team's loaded file, then draw the page again from it."""
        if len(college_games(college_team())) < minimum:
            self.skipTest(f'This box mutation needs {minimum} logged college finals')
        p = self.open(f'college:{college_team()}')
        before = p.evaluate(CELLS)
        p.evaluate('''([id,change])=>{const team=programs[id],year=data.home.year;
            const recent=team.history.filter(g=>g[0]>=`${year-1}-07-01`);new Function('team','recent',change)(team,recent)}''',
                   [college_team(), change])
        p.click('#home')
        p.wait_for_selector('#form')
        return before, p.evaluate(CELLS)

    def close(self, found, expected, message):
        """Allow for halves that the browser and Python round differently."""
        self.assertEqual([re.sub(r'[-+\d.]+', '', v) for v in found], [re.sub(r'[-+\d.]+', '', v) for v in expected], message)
        for a, b in zip(found, expected, strict=True):
            self.assertAlmostEqual(float(a.split('%')[0].split()[0]), float(b.split('%')[0].split()[0]), delta=.1001, msg=message)

    def test_rates_match_sql(self):
        for route, games in routes():
            scale = [1, 1]
            if route.startswith('nba'):
                ratings = lab('SELECT off_rating,def_rating FROM nba_teams WHERE season=? AND team=?', YEAR, nba_team())[0]
                through = release()['ratingsThrough'] or release()['nbaThrough']
                rated = [g for g in games if g[0] <= through]
                scale = [r / (100 * total(rated, i, 'pts') / possessions(rated)) for i, r in enumerate(ratings)]
            last, before = games[:5], games[5:10]
            p = self.window(route, games)
            if not p:
                continue
            cells = p.evaluate(CELLS)
            for label, side, top, bottom, factor, unit in [
                    ('Est. offense', 0, 'pts', None, scale[0], ''), ('Est. defense', 1, 'pts', None, scale[1], ''),
                    ('Est. TO rate', 0, 'tov', None, scale[0], ''), ('Est. opp TO rate', 1, 'tov', None, scale[1], ''),
                    ('3PA share', 0, 'tpa', 'fga', 1, ' pp'), ('Opp 3PA share', 1, 'tpa', 'fga', 1, ' pp'),
                    ('FG%', 0, 'fgm', 'fga', 1, ' pp'), ('Opp FG%', 1, 'fgm', 'fga', 1, ' pp')]:
                values = [100 * factor * total(w, side, top) / (total(w, side, bottom) if bottom else possessions(w)) for w in (last, before) if w]
                with self.subTest(route=route, label=label):
                    self.assertEqual(cells[label], shown(values[0], values[-1], unit, len(before)))
            for side, name in enumerate(('', 'Opp ')):
                shots = [total(w, side, 'fga') for w in (last, before)]
                boards = [total(w, side, 'orb') + total(w, 1 - side, 'drb') for w in (last, before)]
                for label, tops, bottoms, unit in [
                        ('eFG%', [total(w, side, 'fgm') + total(w, side, 'tpm') / 2 for w in (last, before)], shots, ' pp'),
                        ('FT rate', [total(w, side, 'fta') for w in (last, before)], shots, ''),
                        ('OREB%', [total(w, side, 'orb') for w in (last, before)], boards, ' pp')]:
                    with self.subTest(route=route, label=name + label):
                        self.assertEqual(cells.get(name + label), shown(100 * tops[0] / bottoms[0], 100 * tops[1] / bottoms[1] if before else None, unit, len(before)))
            for label, side, key in (('3PM', 0, 'tpm'), ('3PA', 0, 'tpa'), ('Opp 3PM', 1, 'tpm'), ('Opp 3PA', 1, 'tpa')):
                with self.subTest(route=route, label=label):
                    self.assertEqual(cells[label], shown(total(last, side, key) / 5, total(before, side, key) / 5, count=len(before)))

    def test_season_matches_page(self):
        p = self.open(f'college:{college_team()}')
        off, defense, tov, boards = p.evaluate(SEASON, ['college', college_team()])
        strip = p.locator('#teamContent .teamStrip b').all_inner_texts()
        self.assertEqual([f'{off:.1f}', f'{defense:.1f}'], strip[2:4])
        self.assertIn(f'{tov:.1f}', p.locator('#possession .teamLine').filter(has_text='Turnovers').inner_text())
        self.assertIn(f'{boards:.1f}%', p.locator('#possession .teamLine').filter(has_text='Offensive rebound rate').inner_text())
        if not nba_team():
            return
        p = self.open(f'nba:{nba_team()}')
        for team, off, defense in lab('SELECT team,off_rating,def_rating FROM nba_teams WHERE season=?', YEAR):
            if team not in logged_clubs():
                continue
            with self.subTest(team=team):
                found = p.evaluate(SEASON, ['nba', team])
                self.assertAlmostEqual(found[0], off, delta=.05)
                self.assertAlmostEqual(found[1], defense, delta=.05)

    def test_minutes_match_sql(self):
        club = timed_club()
        starts = {(k.split(':')[0], int(k.split(':')[2])): v[3] for k, v in payload(f'nba-{YEAR}.js')['extras'].items()
                  if f':{club}:' in k}
        college = lab('''SELECT game_id::VARCHAR,athlete_id,athlete_display_name,minutes,starter FROM games
            WHERE season=? AND team_id=?''', YEAR, college_team())
        nba = [(g, i, n, s / 60, starts[g, i]) for g, i, n, s in lab('''SELECT l.game_id,l.nba_id,p.name,l.seconds FROM nba_logs l
            JOIN (SELECT nba_id,any_value(name) AS name FROM nba_players WHERE season=? GROUP BY nba_id) p USING(nba_id)
            WHERE l.season=? AND l.team=?''', YEAR, YEAR, club)]
        teams = [(f'college:{college_team()}', college_games(college_team()), college)]
        if club:
            teams.append((f'nba:{club}', nba_games(club), nba))
        for route, games, logs in teams:
            if len(games) < 10:
                self.assertEqual(self.open(route).locator('#changeMinutes tr').count(), 0)
                continue
            windows = [{g[1] for g in games[:5]}, {g[1] for g in games[5:10]}]
            players, bench = defaultdict(lambda: [0, 0]), [0, 0]
            for game, _, name, minutes, starter in logs:
                for i, window in enumerate(windows):
                    if game in window:
                        players[name][i] += minutes / 5
                        bench[i] += 0 if starter else minutes / 5
            largest = sorted((abs(a - b) for a, b in players.values()), reverse=True)[:3]
            p = self.open(route)
            cells = p.evaluate(CELLS)
            names = p.locator('#changeMinutes th button').all_inner_texts()
            with self.subTest(route=route):
                self.assertEqual(len(names), 3)
                for name, size in zip(names, largest, strict=True):
                    self.assertAlmostEqual(abs(players[name][0] - players[name][1]), size, msg='not one of the largest changes')
                    self.close(cells[name], shown(*players[name]), name)
                self.close(cells['Bench'], shown(*bench), 'Bench')
                p.locator('#changeMinutes th button').first.click()
                p.wait_for_selector('#profile[open]' if route.startswith('nba') else '#modal[open]')

    def test_absence_needs_evidence(self):
        found = self.page.evaluate('''() => {
            const line=(id,pts,dnp=false)=>[id,'P'+id,dnp?null:2400,dnp?null:pts,...Array(16).fill(null),dnp];
            const five=[1,2,3,4,5].map(id=>line(id,2));
            const side=players=>gameBoxes.college({g:[{pts:10,players},{pts:8,players:[]}]}).get('g')[0];
            const whole=side([...five,line(6,0,true)]),partial=side([...five.slice(1),line(6,0,true)]);
            return [[whole,1],[whole,6],[whole,7],[partial,1],[partial,6]].map(([s,id])=>gameBoxes.minutes(s,id));
        }''')
        self.assertEqual(found, [40, 0, 0, None, 0])

    def test_missing_rebounds_withhold_nba_rates(self):
        """Published ratings cover every game, so the scale needs a possession estimate for every game."""
        if not nba_team():
            self.skipTest('No club has complete boxes')
        if len(nba_games(nba_team())) < 5:
            self.skipTest('No five-game NBA window to rescale')
        p = self.open(f'nba:{nba_team()}')
        before = p.evaluate(CELLS)
        p.evaluate("""([game,year])=>{for(const [k,v] of Object.entries(nbaSeasons[year].extras))if(k.startsWith(game+':'))v[0]=null}""",
                   [nba_games(nba_team())[-1][1], YEAR])
        p.click('#home')
        p.wait_for_selector('#shotLoad')
        after = p.evaluate(CELLS)
        self.assertIn('Est. offense', before)
        self.assertFalse([label for label in after if label.startswith('Est.')])
        self.assertEqual(after['FG%'], before['FG%'])
        self.assertIn('Estimated rates are withheld', p.inner_text('#changeNote'))
        self.assertNotIn('Est. offense', p.inner_text('#changeNote'))

    def test_recorded_paint_survives_a_partial_log(self):
        self.assertEqual(self.page.evaluate("""() => gameBoxes.college({g:[{pts:70,players:[],totals:{paint:'62'}},{pts:60,players:[],totals:{}}]})
            .get('g').map(s=>s.totals.paint)"""), [62, None])

    def test_missing_box_keeps_windows(self):
        before, after = self.redraw('delete team.boxes[recent[2][6]]', 10)
        self.assertIn('Player minutes', after)
        for label, cells in after.items():
            with self.subTest(label=label):
                self.assertRegex(cells[0], r'^— [0-4]/5$')
                self.assertEqual(cells[2], '—')
                if label != 'Player minutes':
                    self.assertEqual(cells[1], before[label][1], 'the older window moved')
        self.assertEqual(after['Est. offense'][0], '— 4/5')
        self.assertEqual(self.page.locator('#changeMinutes th button').count(), 0)

    def test_one_missing_input_withholds_its_rates(self):
        """The opponent's defensive rebounds count towards the team's offensive rebounding, and nothing else."""
        before, after = self.redraw('const b=team.boxes[recent[1][6]][1];delete b.totals.drb;b.players=[]')
        self.assertEqual(after['OREB%'], ['— 4/5', before['OREB%'][1], '—'])
        for label in ('eFG%', 'FT rate', 'Opp eFG%', 'Opp FT rate', 'Opp OREB%', 'Est. offense'):
            self.assertEqual(after[label], before[label])
        if len(college_games(college_team())) < 10:
            self.assertEqual(after['OREB%'][1], f'— {len(college_games(college_team()))-5}/5')
            return
        self.assertEqual(self.redraw('delete team.boxes[recent[7][6]][0].totals.tpm;team.boxes[recent[7][6]][0].players=[]')[1]['eFG%'][1:], ['— 4/5', '—'])

    def check_range(self, league, played, change):
        """One plain line under the margins that names its seasons and says which side of the range this change is."""
        points, last = typical(league, played), release()['completed']
        stage = '' if league == 'nba' else ' in a team’s first 20 games' if played <= 20 else ' after 20 games'
        side = 'inside' if round(abs(change), 1) <= points else 'outside'
        self.assertEqual(self.page.inner_text('#changeRange'),
                         f'Typical range{stage}: 8 in 10 changes are within ±{points} points '
                         f'({last - 10}–{str(last - 9)[-2:]} to {last - 1}–{str(last)[-2:]}). This change is {side} it.')

    def test_typical_range(self):
        for route, games in routes():
            with self.subTest(route=route):
                p = self.open(route)
                margins = [a['pts'] - b['pts'] for _, _, a, b in games]
                league, team = route.split(':')
                # Finals without player logs still count towards the stage of the season.
                played = lab(f"SELECT count(*) FROM {'nba_game WHERE team' if league == 'nba' else 'team_context WHERE team_id'}=? AND season=?",
                             team, YEAR)[0][0]
                if played < 10:
                    self.assertFalse(p.locator('#changeRange').count())
                    continue
                self.check_range(league, played, (sum(margins[:5]) - sum(margins[5:10])) / 5)
                self.assertEqual(p.evaluate("document.querySelector('.margins').nextElementSibling.id"), 'changeRange')
                p.click('#copyReport')
                report = p.input_value('#reportText').split('\n')
                self.assertEqual(report[3], p.inner_text('#changeRange'))
                self.assertIn('does not adjust for opponents', p.text_content('#changeDetail'))

    def test_range_edges_and_stage(self):
        """A change equal to the range is inside it. College teams move to the later range after 20 games."""
        for played, extra in ((20, 0), (20, 1), (21, 0), (21, -1)):
            size = round(typical('college', played) * 5) * (-1 if extra < 0 else 1) + extra
            with self.subTest(played=played, extra=extra):
                self.redraw(f'''const old=team.history.filter(g=>!recent.includes(g)),base=recent[0];
                    team.history=[...Array({played})].map((_,i)=>{{const g=[...base];g[2]=70+(i?0:{size});g[3]=70;return g}}).concat(old)''', 1)
                self.check_range('college', played, size / 5)

    def test_four_factors_show_first(self):
        for route, games in routes():
            p = self.window(route, games)
            if not p:
                continue
            rows = p.locator('#changeTable tbody:first-of-type th').all_inner_texts()
            self.assertEqual(rows, ['Est. offense', 'Est. defense', 'eFG%', 'Est. TO rate', 'OREB%', 'FT rate', 'Opp win %'])

    def test_partial_log_withholds_minutes(self):
        before, after = self.redraw('const s=team.boxes[recent[7][6]][0];s.players=s.players.filter(p=>!(p[3]>0))', 10)
        self.assertEqual(after['Player minutes'], ['5/5', '— 4/5', '—'])
        self.assertEqual(after['Bench'][1:], ['— 4/5', '—'])
        self.assertEqual(after['Est. offense'], before['Est. offense'], 'team totals are still reported')

    def test_unrecorded_rows_explained_once(self):
        before, after = self.redraw('for(const r of recent)for(const s of team.boxes[r[6]])delete s.totals.paint')
        self.assertIn('3PM', before)
        self.assertFalse({'Paint', 'Opp paint'} & set(after))
        text = self.page.text_content('#form')
        self.assertEqual(text.count('Not recorded in either window: Paint, Opp paint.'), 1)

    def test_paint_uses_recorded_points(self):
        cells, _ = self.redraw('')
        team = payload(f'program-{college_team()}.js')
        games = [g[6] for g in team['history'] if g[0] >= f'{YEAR - 1}-07-01'][:10]
        for i, label in enumerate(('Paint', 'Opp paint')):
            points = [team['boxes'][g][i]['totals'].get('paint') for g in games]
            if None in points:
                self.skipTest('Paint points are missing from a recent box')
            points = [int(v) for v in points]
            self.assertEqual(cells[label], shown(sum(points[:5]) / 5, sum(points[5:]) / 5, count=len(points[5:])))

    def test_seven_finals(self):
        before, after = self.redraw(
            'const drop=new Set(recent.slice(7));team.history=team.history.filter(g=>!drop.has(g))', 7)
        p = self.page
        self.assertEqual(after['Est. offense'], [before['Est. offense'][0], '— 2/5', '—'])
        self.assertEqual(p.locator('#form .margins b').all_inner_texts()[1:], ['—', '—'])
        self.assertEqual(p.locator('#form .gameStrip span').count(), 7)
        self.assertEqual(p.locator('#changeRange').count(), 0, 'a range needs a change to describe')
        self.assertEqual(p.locator('#form a[href*="&game="]').count(), 7)
        self.assertNotIn('NaN', p.text_content('#form'))
        p.click('#copyReport')
        text = p.input_value('#reportText')
        self.assertIn('\nPrior 2: ', text)
        self.assertIn('prior 5 (2 played)', text)
        self.assertNotIn('\nPrior 5: ', text)

    def test_games_behind_each_window(self):
        for route, games in routes():
            p = self.open(route)
            with self.subTest(route=route):
                lines = p.locator('#form .teamLine')
                self.assertEqual(lines.count(), min(len(games), 10))
                for i, (day, game, side, other) in enumerate(games[:10]):
                    text = lines.nth(i).text_content()
                    self.assertIn(day, text)
                    self.assertIn(f"{'W' if side['pts'] > other['pts'] else 'L'} {side['pts']}–{other['pts']}", text)
                    self.assertTrue(lines.nth(i).locator('a[href*="&game="]').get_attribute('href').endswith('&game=' + game))
                if not self.window(route, games):
                    continue
                self.assertFalse(lines.nth(5).is_visible())
                heads = p.locator('#changeTable thead button')
                self.assertEqual(heads.count(), 2 if len(games) > 5 else 1)
                heads.nth(0).press('Enter')
                self.assertEqual(p.evaluate('document.activeElement.textContent'), 'Last 5 games')
                self.assertTrue(0 <= p.evaluate('document.activeElement.getBoundingClientRect().top') < 844)
                if len(games) == 5:
                    continue
                heads.nth(1).press('Enter')
                self.assertEqual(p.evaluate('document.activeElement.textContent'), f'Prior {min(len(games),10)-5} games')
                self.assertTrue(lines.last.is_visible())

    def test_more_numbers_on_demand(self):
        if not nba_team() or len(nba_games(nba_team())) < 5:
            self.skipTest('No complete NBA window for the additional rates')
        p = self.open(f'nba:{nba_team()}')
        more = p.locator('#changeToggle')
        row = p.locator('#changeTable th').filter(has_text=re.compile('^Opp 3PA$'))
        self.assertEqual((more.get_attribute('aria-expanded'), row.is_visible()), ('false', False))
        more.press('Enter')
        self.assertEqual((more.get_attribute('aria-expanded'), row.is_visible()), ('true', True))
        self.assertIn('scaled to match the published season ratings', p.inner_text('#changeDetail'))
        self.assertIn('threes and paint per game', p.inner_text('#changeMore'))
        self.assertTrue(p.evaluate('document.documentElement.scrollWidth<=innerWidth'))
        more.press('Enter')
        self.assertFalse(row.is_visible())

    def test_copy_report(self):
        for route, games in routes():
            through = 'nbaThrough' if route.startswith('nba') else 'collegeThrough'
            p = self.window(route, games)
            if not p:
                continue
            name = p.inner_text('h1')
            self.assertFalse(p.locator('#reportText').is_visible())
            p.locator('#copyReport').press('Enter')
            text = p.input_value('#reportText')
            with self.subTest(route=route):
                self.assertTrue(text.startswith(f'{name} · {YEAR - 1}–{str(YEAR)[-2:]} · What changed?\n'))
                self.assertIn(f'Last 5: {games[4][0]} to {games[0][0]}', text)
                prior = games[5:10]
                if prior:
                    self.assertIn(f'Prior {len(prior)}: {prior[-1][0]} to {prior[0][0]}', text)
                else:
                    self.assertNotIn('\nPrior ', text)
                self.assertIn(f'Snapshot: finals through {release()[through]}', text)
                address = p.url.split('#')[0]
                self.assertIn(('' if address.startswith('file:') else address) + '#team=' + route, text)
                self.assertIn('Live page', text)
                self.assertEqual('Minutes per team game' in text, len(games) >= 10)
                for day, _, side, other in games[:10]:
                    self.assertEqual(text.count(f'{day} '), 1 + (day in (games[4][0], prior[-1][0] if prior else None)), 'each game once')
                for label, cells in p.evaluate(CELLS).items():
                    line = f'{label}: {" | ".join(cells)}\n'
                    self.assertEqual(line in text, p.locator('#changeTable th').get_by_text(label, exact=True).is_visible(), line)
                self.assertRegex(p.inner_text('#reportNote'), 'Copied|Copy the selected text')
                self.assertTrue(p.evaluate('document.documentElement.scrollWidth<=innerWidth'))
