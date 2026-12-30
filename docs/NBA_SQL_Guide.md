# NBA player pathways | SQL guide

The queries below run against `NBA_Player_Pathways.sqlite`, which is not included in this repository.

## Coverage

| Records | Coverage | Interpretation |
|---|---:|---|
| D-I college | 90,739 player-seasons, 35,410 players | 2007–08 through 2025–26. Every player with a playing record can enter the denominator. |
| NCAA rosters | 2009–10 through 2025–26 | Linked records supplement school, listed height and no-game seasons. |
| Recruiting | 1998–2026 across all series | RSCI supplies the earliest classes. Availability varies by provider. |
| High-school stats | 69 season lines, 67 players | Selected national Gatorade award recipients and 2023–24 state recipients. Averages reflect the award profile’s reporting date. |
| EuroLeague | 6,009 player–club–seasons | 2007–08 through 2025–26 in the available EuroLeague competition data. Domestic league games are outside this series. |
| NBA | 14,569 regular seasons, 2,859 players | 1996–97 through 2025–26. A traded player has one combined line with a reported team label. |
| Combine | 1,873 appearances, 2000–2026 | 1,075 college-to-barefoot pairs for 1,025 players. Some players attended twice. |

Season **2025** means **2024–25**. Draft and combine years are calendar years. A player's ID is the join key. The two Cameron Johnsons who played in 2016–17, for example, have different IDs.

## Compare heights

Cooper Flagg was listed at **81 inches** at Duke and measured **79.75 inches barefoot** at the 2025 combine. Across the 1,075 paired appearances, college listings averaged **1.17 inches taller** than barefoot measurements. The view pairs each combine with the closest available prior or same-season listing and prefers the NCAA roster. College shoe protocols can vary. To weight each person equally, select one combine per player first.

~~~sql
SELECT name, school, college_season, combine_year, college_listed_in,
       without_shoes_in, with_shoes_in, listed_minus_barefoot_in
FROM v_height_comparison
WHERE name IN ('Cooper Flagg', 'Zach Edey')
ORDER BY name, combine_year;
~~~

## Transfer rates by season

A transfer is a documented move to a different D-I school by the next season. The denominator is all player-seasons with a D-I playing record and a complete following season. The top-100 group below uses 247Sports Composite national rank 1–100. Separate SQL cohorts exist for Rivals, ESPN and 247Sports’ own ranking. A player who transferred twice can contribute in two years.

| Origin season | All D-I transfers / player-seasons | Observed rate | Composite top 100 transfers / player-seasons | Observed rate |
|---|---:|---:|---:|---:|
| 2007–08 | 30 / 4,588 | 0.65% | 7 / 274 | 2.55% |
| 2008–09 | 75 / 4,589 | 1.63% | 4 / 271 | 1.48% |
| 2009–10 | 135 / 4,698 | 2.87% | 21 / 298 | 7.05% |
| 2010–11 | 132 / 4,548 | 2.90% | 18 / 292 | 6.16% |
| 2011–12 | 163 / 4,586 | 3.55% | 19 / 300 | 6.33% |
| 2012–13 | 171 / 4,608 | 3.71% | 20 / 303 | 6.60% |
| 2013–14 | 194 / 4,722 | 4.11% | 18 / 298 | 6.04% |
| 2014–15 | 185 / 4,723 | 3.92% | 18 / 299 | 6.02% |
| 2015–16 | 160 / 4,696 | 3.41% | 19 / 305 | 6.23% |
| 2016–17 | 249 / 4,742 | 5.25% | 22 / 293 | 7.51% |
| 2017–18 | 260 / 4,703 | 5.53% | 18 / 288 | 6.25% |
| 2018–19 | 362 / 4,739 | 7.64% | 35 / 289 | 12.11% |
| 2019–20 | 452 / 4,733 | 9.55% | 32 / 276 | 11.59% |
| 2020–21 | 850 / 4,970 | 17.10% | 67 / 281 | 23.84% |
| 2021–22 | 838 / 5,011 | 16.72% | 63 / 286 | 22.03% |
| 2022–23 | 951 / 5,043 | 18.86% | 89 / 308 | 28.90% |
| 2023–24 | 1,219 / 5,002 | 24.37% | 116 / 306 | 37.91% |
| 2024–25 | 1,363 / 5,060 | 26.94% | 126 / 333 | 37.84% |
| **Pooled** | 7,789 / 85,761 | 9.08% | 712 / 5,300 | 13.43% |

Interpret changes over time alongside changes in coverage. The earliest seasons lack supplemental NCAA roster data. A player who sat out before appearing for another school can have an uncertain transfer date. Moves to other divisions and players who entered the portal but stayed do not count as D-I school changes. The 2025–26 origin cohort awaits full next-season follow-up.

~~~sql
SELECT season, ranking_group, transfers, entrants, unresolved, observed_transfer_pct
FROM v_transfer_rates
WHERE population = 'All playing seasons'
  AND ranking_group IN ('All D-I players','Rivals','247Sports','ESPN','247Sports Composite')
ORDER BY season IS NULL, season, ranking_group;
~~~

## Odds after the first freshman season

Each player enters this cohort once, at their first recorded D-I playing season labeled freshman. Walk-ons who played are included. A redshirt freshman may already have attended college for a year. The queries recognize a draft selection or next-season NBA appearance and retain all observed fifth and later seasons. A degree can precede a graduate transfer. The database has 39 documented degree events, so a nationwide graduation-adjusted point estimate is unavailable. A senior who disappears remains unresolved unless there is stronger evidence.

| 2024–25 freshman cohort | Players | Confirmed transfers | NBA exits | Unresolved | Observed probability | Observed odds (transfer to all others) |
|---|---:|---:|---:|---:|---:|---:|
| All D-I players | 978 | 224 | 18 | 170 | 22.90% | 0.297 to 1 |
| 247Sports | 88 | 36 | 15 | 1 | 40.91% | 0.692 to 1 |
| 247Sports Composite | 92 | 36 | 15 | 1 | 39.13% | 0.643 to 1 |
| ESPN | 93 | 35 | 15 | 1 | 37.63% | 0.603 to 1 |
| Rivals | 96 | 38 | 15 | 2 | 39.58% | 0.655 to 1 |

For all 978 freshmen, 224 documented moves give **22.90%**. If every one of the 170 unresolved players transferred within D-I, the rate would reach **40.29%**. For the 92 linked Composite top-100 freshmen, 36 moved and one outcome is unresolved, giving **39.13%–40.22%**. These are missing-outcome bounds. They assume the recorded player links and known outcomes are correct. Restricting to known college continuers answers a different question and can overstate the chance faced by a freshman at entry.

~~~sql
SELECT season, ranking_group, entrants, transfers, stayed, nba_exits,
       euroleague_exits, documented_ends, unresolved, observed_transfer_pct,
       upper_if_all_unknown_transferred_pct, pct_among_resolved,
       pct_among_known_college_continuers, observed_odds_to_one
FROM v_transfer_rates
WHERE population = 'First freshman season'
  AND ranking_group IN ('All D-I players','Rivals','ESPN','247Sports','247Sports Composite')
  AND (season = 2025 OR season IS NULL)
ORDER BY season IS NULL, ranking_group;
~~~

For a career transfer rate, count each person once. This captures a later observed switch even when a sit-out makes the year uncertain. Truncated careers can still raise the true rate above the observed figure.

~~~sql
SELECT COUNT(*) AS players, SUM(ever_observed_d1_transfer) AS players_who_moved,
       ROUND(100.0 * AVG(ever_observed_d1_transfer), 2) AS observed_career_pct
FROM v_career_transfers;

SELECT season, school, played_season_number, known_degree, next_school, outcome
FROM v_college_transition
WHERE player_id = 52111  -- Cameron Johnson, Pittsburgh and North Carolina
ORDER BY season;
~~~

## Inspect rankings and career stats

The ranking table preserves reported national ranks, stars, ratings, class, reported name and source. The preferred rankings view uses one publication per provider and class. It prioritizes the direct 247Sports editorial list when coverage is sufficient, then the publication with the most distinct top-100 positions. Sources can have tied, duplicated or missing positions. The 2026 merged Rivals/On3 series is separately labeled. Compare services in the same calendar years and check how many recruits link to college records.

~~~sql
SELECT r.class_year, r.provider, r.national_rank, s.title, s.url
FROM v_rankings r JOIN source s USING (source_id)
WHERE r.name = 'Dylan Harper' AND r.class_year = 2024
ORDER BY r.provider;

SELECT class_year, provider, top100_positions_observed, top100_people,
       top100_linked_to_college
FROM v_ranking_coverage WHERE class_year = 2024;

SELECT name, level, season, team, games, ppg, rpg, apg
FROM v_player_pathway
WHERE name IN ('Cooper Flagg', 'Luka Dončić')
ORDER BY name, season, level;
~~~

## Sources and updates

- College stats come from Bart Torvik, with NCAA rosters via sportsdataverse. Links across providers use normalized names and independent school, season, draft-selection, age or career-timing evidence where available. Review the match_basis fields for individual-player work. Nicknames can produce missed links and namesakes can produce mistaken links. [Bart Torvik](https://barttorvik.com/) · [NCAA roster archive](https://github.com/sportsdataverse/ncaa-mbb-hoops-data)
- Recruiting data comes from direct 247Sports lists, the Rivals/On3 comparison archive and RSCI final component rankings. The source table stores exact page-specific URLs. [247Sports Composite](https://247sports.com/season/2024-basketball/compositerecruitrankings/) · [Rivals comparison archive](https://www.on3.com/rivals/rankings/industry-comparison/basketball/2024/) · [RSCI](https://sites.google.com/site/rscihoops/home/rankings)
- Professional stats come from NBA Stats via sportsdataverse and EuroLeague game boxes published by 6.75 Analytics. High-school scoring comes from official Gatorade award pages. [NBA data](https://github.com/sportsdataverse/hoopR-nba-stats-data) · [Combine export](https://github.com/ismayc/nba-season-data) · [EuroLeague downloads](https://675hoops.com/downloads/) · [Gatorade awards](https://playeroftheyear.gatorade.com/)
- Dated and corroborated records from a partial 2016–22 transfer archive supplement roster changes. University records supply individual graduation evidence. Cameron Johnson graduated at Pittsburgh before transferring. Armando Bacot graduated in 2023 and played a fifth season at UNC. [Transfer archive](https://www.kaggle.com/datasets/masaishi/collegebasketballtransferportal20162022) · [Johnson](https://goheels.com/news/2017/6/16/211628690) · [Bacot](https://goheels.com/sports/mens-basketball/roster/armando-bacot/24703)

For updates, enable foreign keys, register the source URL, resolve the player ID and insert new observations into the relevant base table. Analytical views recalculate from the records. Mark a season complete only after the full college season has been loaded. Refresh the project-source export when publishing a new snapshot.
