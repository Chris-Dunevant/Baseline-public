"""Build a self-contained static demo site in demo-site/ from invented basketball data."""
from collections import defaultdict
from datetime import date, timedelta
from itertools import combinations
import json
import math
from pathlib import Path
import random
import re
import shutil

import college_game_boxes
import dashboard_data
import dev

SEED = 20260401
BUILT = '2026-04-01T00:00:00+00:00'
CURRENT_SEASON = 2026
PRIOR_SEASON = 2025
ALUMNI_COLLEGE_SEASON = 2024
OUT = dev.ROOT / 'demo-site'

NBA_EAST = [
    ('HBR', 'Harbor Pilots'),
    ('BCH', 'Birchwood Owls'),
    ('FRG', 'Foundry Stags'),
    ('MRN', 'Meridian Comets'),
]
NBA_WEST = [
    ('CYN', 'Canyon Foxes'),
    ('RVR', 'Riverbend Cranes'),
    ('PKW', 'Pinecrest Lynx'),
    ('SLV', 'Silverleaf Falcons'),
]
NBA_CLUBS = NBA_EAST + NBA_WEST
NBA_EAST_CODES = [code for code, _ in NBA_EAST]
NBA_WEST_CODES = [code for code, _ in NBA_WEST]
DEFAULT_NBA_TEAM = 'HBR'

COLLEGE_CONFERENCES = {
    'Coastal Valley Conference': [
        (9001, 'Alder State'),
        (9002, 'Bayview Tech'),
        (9003, 'Cedar Ridge'),
        (9004, 'Driftwood College'),
    ],
    'Summit Basin Conference': [
        (9005, 'Fernbrook State'),
        (9006, 'Granite Hollow'),
        (9007, 'Ironwood Tech'),
        (9008, 'Juniper Valley'),
    ],
}
COLLEGE_SCHOOLS = [
    (tid, name, conf)
    for conf, members in COLLEGE_CONFERENCES.items()
    for tid, name in members
]
DEFAULT_COLLEGE_TEAM = '9001'
DEFAULT_COMPARE_IDS = [51001, 51009]  # the lead guards of two clubs

FIRST_NAMES = [
    'Aiden', 'Bram', 'Caleb', 'Dante', 'Eli', 'Finn', 'Gavin', 'Hector',
    'Isaac', 'Jonah', 'Kieran', 'Liam', 'Mateo', 'Nolan', 'Owen', 'Peyton',
    'Quentin', 'Rowan', 'Simon', 'Tobias', 'Uriel', 'Vance', 'Wesley', 'Xavier',
    'Yusuf', 'Zane', 'Arthur', 'Bennett', 'Callum', 'Declan', 'Emmett', 'Felix',
]
LAST_NAMES = [
    'Albright', 'Barrow', 'Caldwell', 'Dalton', 'Ellison', 'Fletcher', 'Garrison', 'Halstead',
    'Iversen', 'Jarrett', 'Kendrick', 'Langston', 'Merritt', 'Northrop', 'Osborne', 'Prescott',
    'Quinlan', 'Redmond', 'Sutton', 'Thatcher', 'Umberland', 'Vaughan', 'Whitaker', 'Yarbrough',
    'Ziegler', 'Ashford', 'Beckett', 'Corbin', 'Draper', 'Everett', 'Fairbanks', 'Harlan',
]
COUNTRIES = ['USA', 'USA', 'USA', 'USA', 'Canada', 'Spain', 'France', 'Australia', 'Germany', 'Lithuania']
ZONES_TWO = ['0–3 ft', '4–9 ft', '10–15 ft', '16+ ft 2']
ZONES_THREE = ['Corner 3', 'Other 3']

SCOUT_COLUMNS = [
    'name', 'school', 'conference', 'season', 'gp', 'ppg', 'mpg', 'ts_pct', 'usage_pct',
    'sos', 'volatility', 'pts100', 'form_change', 'surge', 'role_change', 'rate_change',
    'clean_gp', 'last5', 'prior10', 'rpg', 'apg', 'athlete_id', 'team_id',
    *dashboard_data.SCOUT_FIELDS,
]
NBA_PLAYER_FIELDS = [
    'season', 'nba_id', 'player_id', 'name', 'team', 'team_count', 'games', 'minutes',
    'points', 'rebounds', 'assists', 'steals', 'blocks', 'turnovers',
    'fgm', 'fga', 'three_pm', 'three_pa', 'ftm', 'fta',
    'ppg', 'rpg', 'apg', 'mpg',
    'fg_pct', 'two_pct', 'three_pct', 'ft_pct', 'efg_pct', 'ts_pct',
    'off_rating', 'def_rating', 'net_rating', 'pace', 'poss', 'ast_pct', 'reb_pct', 'usage_pct',
    'age', 'height_in', 'weight_lb', 'country', 'wingspan_in', 'standing_reach_in',
    'tracking_gp', 'drives', 'drive_pts', 'passes', 'potential_ast', 'ast_created',
    'touches', 'seconds_per_touch', 'catch_fga', 'catch_efg', 'pull_fga', 'pull_efg',
    'photo', 'logo',
]
NBA_TEAM_FIELDS = [
    'season', 'team', 'name', 'games', 'wins',
    'points', 'rebounds', 'assists', 'steals', 'blocks', 'turnovers',
    'fgm', 'fga', 'three_pm', 'three_pa', 'ftm', 'fta',
    'off_rating', 'def_rating', 'net_rating', 'pace', 'poss', 'ast_pct', 'reb_pct',
    'win_pct', 'ppg', 'rpg', 'apg',
    'fg_pct', 'two_pct', 'three_pct', 'ft_pct', 'efg_pct', 'ts_pct',
    'logo',
]
CAREER_FIELDS = [
    'player_id', 'name', 'season', 'level', 'team', 'games',
    'ppg', 'rpg', 'apg', 'efg_pct', 'ts_pct', 'scoring_discrepancy',
]


def safe_pct(num, den, scale=100.0):
    return round(scale * num / den, 4) if den else None


def safe_div(num, den, digits=4):
    return round(num / den, digits) if den else None


def round_robin_rounds(team_ids, num_rounds):
    """Deterministic double round-robin schedule using the circle method."""
    n = len(team_ids)
    assert n % 2 == 0
    order = list(team_ids)
    single = []
    for r in range(n - 1):
        pairs = []
        for i in range(n // 2):
            a, b = order[i], order[n - 1 - i]
            if (r + i) % 2 == 0:
                pairs.append((a, b))
            else:
                pairs.append((b, a))
        single.append(pairs)
        order = [order[0], order[-1], *order[1:-1]]
    double = single + [[(away, home) for home, away in rnd] for rnd in single]
    return double[:num_rounds]


def allocate_integer_sum(weights, total):
    """Split an integer total proportionally to positive weights with exact sum."""
    s = sum(weights)
    raw = [w * total / s for w in weights]
    floored = [int(math.floor(x)) for x in raw]
    rem = total - sum(floored)
    order = sorted(range(len(weights)), key=lambda i: (raw[i] - floored[i], -i), reverse=True)
    for i in order[:rem]:
        floored[i] += 1
    return floored


def build_roster_templates(rng, count_teams, start_pid, start_ext_id, league, team_list, used_names):
    """Create 8 invented players per team with distinct names and realistic archetypes."""
    # Role archetypes: PG, SG, SF, PF, C starters + 3 bench (G, F, C/F)
    roles = [
        ('G', True, 33, 1.28, 0.34, 0.25, 1.35, 0.65, 74, 192),
        ('G', True, 31, 1.15, 0.42, 0.22, 0.90, 0.80, 76, 204),
        ('F', True, 30, 1.05, 0.36, 0.22, 0.72, 1.10, 79, 218),
        ('F', True, 29, 0.98, 0.24, 0.24, 0.62, 1.45, 81, 232),
        ('C', True, 27, 0.92, 0.08, 0.28, 0.50, 1.85, 83, 248),
        ('G', False, 20, 0.82, 0.38, 0.20, 0.85, 0.70, 75, 196),
        ('F', False, 17, 0.76, 0.32, 0.20, 0.55, 1.15, 79, 216),
        ('C', False, 13, 0.68, 0.10, 0.24, 0.42, 1.55, 82, 238),
    ]
    rosters = {}
    pid = start_pid
    ext = start_ext_id
    for idx, team_info in enumerate(team_list):
        tid = team_info[0]
        team_strength = 1.0 + (0.045 - 0.012 * idx) + rng.uniform(-0.015, 0.015)
        players = []
        team_first, team_last = set(), set()
        for slot, (pos, starter, base_min, shot_rate, three_share, ft_rate, ast_rate, reb_rate, h_base, w_base) in enumerate(roles):
            while True:
                first, last = rng.choice(FIRST_NAMES), rng.choice(LAST_NAMES)
                name = f'{first} {last}'
                if first not in team_first and last not in team_last and name not in used_names:
                    team_first.add(first)
                    team_last.add(last)
                    used_names.add(name)
                    break
            height = h_base + rng.randint(-1, 2)
            weight = w_base + rng.randint(-8, 10)
            players.append({
                'player_id': pid,
                'ext_id': ext,
                'name': name,
                'team': tid,
                'pos': pos,
                'starter': starter,
                'slot': slot,
                'base_min': base_min,
                'shot_rate': shot_rate * team_strength * rng.uniform(0.92, 1.08),
                'three_share': max(0.04, min(0.55, three_share + rng.uniform(-0.05, 0.05))),
                'two_pct': min(0.66, max(0.44, (0.56 if pos == 'C' else 0.51) + (team_strength - 1.0) * 0.25 + rng.uniform(-0.03, 0.03))),
                'three_pct': min(0.43, max(0.28, 0.36 + (team_strength - 1.0) * 0.18 + rng.uniform(-0.03, 0.03))),
                'ft_pct': min(0.90, max(0.66, (0.72 if pos == 'C' else 0.81) + rng.uniform(-0.04, 0.04))),
                'ft_rate': ft_rate,
                'ast_rate': ast_rate,
                'reb_rate': reb_rate,
                'tov_rate': rng.uniform(0.11, 0.17),
                'age': rng.randint(20, 31) if league == 'nba' else rng.randint(18, 22),
                'height_in': height,
                'weight_lb': weight,
                'wingspan_in': height + rng.randint(2, 6),
                'standing_reach_in': height + rng.randint(22, 27),
                'country': rng.choice(COUNTRIES),
            })
            pid += 1
            ext += 1
        rosters[tid] = players
    return rosters


# Averages per game that set how often each event follows another. Everything else comes from the players.
STEAL_SHARE = 0.55      # of turnovers
BLOCK_SHARE = 0.10      # of missed twos
PASS_SHARE = 0.60       # of shots come off a pass, which is an assist if the shot drops
CATCH_SHARE = 0.60      # of those are catch-and-shoot; the rest are cuts and rolls
PULL_SHARE = 0.45       # of shots without a pass are pull-ups; the rest are drives
DRIVE_SHARE = 0.35      # of passes to a shooter, and of turnovers, end a drive
REBOUND_SPLIT = (0.25, 0.92)  # offence, then defence; the rest go out of bounds and count for nobody
LOOSE_FOUL = 0.09       # fouls away from a shot, per attempt to score
STATS = ('pts', 'reb', 'orb', 'drb', 'ast', 'stl', 'blk', 'tov', 'fgm', 'fga', 'two_pm', 'two_pa', 'tpm', 'tpa', 'ftm', 'fta', 'pf')
# Counted from the same possessions, for ratings and the NBA Lab tracking columns.
TRACKED = ('poss', 'drives', 'drive_pts', 'potential_ast', 'ast_pts', 'catch_fga', 'catch_fgm', 'catch_tpm', 'pull_fga', 'pull_fgm', 'pull_tpm')
COUNTED = STATS + TRACKED


def rotation(rng, players, regulation, round_idx, is_featured):
    """Whole minutes for each active player, and who is on the floor in each minute."""
    active, weights = [], []
    for p in players:
        if p['slot'] == 7 and rng.random() < 0.12 and not (is_featured and round_idx >= 9):
            continue  # occasional rest for the eighth man
        w = float(p['base_min'])
        if is_featured:
            # A rotation change late in the season, for "What changed?" to find.
            if round_idx >= 9:
                w += {5: 6.5, 0: 3.0, 4: -4.5, 6: -4.0}.get(p['slot'], 0)
            elif round_idx >= 4:
                w += {5: -3.0, 4: 3.5}.get(p['slot'], 0)
        active.append(p)
        weights.append(max(6.0, w * rng.uniform(0.90, 1.10)))
    minutes = allocate_integer_sum(weights, regulation * 5)
    while max(minutes) > regulation:
        minutes[minutes.index(max(minutes))] -= 1
        minutes[minutes.index(min(minutes))] += 1

    # Fill five places on the floor one after another. Nobody plays more than the whole game,
    # so a player split between two places never holds both in the same minute.
    order = rng.choice([(0, 5, 1, 6, 2, 7, 3, 4), (5, 0, 1, 6, 2, 3, 7, 4)])
    turns = [i for slot in order for i, p in enumerate(active) if p['slot'] == slot for _ in range(minutes[i])]
    floor = [[turns[place * regulation + m] for place in range(5)] for m in range(regulation)]
    starters = {i for i, p in enumerate(active) if p['starter']}
    tip = max(range(regulation), key=lambda m: (len(starters & set(floor[m])), -m))
    floor = floor[tip:] + floor[:tip]

    lines = [{'player': p, 'seconds': mins * 60, 'starter': p['starter'], **dict.fromkeys(COUNTED, 0)}
             for p, mins in zip(active, minutes)]
    return lines, floor


def simulate_game(rng, sides, regulation, trips, boosts):
    """Play a game one possession at a time, so the two box scores cannot contradict each other.

    `sides` holds (lines, floor) for home and away. Adds each player's on-court totals and plus/minus, and
    returns each side's totals for every minute.
    """
    foul_limit = 5 if regulation == 48 else 4  # nobody fouls out
    ledger = [[dict.fromkeys(COUNTED, 0) for _ in range(regulation)] for _ in sides]

    def credit(side, minute, i, **stats):
        for key, value in stats.items():
            sides[side][0][i][key] += value
            ledger[side][minute][key] += value

    def pick(side, minute, weight, leave_out=None):
        on = [i for i in sides[side][1][minute] if i != leave_out]
        return rng.choices(on, [weight(sides[side][0][i]['player']) for i in on])[0]

    def foul(side, minute):
        able = [i for i in sides[side][1][minute] if sides[side][0][i]['pf'] < foul_limit]
        if able:
            credit(side, minute, rng.choice(able), pf=1)
        return bool(able)

    def rebound(side, minute):
        """True when the shooting side keeps the ball."""
        roll = rng.random()
        if roll < REBOUND_SPLIT[0]:
            credit(side, minute, pick(side, minute, lambda p: p['reb_rate']), reb=1, orb=1)
            return True
        if roll < REBOUND_SPLIT[1]:
            credit(1 - side, minute, pick(1 - side, minute, lambda p: p['reb_rate']), reb=1, drb=1)
        return False

    def possession(side, minute):
        other, boost = 1 - side, boosts[side]
        ledger[side][minute]['poss'] += 1
        while True:
            i = pick(side, minute, lambda p: p['shot_rate'])
            p = sides[side][0][i]['player']
            if rng.random() < LOOSE_FOUL:
                foul(other, minute)
            if rng.random() < p['tov_rate'] * (1.0 - boost * 0.6):
                credit(side, minute, i, tov=1, drives=int(rng.random() < DRIVE_SHARE))
                if rng.random() < STEAL_SHARE:
                    credit(other, minute, pick(other, minute, lambda q: 1.4 if q['pos'] == 'G' else 1.0), stl=1)
                return
            if rng.random() < p['ft_rate'] * 0.44 and foul(other, minute):
                made = [rng.random() < p['ft_pct'] for _ in range(2)]
                credit(side, minute, i, fta=2, ftm=sum(made), pts=sum(made), drives=1, drive_pts=sum(made))
                if made[1] or not rebound(side, minute):
                    return
                continue
            three = rng.random() < p['three_share']
            chance = min(0.55, max(0.18, p['three_pct'] + boost * 0.8)) if three else min(0.78, max(0.32, p['two_pct'] + boost))
            kind = 'tp' if three else 'two_p'
            credit(side, minute, i, fga=1, **{kind + 'a': 1})
            passer = pick(side, minute, lambda q: q['ast_rate'], i) if rng.random() < PASS_SHARE else None
            if passer is not None:
                credit(side, minute, passer, potential_ast=1, drives=int(rng.random() < DRIVE_SHARE))
                style = 'catch' if three or rng.random() < CATCH_SHARE else None
            else:
                style = 'pull' if three or rng.random() < PULL_SHARE else 'drive'
            if style == 'drive':
                credit(side, minute, i, drives=1)
            elif style:
                credit(side, minute, i, **{style + '_fga': 1})
            if rng.random() < chance:
                points = 3 if three else 2
                credit(side, minute, i, fgm=1, pts=points, **{kind + 'm': 1})
                if style == 'drive':
                    credit(side, minute, i, drive_pts=points)
                elif style:
                    credit(side, minute, i, **{style + '_fgm': 1, style + '_tpm': int(three)})
                if passer is not None:
                    credit(side, minute, passer, ast=1, ast_pts=points)
                return
            if not three and rng.random() < BLOCK_SHARE:
                credit(other, minute, pick(other, minute, lambda q: 4.0 if q['pos'] == 'C' else 1.0), blk=1)
            if not rebound(side, minute):
                return

    for n in range(trips):
        for side in (0, 1):
            possession(side, n * regulation // trips)
    # Settle a tie with possessions in the last minute rather than an overtime.
    while sum(m['pts'] for m in ledger[0]) == sum(m['pts'] for m in ledger[1]):
        for side in (0, 1):
            possession(side, regulation - 1)

    for side, (lines, floor) in enumerate(sides):
        for i, row in enumerate(lines):
            played = [m for m in range(regulation) if i in floor[m]]
            row['on'] = {key: sum(ledger[side][m][key] for m in played) for key in COUNTED}
            row['against'] = {key: sum(ledger[1 - side][m][key] for m in played) for key in COUNTED}
            row['pm'] = row['on']['pts'] - row['against']['pts']
    return ledger


def simulate_season(rng, league, season, team_list, rosters, num_rounds, start_day, featured_tid):
    """Simulate a full season of games, returning game sides and player box scores."""
    regulation = 48 if league == 'nba' else 40
    base_trips = 98 if league == 'nba' else 68
    rounds = round_robin_rounds([t[0] for t in team_list], num_rounds)
    games = []
    gid_counter = (2000000 if league == 'nba' else 4000000) + season * 1000
    for r_idx, pairs in enumerate(rounds):
        day = (start_day + timedelta(days=r_idx * 4)).isoformat()
        for home_tid, away_tid in pairs:
            gid_counter += 1

            def boost_for(tid, opp_tid):
                b = 0.015 if tid == home_tid else -0.010
                if season == CURRENT_SEASON and featured_tid in (tid, opp_tid):
                    if r_idx >= 9:
                        b += 0.038 if tid == featured_tid else -0.028
                    elif r_idx >= 4:
                        b += -0.024 if tid == featured_tid else 0.018
                return b

            tids = (home_tid, away_tid)
            sides = [rotation(rng, rosters[tid], regulation, r_idx, season == CURRENT_SEASON and tid == featured_tid) for tid in tids]
            trips = int(round(base_trips * rng.uniform(0.95, 1.06)))
            ledger = simulate_game(rng, sides, regulation, trips, (boost_for(home_tid, away_tid), boost_for(away_tid, home_tid)))

            length = regulation // (4 if league == 'nba' else 2)
            game = {
                'gid': f'D{gid_counter}' if league == 'nba' else str(gid_counter),
                'season': season, 'day': day, 'home': home_tid, 'away': away_tid,
            }
            for side, name in enumerate(('home', 'away')):
                twos = sum(m['two_pm'] for m in ledger[side])
                game[name + '_lines'] = sides[side][0]
                game[name + '_pts'] = sum(m['pts'] for m in ledger[side])
                game[name + '_periods'] = [sum(m['pts'] for m in ledger[side][start:start + length]) for start in range(0, regulation, length)]
                game[name + '_paint'] = 2 * int(round(twos * rng.uniform(0.62, 0.78)))
                game[name + '_floor'] = [
                    (tuple(sorted(sides[side][0][i]['player']['ext_id'] for i in five)), ledger[side][m], ledger[1 - side][m])
                    for m, five in enumerate(sides[side][1])
                ]
            games.append(game)
    return games


def side_totals(lines):
    return {k: sum(x[k] for x in lines) for k in (*COUNTED, 'seconds')}


def box_possessions(t_a, t_b):
    pa = t_a['fga'] + 0.475 * t_a['fta'] + t_a['tov'] - t_a['orb']
    pb = t_b['fga'] + 0.475 * t_b['fta'] + t_b['tov'] - t_b['orb']
    return (pa + pb) / 2.0


def lineup_rows(games):
    """Season totals for every five-man unit and pair, added up from the minutes they shared."""
    acc = {}
    for g in games:
        for name in ('home', 'away'):
            for five, own, opp in g[name + '_floor']:
                for members in (five, *combinations(five, 2)):
                    a = acc.setdefault((g[name], members), {'games': set(), 'minutes': 0, 'allowed': 0, **dict.fromkeys(COUNTED, 0)})
                    a['games'].add(g['gid'])
                    a['minutes'] += 1
                    a['allowed'] += opp['pts']
                    for key in COUNTED:
                        a[key] += own[key]
    rows = []
    for (team, members), a in sorted(acc.items()):
        off, defense = (round(100.0 * a[key] / a['poss'], 1) for key in ('pts', 'allowed'))
        rows.append([
            team, '-'.join(map(str, members)), len(members), len(a['games']), float(a['minutes']), a['poss'],
            off, defense, round(off - defense, 1), round(48.0 * a['poss'] / a['minutes'], 1),
            round(100.0 * (a['fgm'] + 0.5 * a['tpm']) / a['fga'], 2) if a['fga'] else None,
            round(50.0 * a['pts'] / (a['fga'] + 0.44 * a['fta']), 2) if a['fga'] + a['fta'] else None,
        ])
    return rows


def build_nba_season_artifacts(rng, season, games, rosters):
    """Aggregate exact NBA team/player season totals and sidecar payloads from simulated games."""
    club_names = dict(NBA_CLUBS)
    team_acc = {
        code: defaultdict(float, games=0, wins=0, poss=0.0, opp_pts=0, opp_reb=0)
        for code, _ in NBA_CLUBS
    }
    player_acc = {}
    player_meta = {}
    for code, plist in rosters.items():
        for p in plist:
            player_meta[p['ext_id']] = p
            player_acc[p['ext_id']] = defaultdict(float, games=0, poss=0.0)

    game_rows = []
    log_rows = []
    extras = {}
    context = {}

    pregame_input = []
    for g in games:
        pregame_input.append((g['gid'], g['day'], g['home'], g['home_pts'], g['away_pts']))
        pregame_input.append((g['gid'], g['day'], g['away'], g['away_pts'], g['home_pts']))
    pregame_rates = college_game_boxes.pregame(pregame_input)

    for g in games:
        ht = side_totals(g['home_lines'])
        at = side_totals(g['away_lines'])
        poss = sum(m['poss'] for _, m, _ in g['home_floor'])
        for code, opp, is_home, pts, allowed, lines, own_t, opp_t, periods, paint in [
            (g['home'], g['away'], 1, g['home_pts'], g['away_pts'], g['home_lines'], ht, at, g['home_periods'], g['home_paint']),
            (g['away'], g['home'], 0, g['away_pts'], g['home_pts'], g['away_lines'], at, ht, g['away_periods'], g['away_paint']),
        ]:
            game_rows.append([g['gid'], code, g['day'], opp, is_home, pts, allowed])
            context[f"{g['gid']}:{code}"] = {
                'pregame': pregame_rates.get((g['gid'], code)),
                'periods': periods,
                'paint': paint,
            }
            ta = team_acc[code]
            ta['games'] += 1
            ta['wins'] += 1 if pts > allowed else 0
            ta['poss'] += poss
            ta['opp_pts'] += allowed
            ta['opp_reb'] += opp_t['reb']
            for k in ('pts', 'reb', 'ast', 'stl', 'blk', 'tov', 'fgm', 'fga', 'tpm', 'tpa', 'ftm', 'fta'):
                ta[k] += own_t[k]

            for row in lines:
                nid = row['player']['ext_id']
                log_rows.append([
                    g['gid'], code, nid, row['seconds'], row['pts'], row['reb'], row['ast'],
                    row['stl'], row['blk'], row['tov'], row['fgm'], row['fga'],
                    row['tpm'], row['tpa'], row['ftm'], row['fta'], row['pm'],
                ])
                extras[f"{g['gid']}:{code}:{nid}"] = [row['orb'], row['drb'], row['pf'], row['starter']]
                pa = player_acc[nid]
                pa['games'] += 1
                pa['seconds'] += row['seconds']
                for k in ('pts', 'reb', 'ast', 'stl', 'blk', 'tov', 'fgm', 'fga', 'two_pm', 'two_pa', 'tpm', 'tpa', 'ftm', 'fta', *TRACKED[1:]):
                    pa[k] += row[k]
                on, against = row['on'], row['against']
                pa['poss'] += on['poss']
                pa['team_plays'] += on['fga'] + 0.44 * on['fta'] + on['tov']
                pa['team_fgm'] += on['fgm']
                pa['team_reb'] += on['reb']
                pa['opp_reb'] += against['reb']
                pa['team_pts'] += on['pts']
                pa['opp_pts'] += against['pts']

    team_rows = []
    for code, name in NBA_CLUBS:
        ta = team_acc[code]
        gp = int(ta['games'])
        wins = int(ta['wins'])
        pts = int(ta['pts'])
        reb = int(ta['reb'])
        ast = int(ta['ast'])
        stl = int(ta['stl'])
        blk = int(ta['blk'])
        tov = int(ta['tov'])
        fgm = int(ta['fgm'])
        fga = int(ta['fga'])
        tpm = int(ta['tpm'])
        tpa = int(ta['tpa'])
        ftm = int(ta['ftm'])
        fta = int(ta['fta'])
        poss_int = int(round(ta['poss']))
        off_rtg = round(100.0 * pts / poss_int, 4)
        def_rtg = round(100.0 * ta['opp_pts'] / poss_int, 4)
        net_rtg = round(off_rtg - def_rtg, 4)
        pace = round(poss_int / gp, 4)
        ast_pct = safe_pct(ast, fgm)
        reb_pct = safe_pct(reb, reb + ta['opp_reb'])
        team_rows.append([
            season, code, name, gp, wins,
            pts, reb, ast, stl, blk, tov, fgm, fga, tpm, tpa, ftm, fta,
            off_rtg, def_rtg, net_rtg, pace, poss_int, ast_pct, reb_pct,
            safe_pct(wins, gp), safe_div(pts, gp), safe_div(reb, gp), safe_div(ast, gp),
            safe_pct(fgm, fga), safe_pct(fgm - tpm, fga - tpa), safe_pct(tpm, tpa),
            safe_pct(ftm, fta), safe_pct(fgm + 0.5 * tpm, fga), safe_pct(pts, 2 * (fga + 0.44 * fta)),
            None,
        ])
    team_rows.sort(key=lambda r: (-r[5], r[1]))

    player_rows = []
    zones = []
    for nid, p in sorted(player_meta.items()):
        pa = player_acc[nid]
        gp = int(pa['games'])
        if gp == 0:
            continue
        minutes = round(pa['seconds'] / 60.0, 4)
        pts = int(pa['pts'])
        reb = int(pa['reb'])
        ast = int(pa['ast'])
        stl = int(pa['stl'])
        blk = int(pa['blk'])
        tov = int(pa['tov'])
        fgm = int(pa['fgm'])
        fga = int(pa['fga'])
        two_pm = int(pa['two_pm'])
        two_pa = int(pa['two_pa'])
        tpm = int(pa['tpm'])
        tpa = int(pa['tpa'])
        ftm = int(pa['ftm'])
        fta = int(pa['fta'])
        poss = max(1, int(round(pa['poss'])))
        off_rtg = round(100.0 * pa['team_pts'] / poss, 4)
        def_rtg = round(100.0 * pa['opp_pts'] / poss, 4)
        net_rtg = round(off_rtg - def_rtg, 4)
        p_plays = fga + 0.44 * fta + tov
        usg_pct = safe_pct(p_plays, pa['team_plays'])
        ast_pct = safe_pct(ast, max(1.0, pa['team_fgm'] - fgm))
        reb_pct = safe_pct(reb, pa['team_reb'] + pa['opp_reb'])

        # Tracking stats consistent with games played and assists/drives.
        tgp = gp
        passes = max(int(pa['potential_ast']), int(round(minutes * (1.45 if p['pos'] == 'G' else 0.95))))
        touches = passes + fga + tov + math.ceil(fta / 2)
        sec_per_touch = round(rng.uniform(2.1, 4.6) if p['pos'] == 'G' else rng.uniform(1.4, 2.7), 2)
        catch_efg, pull_efg = (safe_pct(pa[k + '_fgm'] + 0.5 * pa[k + '_tpm'], pa[k + '_fga']) for k in ('catch', 'pull'))

        player_rows.append([
            season, nid, p['player_id'], p['name'], p['team'], 1, gp, minutes,
            pts, reb, ast, stl, blk, tov, fgm, fga, tpm, tpa, ftm, fta,
            safe_div(pts, gp), safe_div(reb, gp), safe_div(ast, gp), safe_div(minutes, gp),
            safe_pct(fgm, fga), safe_pct(two_pm, two_pa), safe_pct(tpm, tpa),
            safe_pct(ftm, fta), safe_pct(fgm + 0.5 * tpm, fga), safe_pct(pts, 2 * (fga + 0.44 * fta)),
            off_rtg, def_rtg, net_rtg, round(48.0 * poss / minutes, 4), poss, ast_pct, reb_pct, usg_pct,
            float(p['age'] - (CURRENT_SEASON - season)), p['height_in'], p['weight_lb'], p['country'],
            p['wingspan_in'], p['standing_reach_in'],
            tgp, int(pa['drives']), int(pa['drive_pts']), passes, int(pa['potential_ast']), int(pa['ast_pts']),
            touches, sec_per_touch, int(pa['catch_fga']), catch_efg, int(pa['pull_fga']), pull_efg,
            None, None,
        ])

        # Split exact season 2PA/2PM and 3PA/3PM across shot zones so zone sums == season FGM/FGA.
        two_w = [0.46, 0.22, 0.16, 0.16] if p['pos'] == 'C' else [0.34, 0.24, 0.22, 0.20]
        two_att = allocate_integer_sum(two_w, two_pa)
        two_made = allocate_integer_sum([a * w for a, w in zip(two_att, [1.22, 1.0, 0.92, 0.85])] if sum(two_att) else [1]*4, two_pm)
        for i in range(4):
            if two_made[i] > two_att[i]:
                excess = two_made[i] - two_att[i]
                two_made[i] = two_att[i]
                for j in range(4):
                    room = two_att[j] - two_made[j]
                    take = min(excess, room)
                    two_made[j] += take
                    excess -= take
        for z, m, a in zip(ZONES_TWO, two_made, two_att):
            if a > 0:
                zones.append([nid, p['team'], z, m, a])

        three_att = allocate_integer_sum([0.32, 0.68], tpa)
        three_made = allocate_integer_sum([three_att[0] * 1.12, three_att[1] * 0.96] if sum(three_att) else [1, 1], tpm)
        for i in range(2):
            if three_made[i] > three_att[i]:
                excess = three_made[i] - three_att[i]
                three_made[i] = three_att[i]
                three_made[1 - i] += excess
        for z, m, a in zip(ZONES_THREE, three_made, three_att):
            if a > 0:
                zones.append([nid, p['team'], z, m, a])

    player_rows.sort(key=lambda r: (-r[8], r[1]))

    sidecar = {
        'games': game_rows,
        'logs': log_rows,
        'groups': lineup_rows(games),
        'zones': zones,
        'extras': extras,
        'aliases': {},
        'per100': sorted(player_meta),
        'context': context,
    }
    return team_rows, player_rows, sidecar


def build_college_artifacts(games, rosters, alumni_by_school):
    """Build program-<tid>.js payloads, data['home'] metrics/peers/confGames, and college-2026.js."""
    school_info = {tid: (name, conf) for tid, name, conf in COLLEGE_SCHOOLS}
    pregame_input = []
    for g in games:
        pregame_input.append((g['gid'], g['day'], g['home'], g['home_pts'], g['away_pts']))
        pregame_input.append((g['gid'], g['day'], g['away'], g['away_pts'], g['home_pts']))
    pregame_rates = college_game_boxes.pregame(pregame_input)

    team_games = defaultdict(list)
    team_boxes = defaultdict(dict)
    player_games = defaultdict(list)
    team_acc = {
        tid: defaultdict(float, gp=0, wins=0, conf_wins=0, conf_losses=0, poss=0.0, opp_pts=0, opp_drb=0,
                         conf_pts=0, conf_allowed=0, conf_gp=0, conf_poss=0.0)
        for tid, _, _ in COLLEGE_SCHOOLS
    }

    for g in games:
        ht = side_totals(g['home_lines'])
        at = side_totals(g['away_lines'])
        poss = box_possessions(ht, at)

        def make_side(tid, venue, pts, lines, totals, periods, paint):
            return {
                'id': tid,
                'name': school_info[tid][0],
                'pts': pts,
                'venue': venue,
                'phase': 'Regular season',
                'pregame': pregame_rates.get((g['gid'], tid)),
                'periods': periods,
                'players': [
                    [
                        r['player']['ext_id'], r['player']['name'], r['seconds'], r['pts'], r['reb'],
                        r['ast'], r['stl'], r['blk'], r['tov'], r['fgm'], r['fga'], r['tpm'], r['tpa'],
                        r['ftm'], r['fta'], None, r['orb'], r['drb'], r['pf'], r['starter'], False,
                    ]
                    for r in sorted(lines, key=lambda x: (not x['starter'], x['player']['ext_id']))
                ],
                'totals': {
                    'pts': totals['pts'], 'fgm': totals['fgm'], 'fga': totals['fga'],
                    'tpm': totals['tpm'], 'tpa': totals['tpa'], 'ftm': totals['ftm'], 'fta': totals['fta'],
                    'tov': totals['tov'], 'orb': totals['orb'], 'drb': totals['drb'], 'reb': totals['reb'],
                    'ast': totals['ast'], 'stl': totals['stl'], 'blk': totals['blk'], 'pf': totals['pf'],
                    'paint': paint,
                },
            }

        h_side = make_side(g['home'], 'home', g['home_pts'], g['home_lines'], ht, g['home_periods'], g['home_paint'])
        a_side = make_side(g['away'], 'away', g['away_pts'], g['away_lines'], at, g['away_periods'], g['away_paint'])
        team_boxes[g['home']][g['gid']] = [h_side, a_side]
        team_boxes[g['away']][g['gid']] = [a_side, h_side]

        same_conf = school_info[g['home']][1] == school_info[g['away']][1]
        for tid, opp, pts, allowed, lines, own_t, opp_t in [
            (g['home'], g['away'], g['home_pts'], g['away_pts'], g['home_lines'], ht, at),
            (g['away'], g['home'], g['away_pts'], g['home_pts'], g['away_lines'], at, ht),
        ]:
            ta = team_acc[tid]
            ta['gp'] += 1
            won = pts > allowed
            ta['wins'] += 1 if won else 0
            ta['pts'] += pts
            ta['opp_pts'] += allowed
            ta['poss'] += poss
            ta['orb'] += own_t['orb']
            ta['opp_drb'] += opp_t['drb']
            ta['tov'] += own_t['tov']
            if same_conf:
                ta['conf_gp'] += 1
                ta['conf_pts'] += pts
                ta['conf_allowed'] += allowed
                ta['conf_poss'] += poss
                if won:
                    ta['conf_wins'] += 1
                else:
                    ta['conf_losses'] += 1

            leader = sorted(lines, key=lambda x: (-x['pts'], x['player']['ext_id']))[0]
            team_games[tid].append([
                g['day'], school_info[opp][0], pts, allowed,
                leader['player']['name'], leader['pts'], g['gid'],
            ])
            team_used = own_t['fga'] + 0.475 * own_t['fta'] + own_t['tov']
            for r in lines:
                player_games[(tid, r['player']['ext_id'])].append((g['gid'], g['day'], school_info[opp][0], r, poss, own_t['seconds'], team_used))

    # Opponent win percentages for SOS
    win_pct = {tid: team_acc[tid]['wins'] / team_acc[tid]['gp'] for tid in team_acc}

    programs = {}
    peers = {}
    conf_games = {}
    college_totals = []
    career_college_rows = []

    for tid, name, conf in COLLEGE_SCHOOLS:
        ta = team_acc[tid]
        gp = int(ta['gp'])
        wins = int(ta['wins'])
        history = sorted(team_games[tid], key=lambda x: (x[0], x[6]), reverse=True)
        last10 = history[:10]
        last_wins = sum(1 for row in last10 if row[2] > row[3])
        off = round(100.0 * ta['pts'] / ta['poss'], 4)
        defense = round(100.0 * ta['opp_pts'] / ta['poss'], 4)
        pace = round(ta['poss'] / gp, 4)
        margin = round((ta['pts'] - ta['opp_pts']) / gp, 4)
        scored = round(ta['pts'] / gp, 4)
        orb = round(100.0 * ta['orb'] / (ta['orb'] + ta['opp_drb']), 4)
        tov = round(100.0 * ta['tov'] / ta['poss'], 4)

        metrics = {
            'gp': gp, 'wins': wins, 'margin': margin, 'off': off, 'defense': defense,
            'pace': pace, 'orb': orb, 'tov': tov, 'sample': gp, 'scored': scored,
            'conf_wins': int(ta['conf_wins']), 'conf_losses': int(ta['conf_losses']),
            'last_wins': last_wins, 'last_games': len(last10), 'published': None,
        }
        peers[tid] = [
            metrics[k] for k in
            ('gp', 'wins', 'off', 'defense', 'pace', 'margin', 'scored', 'conf_wins', 'conf_losses', 'last_wins', 'last_games', 'published')
        ]
        cgp = int(ta['conf_gp'])
        conf_games[tid] = [
            int(ta['conf_pts']), int(ta['conf_allowed']), cgp,
            int(ta['conf_pts']), int(ta['conf_allowed']), round(ta['conf_poss'], 4),
            cgp, round(ta['conf_poss'] / cgp, 6) if cgp else None,
        ]

        roster_rows = []
        logs_map = {}
        sos = round(100.0 * sum(v for k, v in win_pct.items() if k != tid) / (len(win_pct) - 1), 1)
        for p in rosters[tid]:
            aid = p['ext_id']
            apps = sorted(player_games[(tid, aid)], key=lambda x: (x[1], x[0]), reverse=True)
            pgp = len(apps)
            if pgp == 0:
                continue
            pts_list = [r['pts'] for _, _, _, r, _, _, _ in apps]
            tot_pts = sum(pts_list)
            tot_min = sum(r['seconds'] for _, _, _, r, _, _, _ in apps) / 60.0
            tot_reb = sum(r['reb'] for _, _, _, r, _, _, _ in apps)
            tot_ast = sum(r['ast'] for _, _, _, r, _, _, _ in apps)
            tot_stl = sum(r['stl'] for _, _, _, r, _, _, _ in apps)
            tot_blk = sum(r['blk'] for _, _, _, r, _, _, _ in apps)
            tot_tov = sum(r['tov'] for _, _, _, r, _, _, _ in apps)
            tot_fgm = sum(r['fgm'] for _, _, _, r, _, _, _ in apps)
            tot_fga = sum(r['fga'] for _, _, _, r, _, _, _ in apps)
            tot_tpm = sum(r['tpm'] for _, _, _, r, _, _, _ in apps)
            tot_tpa = sum(r['tpa'] for _, _, _, r, _, _, _ in apps)
            tot_fta = sum(r['fta'] for _, _, _, r, _, _, _ in apps)
            p_plays = tot_fga + 0.475 * tot_fta + tot_tov
            t_plays = sum(used * (5.0 * r['seconds'] / ts) for _, _, _, r, _, ts, used in apps)
            p_poss = sum(ps * (5.0 * r['seconds'] / ts) for _, _, _, r, ps, ts, _ in apps)

            ppg = round(tot_pts / pgp, 2)
            mpg = round(tot_min / pgp, 1)
            rpg = round(tot_reb / pgp, 1)
            apg = round(tot_ast / pgp, 1)
            ts_pct = round(50.0 * tot_pts / (tot_fga + 0.44 * tot_fta), 1) if (tot_fga + tot_fta) else None
            efg_pct = round(100.0 * (tot_fgm + 0.5 * tot_tpm) / tot_fga, 1) if tot_fga else None
            usg = round(100.0 * p_plays / t_plays, 1) if t_plays else None
            mean_pts = tot_pts / pgp
            vol = round(math.sqrt(sum((x - mean_pts) ** 2 for x in pts_list) / pgp), 1)
            pts100 = round(100.0 * tot_pts / p_poss, 1) if p_poss else None
            last5 = round(sum(pts_list[:5]) / min(5, pgp), 1)
            prior_slice = pts_list[5:15]
            prior10 = round(sum(prior_slice) / len(prior_slice), 1) if prior_slice else None
            form_chg = round(last5 - prior10, 1) if prior10 is not None else None
            last5_mpg = sum(r['seconds'] for _, _, _, r, _, _, _ in apps[:5]) / (60.0 * min(5, pgp))
            surge = bool(form_chg is not None and form_chg >= 5.0 and last5_mpg >= 20.0)
            ast_to = round(tot_ast / tot_tov, 2) if tot_tov > 0 else None
            tpa_g = round(tot_tpa / pgp, 2)
            fta_g = round(tot_fta / pgp, 2)

            roster_rows.append([
                p['name'], name, conf, CURRENT_SEASON, pgp, ppg, mpg, ts_pct, usg,
                sos, vol, pts100, form_chg, surge, None, None,
                pgp, last5, prior10, rpg, apg, aid, tid,
                p['pos'], ast_to, tpa_g, fta_g, int(round(tot_min)),
            ])
            logs_map[str(aid)] = [
                [gid, day, opp_name, round(r['seconds'] / 60.0, 1), r['pts'], r['reb'], r['ast'], r['tov']]
                for gid, day, opp_name, r, _, _, _ in apps
            ]
            college_totals.append([tid, aid, p['name'], pgp, int(round(tot_min)), tot_pts, tot_reb, tot_ast, tot_stl, tot_blk])
            career_college_rows.append([
                p['player_id'], p['name'], CURRENT_SEASON, 'College', name, pgp,
                round(tot_pts / pgp, 2), round(tot_reb / pgp, 2), round(tot_ast / pgp, 2),
                efg_pct, ts_pct, 0,
            ])

        roster_rows.sort(key=lambda r: (-r[5], r[21]))
        programs[tid] = {
            'name': name,
            'conference': conf,
            'history': history,
            'alumni': sorted(alumni_by_school.get(tid, [])),
            'moves': [],
            'metrics': metrics,
            'roster': roster_rows,
            'logs': logs_map,
            'boxes': team_boxes[tid],
        }

    return programs, peers, conf_games, college_totals, career_college_rows


def compute_margin_range(league_games_by_season):
    """80th percentile of |last5_margin - prior5_margin| across back-to-back 5-game stretches."""
    diffs = []
    for season, games in league_games_by_season.items():
        by_team = defaultdict(list)
        for g in games:
            by_team[g['home']].append((g['day'], g['gid'], g['home_pts'] - g['away_pts']))
            by_team[g['away']].append((g['day'], g['gid'], g['away_pts'] - g['home_pts']))
        for rows in by_team.values():
            rows.sort(key=lambda x: (x[0], x[1]))
            margins = [m for _, _, m in rows]
            for end in range(10, len(margins) + 1):
                prior = sum(margins[end - 10:end - 5]) / 5.0
                last = sum(margins[end - 5:end]) / 5.0
                diffs.append(abs(last - prior))
    if not diffs:
        return 10.0
    diffs.sort()
    idx = min(len(diffs) - 1, int(math.floor(0.8 * (len(diffs) - 1))))
    return round(diffs[idx], 1)


def replace_once(text, old, new):
    count = text.count(old)
    if count != 1:
        raise ValueError(f'Expected 1 occurrence for demo template replacement, found {count}: {old[:80]!r}')
    return text.replace(old, new, 1)


def assemble_demo_html(data):
    """Reuse dashboard_data.template() and apply demo-only hygiene, banner, and defaults."""
    html = dashboard_data.template(dev.ROOT)

    # 1. Remove real-team outside links.
    html, n_links = re.subn(r'const teamLinks=\{.*?\};', 'const teamLinks={};', html, count=1)
    if n_links != 1:
        raise ValueError('Could not replace teamLinks in assembled template')

    # 2. Add inline empty favicon to prevent /favicon.ico 404s, and style the visible Sample data banner.
    html = replace_once(
        html,
        '<meta charset="utf-8">',
        '<meta charset="utf-8"><link rel="icon" href="data:,">',
    )
    html = replace_once(
        html,
        '<title>Second Break • Basketball research</title>',
        '<title>Second Break • Sample data</title>',
    )
    sample_css = (
        '#sampleNotice{background:var(--low);color:var(--text);border:1px solid var(--warn);'
        'border-left:4px solid var(--warn);border-radius:4px;padding:8px 12px;margin:0 0 12px;'
        'font-size:.8125rem;line-height:1.125rem;display:flex;flex-wrap:wrap;gap:4px 10px;align-items:center}'
        '#sampleNotice strong{color:var(--warn);text-transform:uppercase;letter-spacing:.04em;font-size:.75rem}'
    )
    html = replace_once(html, '</style>', sample_css + '</style>')

    # 3. Visible "Sample data" banner at the top of <main> (present on every page).
    html = replace_once(
        html,
        '<main><div class="row">',
        '<main><div id="sampleNotice" role="note"><strong>Sample data</strong><span>Invented teams, players and games (fixed seed). Not real league data.</span></div><div class="row">',
    )

    # 4. Hide unsupported tabs in nav and footer; replace logo/photo credit and external links.
    html = replace_once(
        html,
        '<button id="home" aria-pressed="true">Teams</button><button id="compare">Players</button><button id="paths">Pathways</button><button id="archive" hidden>History</button><button id="scout">Scouting</button><button id="nba" hidden>NBA Lab</button>',
        '<button id="home" aria-pressed="true">Teams</button><button id="compare">Players</button><button id="paths" hidden>Pathways</button><button id="archive" hidden>History</button><button id="scout" hidden>Scouting</button><button id="nba" hidden>NBA Lab</button>',
    )
    html = replace_once(
        html,
        '<button id="recruiting">Recruiting</button><button id="transfers">Transfers</button>',
        '<button id="recruiting" hidden>Recruiting</button><button id="transfers" hidden>Transfers</button>',
    )
    html = replace_once(
        html,
        '<h2><a id="quality" class="evidenceLink" href="#view=quality">Data coverage</a></h2>\n<p>Games, player rows and scoring gaps by season.</p>',
        '<h2 hidden><a id="quality" class="evidenceLink" href="#view=quality" hidden>Data coverage</a></h2>',
    )
    html = replace_once(
        html,
        '<p style="margin:20px 0 0"><small>Team logos: <a href="https://www.sportslogos.net/" target="_blank" rel="noopener noreferrer">Chris Creamer’s SportsLogos.Net</a><span id="overlayCredit"></span> Season photos: NBA team archives and Los Angeles Lakers media guide.</small></p>',
        '<p style="margin:20px 0 0"><small>Sample data only: invented teams, players and games. No real team marks, logos or photos.<span id="overlayCredit"></span></small></p>',
    )
    html = replace_once(
        html,
        "<p>Independent calculations, not Databallr ratings. Open Databallr for <a href=\"https://databallr.com/stats\" target=\"_blank\" rel=\"noopener noreferrer\">player metrics</a>, <a href=\"https://databallr.com/teams\" target=\"_blank\" rel=\"noopener noreferrer\">team ratings</a>, <a href=\"https://databallr.com/wowy\" target=\"_blank\" rel=\"noopener noreferrer\">WOWY</a> or the <a href=\"https://databallr.com/stats/glossary\" target=\"_blank\" rel=\"noopener noreferrer\">glossary</a>.</p>",
        '<p>Sample data only: invented teams, players and games generated with a fixed seed.</p>',
    )

    html = replace_once(
        html,
        '`Live page (always shows the latest games, so its numbers change): ',
        '`Demo page (invented data): ',
    )

    for real, invented in (
        ('<p>Regular season only. Source: NBA Stats via sportsdataverse / hoopR. CSV files list the ending year. '
         'A + after a team means totals include multiple teams; the displayed team is the reported team. '
         'Team figures come from separate team totals. A dash means unavailable. Initials mean no verified photo for this season.</p>',
         '<p>Every number is invented: games are simulated one possession at a time and added up. CSV files list the ending year. '
         'A dash means unavailable. Initials are placeholders; this demo includes no player photos.</p>'),
        ('Tracking starts in 2013–14. Combine measures use the latest entry from the year the season began or earlier. '
         'Lineups start in 2007–08 and cover the 2,000 reported groups per size and season, not every stint.',
         'Lineups cover every five-man unit and pair that shared the floor.'),
        ("Source: ${league==='nba'?'NBA Stats and ESPN':'hoopR and ESPN'}.", 'Source: invented sample games.'),
        ('Only published groups are included; minute shares are not shares of all team minutes. Source: NBA Stats via hoopR and ESPN.',
         'Every five-man unit and pair that shared the floor is included; minute shares cover all team minutes. Source: invented sample games.'),
        ("early-season events, as ESPN\\'s do.", 'early-season events.'),
        ('` · hoopR ${r[SC.athlete_id]}`', '` · Invented player ${r[SC.athlete_id]}`'),
        ("add(box,'small',`Source: hoopR ${r[SC.athlete_id]} · positive-minute", "add(box,'small',`SAMPLE DATA: this player and every number here are invented. Positive-minute"),
        ('Membership filters apply to reported groups, not all stints. Available from 2007–08.', 'Membership filters apply to every group that shared the floor.'),
        (' + includes other teams. Photos: ${players.filter(p=>p.season===y&&p.photo).length} of ${players.filter(p=>p.season===y).length} this season. Initials indicate unavailable images.', ''),
        ("a.title='No verified photo for this season'", "a.title='Sample player initials'"),
        ('NBA alumni require a linked college season; + includes multiple NBA teams.', 'NBA alumni require a linked college season.'),
        ('Game history includes dated scores back to 1949–50 where available. Earlier scores may lack player boxes. ', 'Team game history covers one season, so earlier-year game history, program history and transfers are omitted; player histories go back further. '),
        ('Transfers are observed school changes in consecutive playing seasons, not portal entries. ', ''),
        ('    history(team,boxes);\n    programRecord(team.record);\n', ''),
        ("    list(card('departures','Transfers out','Most recent first'),team.moves,5,(el,[pid,y,dest,tid,before,after,playerName,logo])=>{\n"
         "      const change=after!=null&&before!=null?after-before:null;\n"
         "      const name=line(el,playerName,`→ ${dest} · ${y-1}–${String(y).slice(-2)}`,one(after)+' PPG',change==null?'':signed(change)+' vs prior year',pid,change);\n"
         "      if(y===year&&data.home.peers[tid]){\n"
         "        const note=name.nextElementSibling;note.textContent='→ ';\n"
         "        evidenceLink(note,dest,`#team=college:${tid}`);note.append(` · ${season}`);\n"
         "      }\n"
         "      collegeLogo(name,y,tid,logo);\n"
         "    },'No consecutive-season school changes found.');\n", ''),
        ('In 2017–18 through 2025–26, after 10 games the expected win share missed the rest-of-season win percentage by 11.1 percentage points on average, versus 12.3 for the actual win percentage. The smaller differences after 20 and 40 games were inconclusive. This describes games played, not future wins or luck. College results did not consistently improve.',
         'This describes games played, not future wins or luck.'),
        ('// In 2022–26, net rating over five conference games correlated .64 with the rest of the schedule, against .42 over one.\n', ''),
        ('Shot-event coverage and locations vary by season. Corner threes estimated from coordinates.', 'Shot locations are invented.'),
        ('<option>5</option><option>4</option><option>3</option><option>2</option>', '<option>5</option><option>2</option>'),
        ('<select id="level"><option value="">All levels</option><option>College</option><option>NBA</option><option>High school</option><option>EuroLeague</option></select>',
         '<select id="level"><option value="">All levels</option><option>College</option><option>NBA</option></select>'),
        ('NBA season ratings and possessions come from NBA Stats.', 'Here every possession is simulated.'),
        ('where PF and PA are total points scored and allowed, including overtime.', 'where PF and PA are total points scored and allowed.'),
        (' We fit k = 14.1 to 2007–08 through 2016–17 regular seasons.', ' The formula uses k = 14.1.'),
        ('College conference records exclude early-season events and conference tournaments.', 'College conference records count games against the same conference.'),
        ('The NBA has no such view because its published ratings cover whole seasons.', 'The NBA has no such view; its team ratings cover the full season.'),
        ('Totals include everyone, with separate rows by team. College leaders count brief appearances listed as zero minutes; scouting requires positive minutes.',
         'Totals include every player who appeared.'),
        ('Scouting pools score-checked games using minutes and weights free throws at 0.475 for usage. Game box and Scouting figures are estimates, not tracked possessions. NBA Lab shows the usage and assist percentages published by NBA Stats.',
         'College team rosters pool games using minutes and weight free throws at 0.475 for usage. College game-box and roster shares are estimates, not tracked possessions. NBA Lab computes usage and assist shares from simulated on-court possessions.'),
        ('NBA estimates are scaled so the season matches the published ratings.', 'NBA estimates are scaled so the season matches the simulated season ratings.'),
        ('The typical range covers 8 in 10 changes in margin between back-to-back five-game stretches over the last ten completed regular seasons (including college conference tournaments).',
         f'The typical range covers 8 in 10 changes in margin between overlapping back-to-back five-game stretches across the two simulated seasons ({PRIOR_SEASON - 1}–{str(PRIOR_SEASON)[-2:]} and {CURRENT_SEASON - 1}–{str(CURRENT_SEASON)[-2:]}).'),
        ('Scouting’s SOS averages opponents’ season win %, excluding the matchup itself. Scouting form compares the last five appearances with up to ten before them.',
         'College player profiles compare the last five appearances with up to ten before them.'),
        ('<p>Recruiting follows top-100 recruits through the five drafts and five NBA seasons that start the year after their class. For the class of 2015, that means the 2016–2020 drafts and the 2016–17 to 2020–21 seasons. Incomplete windows are excluded. Transfers compare consecutive seasons with at least ten games and known scoring averages in each. Matched changes subtract the average change for stayers in the same season, class, five-point scoring band and ten-game band. This isn’t a causal effect.</p>\n', ''),
        ('<h2>Sources and gaps</h2>\n'
         '<p>College games come from ESPN, mostly through hoopR. NBA games and NBA Lab use NBA Stats through hoopR, with ESPN filling in the newest finals. Historical college standings come from Sports Reference. Other sources include Bart Torvik (college player seasons), 247Sports, Rivals/On3 and RSCI (recruiting), and Sumitro Datta, FiveThirtyEight and Eoin A. Moore (NBA before 1996–97). Provisional means the season is in progress and results may change. Finals, ratings and tracking can cover different dates. Game logs may be incomplete or disagree with season totals. A dash means unavailable, not zero. Dates and the data coverage report are at the top of this page. Seasons show both years, such as 2026–27; most CSV files list only the ending year, 2027.</p>',
         '<h2>Sample data and dates</h2>\n'
         f'<p>Every team, player and game in this demo is invented from a fixed random seed, simulated possession by possession across two seasons ({PRIOR_SEASON - 1}–{str(PRIOR_SEASON)[-2:]} and {CURRENT_SEASON - 1}–{str(CURRENT_SEASON)[-2:]}), with generated {ALUMNI_COLLEGE_SEASON - 1}–{str(ALUMNI_COLLEGE_SEASON)[-2:]} college totals for NBA alumni. Game logs match season totals exactly. A dash means unavailable, not zero. Sample season dates are shown at the top of this page. Seasons show both years, such as {CURRENT_SEASON - 1}–{str(CURRENT_SEASON)[-2:]}; most CSV files list only the ending year, {CURRENT_SEASON}.</p>'),
        ('Build time is not a feed refresh.', 'Fixed sample build, not a live feed.'),
        # The scouting board is not part of the demo, so its filters are empty. The shortlist and film notes still save.
        ('    pageLinks.scoutFilters();\n    if(returningToEvidence())return;', "    if(!$('conf').options.length)return;\n    pageLinks.scoutFilters();\n    if(returningToEvidence())return;"),
        ("Brief appearances ESPN lists as 0 minutes count, so games played can be higher than on player profiles.", ''),
    ):
        html = replace_once(html, real, invented)

    # 5. Replace real NBA conference codes, real default team/player IDs, and real-team comments/notes.
    east_js = ' '.join(NBA_EAST_CODES)
    west_js = ' '.join(NBA_WEST_CODES)
    html = replace_once(
        html,
        "const nbaEast=new Set('ATL BOS BKN CHA CHH CHI CLE DET IND MIA MIL NJN NYK ORL PHI TOR WAS'.split(' '));\n"
        "const nbaWest=new Set('DAL DEN GSW HOU LAC LAL MEM MIN NOK NOP OKC PHX POR SAC SAS SEA UTA VAN'.split(' '));\n"
        "function nbaConference(team,season){\n"
        "  if(season<1997)return '';\n"
        "  // The New Orleans Hornets moved west for 2004–05. Seasons use ending years.\n"
        "  if(team==='NOH')return season<2005?'Eastern Conference':'Western Conference';\n"
        "  return nbaEast.has(team)?'Eastern Conference':nbaWest.has(team)?'Western Conference':'';\n"
        "}",
        f"const nbaEast=new Set('{east_js}'.split(' '));\n"
        f"const nbaWest=new Set('{west_js}'.split(' '));\n"
        "function nbaConference(team,season){\n"
        "  if(season<1997)return '';\n"
        "  return nbaEast.has(team)?'Eastern Conference':nbaWest.has(team)?'Western Conference':'';\n"
        "}",
    )
    html = replace_once(
        html,
        "if(league==='nba')return Array.from({length:year-1996},(_,i)=>year-i);",
        f"if(league==='nba')return [{CURRENT_SEASON},{PRIOR_SEASON}];",
    )
    html = replace_once(
        html,
        "// A former club code, such as SEA, has no current team page. Archive schools have no team ID.",
        "// Only clubs present in the current season link to a team page.",
    )
    html = replace_once(
        html,
        "const alias=key==='college:153'?'UNC':'';",
        "const alias='';",
    )
    html = replace_once(
        html,
        "choices(college,schools,'153');choices(nba,clubs.map(t=>[t.team,t.name]),'CHA');",
        f"choices(college,schools,'{DEFAULT_COLLEGE_TEAM}');choices(nba,clubs.map(t=>[t.team,t.name]),'{DEFAULT_NBA_TEAM}');",
    )
    html = replace_once(
        html,
        "terms:[name,initials,option.value,key==='college:153'?'UNC':''].map(fold)});",
        "terms:[name,initials,option.value].map(fold)});",
    )
    default_ids_js = json.dumps(DEFAULT_COMPARE_IDS, separators=(',', ':'))
    html = replace_once(
        html,
        'let ids=[127998,71877],tab=0,rows=[],head=[],sort=-1,dir=-1,page=0;',
        f'let ids={default_ids_js},tab=0,rows=[],head=[],sort=-1,dir=-1,page=0;',
    )
    html = replace_once(
        html,
        "$('reset').onclick=()=>{$('columns').value='all';ids=[127998,71877];",
        f"$('reset').onclick=()=>{{$('columns').value='all';ids={default_ids_js};",
    )
    html = replace_once(
        html,
        "$('offlineDownloads').hidden=location.protocol!=='file:';",
        "$('offlineDownloads').hidden=true;",
    )
    html = replace_once(
        html,
        '// Player files write “Iowa St.” where the season archive writes “Iowa State”.',
        '// Normalize short school labels.',
    )
    html = replace_once(
        html,
        "players:year<2008?'Partial coverage: North Carolina, published leaders and available hoopR records starting in 2002–03. Leaders only = listed metrics, not a full stat line.':'Linked college player seasons. Use Scouting for independent box scores.'",
        "players:'Linked college player seasons.'",
    )
    # 6. Skip hidden/unsupported view initialization in pageLinks.restore() so #view=recruiting etc. fall back cleanly.
    html = replace_once(
        html,
        "    const view=location.hash.startsWith('#view=')?params.get('view'):null;\n"
        "    if(views.includes(view))pending=params;",
        "    const view=location.hash.startsWith('#view=')?params.get('view'):null;\n"
        "    const index=viewNames.indexOf(view);\n"
        "    if(index<0||tabs[index].hidden)return -1;\n"
        "    if(views.includes(view))pending=params;",
    )

    payload = dashboard_data.encode(data)
    return html.replace('@STAMP@', BUILT).replace('@DATA@', payload)


def build(out_dir=OUT):
    """Generate the complete deterministic demo site into out_dir."""
    out = Path(out_dir)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True, exist_ok=True)

    rng = random.Random(SEED)

    names = set()  # no two players share a name

    # 1. Invent rosters (NBA: 64 players, IDs 51001..51064; College: 64 players, IDs 61001..61064).
    nba_rosters = build_roster_templates(rng, len(NBA_CLUBS), 51001, 710001, 'nba', NBA_CLUBS, names)
    col_rosters = build_roster_templates(rng, len(COLLEGE_SCHOOLS), 61001, 810001, 'college', COLLEGE_SCHOOLS, names)

    # 2. Simulate games for two seasons (2025: 10 games/team; 2026: 14 games/team).
    nba_games_2025 = simulate_season(rng, 'nba', PRIOR_SEASON, NBA_CLUBS, nba_rosters, 10, date(2025, 1, 14), DEFAULT_NBA_TEAM)
    nba_games_2026 = simulate_season(rng, 'nba', CURRENT_SEASON, NBA_CLUBS, nba_rosters, 14, date(2026, 1, 12), DEFAULT_NBA_TEAM)
    col_games_2025 = simulate_season(rng, 'college', PRIOR_SEASON, COLLEGE_SCHOOLS, col_rosters, 10, date(2025, 1, 14), int(DEFAULT_COLLEGE_TEAM))
    col_games_2026 = simulate_season(rng, 'college', CURRENT_SEASON, COLLEGE_SCHOOLS, col_rosters, 14, date(2026, 1, 12), int(DEFAULT_COLLEGE_TEAM))

    # 3. Aggregate exact NBA totals & sidecars.
    nba_teams_2025, nba_players_2025, nba_sidecar_2025 = build_nba_season_artifacts(rng, PRIOR_SEASON, nba_games_2025, nba_rosters)
    nba_teams_2026, nba_players_2026, nba_sidecar_2026 = build_nba_season_artifacts(rng, CURRENT_SEASON, nba_games_2026, nba_rosters)

    # 4. Assign alumni links: first 2 starters on each NBA club played college at one of our 8 invented schools in 2024.
    alumni_by_school = defaultdict(list)
    alumni_college_careers = []
    school_list = [(tid, name) for tid, name, _ in COLLEGE_SCHOOLS]
    for c_idx, (code, _) in enumerate(NBA_CLUBS):
        for slot in (0, 1):
            p = nba_rosters[code][slot]
            s_tid, s_name = school_list[(c_idx + slot) % len(school_list)]
            alumni_by_school[s_tid].append(p['player_id'])
            # Create a mathematically exact college season (2024) for this NBA alumnus.
            gp = rng.randint(26, 32)
            two_pa = gp * rng.randint(6, 10)
            three_pa = gp * rng.randint(3, 6)
            two_pm = int(round(two_pa * rng.uniform(0.49, 0.57)))
            three_pm = int(round(three_pa * rng.uniform(0.34, 0.42)))
            fgm, fga = two_pm + three_pm, two_pa + three_pa
            fta = gp * rng.randint(3, 6)
            ftm = int(round(fta * rng.uniform(0.75, 0.86)))
            pts = 2 * two_pm + 3 * three_pm + ftm
            reb = rng.randint(gp * 3, gp * 8)
            ast = rng.randint(gp * 2, gp * 7)
            alumni_college_careers.append([
                p['player_id'], p['name'], ALUMNI_COLLEGE_SEASON, 'College', s_name, gp,
                round(pts / gp, 2), round(reb / gp, 2), round(ast / gp, 2),
                round(100.0 * (fgm + 0.5 * three_pm) / fga, 1),
                round(50.0 * pts / (fga + 0.44 * fta), 1),
                0,
            ])

    # 5. Aggregate exact College artifacts for 2026 (and prior-year career rows for 2025).
    programs, peers, conf_games, college_totals, career_college_2026 = build_college_artifacts(
        col_games_2026, col_rosters, alumni_by_school
    )
    _, _, _, _, career_college_2025_raw = build_college_artifacts(col_games_2025, col_rosters, {})
    career_college_2025 = [
        [r[0], r[1], PRIOR_SEASON, *r[3:]] for r in career_college_2025_raw
    ]

    # 6. Write per-season NBA sidecars & per-program college sidecars.
    for season, sidecar in [(PRIOR_SEASON, nba_sidecar_2025), (CURRENT_SEASON, nba_sidecar_2026)]:
        encoded = dashboard_data.encode(sidecar)
        (out / f'nba-{season}.js').write_text(f'window.nbaSeasons[{season}]={encoded};\n', encoding='utf8')

    for tid, prog in sorted(programs.items()):
        encoded = dashboard_data.encode(prog)
        (out / f'program-{tid}.js').write_text(f'window.programs[{tid}]={encoded};\n', encoding='utf8')

    # Write college-2026.js so College Standings -> Player leaders loads cleanly.
    college_2026_payload = {
        'totals': sorted(college_totals, key=lambda r: (r[0], r[1])),
        'teams': [],
        'games': [],
        'leaders': [],
        'players': [],
        'gaps': [],
    }
    (out / f'college-{CURRENT_SEASON}.js').write_text(
        f'window.collegeYears[{CURRENT_SEASON}]={dashboard_data.encode(college_2026_payload)};\n',
        encoding='utf8',
    )

    # 7. Assemble multi-season career ledger (bundle-careers.js) strictly matching NBA and College totals.
    career_rows = list(alumni_college_careers) + career_college_2025 + career_college_2026
    for season_rows in (nba_players_2025, nba_players_2026):
        for r in season_rows:
            career_rows.append([
                r[2], r[3], r[0], 'NBA', r[4], r[6],
                round(r[20], 2), round(r[21], 2), round(r[22], 2),
                round(r[28], 1) if r[28] is not None else None,
                round(r[29], 1) if r[29] is not None else None,
                0,
            ])
    career_rows.sort(key=lambda r: (r[0], r[2], r[3], r[4]))

    # Synthetic delta-encoded career IDs for shareable links.
    ordered_pids = list(dict.fromkeys(r[0] for r in career_rows))
    career_id_steps = []
    last_ext = 0
    ext_by_pid = {}
    for plist in list(nba_rosters.values()) + list(col_rosters.values()):
        for p in plist:
            ext_by_pid[p['player_id']] = p['ext_id']
    for pid in ordered_pids:
        ext = ext_by_pid[pid]
        career_id_steps.append(str(ext - last_ext))
        last_ext = ext
    career_ids_str = ','.join(career_id_steps)

    # Search directory (bundle-directory.js)
    latest_by_pid = {}
    for pid, name, year, level, team, *_ in career_rows:
        if pid not in latest_by_pid or year > latest_by_pid[pid][1]:
            latest_by_pid[pid] = (name, year, level, team)
    dir_schools = [[tid, name] for tid, name, _ in COLLEGE_SCHOOLS]
    dir_groups = {}
    for idx, (tid, name, conf) in enumerate(COLLEGE_SCHOOLS):
        dir_groups.setdefault(conf, {}).setdefault(str(CURRENT_SEASON), []).append(idx)
    directory = {
        'players': [[pid, *latest_by_pid[pid]] for pid in sorted(latest_by_pid)],
        'schools': dir_schools,
        'groups': dir_groups,
    }

    # 8. Write lazy bundles + compressed .bin files using dashboard_data helpers.
    assets = []
    assets.append(dashboard_data.write_bundle(out, 'directory', directory))
    assets.append(dashboard_data.write_bundle(out, 'careers', [CAREER_FIELDS, career_rows, {'paths': [], 'marks': {}}, career_ids_str]))
    assets.append(dashboard_data.write_bundle(out, 'pro', {'players': nba_players_2025, 'teams': nba_teams_2025}))
    assets.append(dashboard_data.write_bundle(out, 'gaps', []))
    assets.append(dashboard_data.write_bundle(out, 'logos', []))

    for name in ('bundle-careers', 'bundle-pro', f'nba-{CURRENT_SEASON}'):
        (out / f'{name}.bin').write_bytes(dashboard_data.compressed(out, name))
        assets.append(f'{name}.bin')

    # 9. Compute exact field scoring averages and typical margin ranges.
    nba_field_pts = sum(g['home_pts'] + g['away_pts'] for g in nba_games_2026) / (2 * len(nba_games_2026))
    col_field_pts = sum(g['home_pts'] + g['away_pts'] for g in col_games_2026) / (2 * len(col_games_2026))
    col_range = compute_margin_range({PRIOR_SEASON: col_games_2025, CURRENT_SEASON: col_games_2026})
    nba_range = compute_margin_range({PRIOR_SEASON: nba_games_2025, CURRENT_SEASON: nba_games_2026})

    nba_through = max(g['day'] for g in nba_games_2026)
    col_through = max(g['day'] for g in col_games_2026)

    release = {
        'schema': 2,
        'built': BUILT,
        'year': CURRENT_SEASON,
        'active': None,
        'completed': CURRENT_SEASON,
        'transferOrigin': PRIOR_SEASON,
        'collegeThrough': col_through,
        'nbaThrough': nba_through,
        'ratingsThrough': nba_through,
        'contextThrough': nba_through,
        'roundedDay': None,
        'bundles': sorted(assets),
    }

    data = {
        'release': release,
        'nba': {
            'players': [NBA_PLAYER_FIELDS, nba_players_2026],
            'teams': [NBA_TEAM_FIELDS, nba_teams_2026],
        },
        'home': {
            'year': CURRENT_SEASON,
            'collegeLabel': 'Sample College',
            'schools': [[tid, name] for tid, name, _ in sorted(COLLEGE_SCHOOLS, key=lambda x: x[1])],
            'field': {
                'nba': [round(nba_field_pts, 4), round(nba_field_pts, 4)],
                'college': [round(col_field_pts, 4), round(col_field_pts, 4)],
            },
            'peers': peers,
            'confGames': conf_games,
            'clubs': [[code, name, PRIOR_SEASON, CURRENT_SEASON] for code, name in sorted(NBA_CLUBS)],
            'conferences': {
                conf: [tid for tid, _ in members]
                for conf, members in sorted(COLLEGE_CONFERENCES.items())
            },
            'ranges': [
                ['college', 10, col_range, PRIOR_SEASON, CURRENT_SEASON],
                ['nba', 10, nba_range, PRIOR_SEASON, CURRENT_SEASON],
            ],
        },
        'scoutColumns': SCOUT_COLUMNS,
        'scoutYears': [],
        'recruiting': [[], []],
        'moves': [[], []],
        'coverage': [],
        'nbaGapSeasons': [],
        'collegeLogos': [],
        'conferenceLogos': {},
        'collegeIds': {name: tid for tid, name, _ in COLLEGE_SCHOOLS},
    }

    (out / 'release.json').write_text(json.dumps(release, indent=2) + '\n', encoding='utf8')
    (out / 'index.html').write_text(assemble_demo_html(data), encoding='utf8')
    return out


if __name__ == '__main__':
    dest = build()
    print(f'Demo site built in {dest}')
