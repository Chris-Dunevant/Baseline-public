# NBA Lab

Use the **NBA Lab** tab. Full detail covers the 1996–97 through 2025–26 regular seasons. Earlier seasons, back to 1949–50, have fewer statistics, and a season in progress is marked as provisional. Use the table selector to switch between counting stats, efficiency, shooting, per-minute or possession rates, tracking and measurements. The scatter plot uses the current filters; dashed lines are unweighted means of displayed pairs. Click a name or point for a season card, game log and shot mix. Pin up to three seasons (the fourth replaces the oldest). CSV exports the full sorted, filtered table, not just the page. These are independent analytics, not replicas of proprietary metrics. Databallr links open externally and are not data sources.

## From Players

Use Advanced stats on an NBA season to inspect raw regular-season values. Expand the rate and tracking groups separately. A dash is not zero: minutes, possessions or tracking can be missing, and provisional per-100 rates are withheld when coverage dates differ. Multi-team rows combine all clubs. The comparison CSV remains the overview.

Open in NBA Lab uses the Pathways ID and ending year, then the linked NBA ID for games. This resets Lab team, minutes and search filters and uses 20 GP (0 for shorter samples). Back to comparison on the card restores the ledger. Career chart instead changes the comparison to NBA seasons. Neither route clears Lab pins.

## Samples and interpretation

- Players → Profile shows all seasons for a single Pathways ID even when the chart is filtered. Consecutive college rows with appearances at different schools are observed changes, not verified transfer events. No name-based scouting links. Coverage → NBA gaps uses the NBA ID and ending year instead.
- A player card compares raw values with the unweighted mean for that season’s qualifying players, including the selected player. GP and minutes thresholds apply before team and text filters. N counts finite values separately per metric. Rate numerators and denominators must both be present; historical missing counts do not become zero.
- Games & splits → Rolling scoring uses the last five and ten logged appearances ending on each date, within the selected venue and game window. Missing points invalidate that window. The equivalent table is chronological. Teammate selections affect splits, not this chart. Missing appearances cannot be recovered from logs.
- Team cards show reported five-player groups with at least 50 possessions. Ratings are per 100 possessions. Colors compare each value with its column median; intensity scales to the largest absolute deviation. Lower defensive rating is better. Listed possessions do not establish season coverage.
- Team Games & splits adds a separate descriptive schedule adjustment. For each included game, add the opponent’s average scoring margin in the same regular season excluding all games against the focal team. Require five other scored results. Average over eligible games, weighting repeat opponents per meeting. Both raw and adjusted figures use the displayed matched sample. Venue and last-N filters constrain focal games only. No teammate splits, home correction, iterative strength fit or predictions. This is not a replacement for net rating.

Snapshot checks: `nba_players` for 2026 with GP ≥20 has 452 available TS% values, mean 57.30%. Flagg’s `nba_logs` end with five- and ten-game scoring averages of 24.8 and 25.6. Denver has 38 qualifying `nba_lineup` units and 82 eligible `nba_game` results, raw +5.15 and adjusted +5.18.

## Rebuild

These steps need the source database and the `media/` image lists, which are not in this repository:

```sh
python dev.py init
python pipeline.py migrate
python history.py
python boxes.py
python nba_lab.py
python research.py
```

The import backs up the working database before replacing the NBA tables in one transaction. See [season feeds](NBA_FEED.md) for sources and pinned files.

## Audit trail and interpretation

In this snapshot, 46 player-seasons differ in points or games and six team-seasons differ in points between the game logs and season totals. Inspect `sql/nba_gaps.sql` for individual cases, `sql/nba_coverage.sql` for season counts and `sql/nba_check.sql` for team checks. Cards flag discrepancies rather than silently changing either source. All 892 team-seasons have a logo. The 5,431 photos cover 37.3% of player-seasons; coverage before 2015–16 is limited to selected Lakers.

- SQLite: `v_nba_players` joins the original regular-season totals to `nba_identity` by local player, then to `nba_advanced` and `nba_profile` by NBA ID and ending year. Combine measurements use the most recent combine before that year's end-season number. A multi-team player's totals are league-wide; reported team filters do **not** split those totals. `v_nba_teams` uses independently recorded team results, not these aggregates.
- `nba_file` records season, input kind, source URL and SHA-256; see `nba_context.json` for pinned hoopR parquet inputs. Despite the upstream filename, `player_game_logs` contains team-game records. `nba_game` pairs sides with a W/L and designated venue from the box score; the 0–0 no-result row pair is excluded. Use `v_nba_logs` for individual appearances with dates and scores. Retain game IDs as strings. `nba_appearance` uses nonempty minutes (including recorded zero durations) for players in the season bio; raw seconds are not the season minutes denominator. Conflicting DNP annotations are not taken as definitive. Upstream logs and season totals can disagree. Recent windows take the latest appearances after venue filtering. With/without splits partition these games by a teammate's recorded appearance, not actual overlap, causal effects or on/off impact.
- `nba_lineup` contains reported groups of 2, 3, 4 and 5, 2,000 per size per season beginning in 2007–08. Membership uses delimited NBA IDs, not surname matching. This sample cannot be summed into team totals. `nba_zone` aggregates linked shot events by team/season/player; estimates corner threes with absolute legacy X 220–250 and Y −53 to 89, in tenths of a foot. Two-point ranges use reported whole-foot distance. Other threes include heaves. Positions and distances are provider estimates. Two events of value zero and unmatched events are excluded. Zone coverage can differ from official FGA; the card reports both denominators.
- Tracking per game uses tracked GP from 2013–14 onward. Earlier zero-filled shooting reports are not tracking data. Percentiles use the midpoint of tied positions on a 0–100 scale among qualifiers with a value (one observation: 50). Lower turnover counts/rates and defensive ratings rank higher; all others rank by increasing value. Missing denominators remain blank. Games and minutes define the comparison group before team, text and membership filters.
- `nba_media` links a logo (`nba_id=0`) or player thumbnail to exactly one year, team and, for portraits, NBA ID. `source_url`, `path` and `digest` preserve provenance and detect file changes. Do not fill gaps with current headshots or neighboring years. A missing photo shows initials, and an unavailable logo leaves the team code. Artwork belongs to its respective owners.
- DuckDB: `nba_players`, `nba_teams`, `nba_logs`, `nba_game`, `nba_zone`, `nba_lineup`, `nba_file`, `nba_media` also have CSV and Parquet exports. `queries.json` records extraction queries. Example: `SELECT season, count(*) AS players, count(photo) AS portraits, count(DISTINCT team) FILTER (WHERE logo IS NOT NULL) AS clubs FROM nba_players GROUP BY season ORDER BY season;`.
