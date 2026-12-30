# Metric definitions

Names that start with `v_` are SQL views, mostly defined in `migrations/`. `research.py` writes the CSV files.

- `v_shooting`: effective FG% = 100 × (FGM + 0.5 × 3PM)/FGA. True shooting = 50 × points/(FGA + 0.44 × FTA). College points are reconstructed from makes; † means PPG × games differs by more than one point. Scope of the source game sets may differ. No division by zero. `v_nba_rates` adds per-36 and box-score efficiency, not PER.
- `v_recruit_results`: one preferred top-100 record per class, provider and person. Draft years class+1 to +5, NBA season end years +2 to +6. Latest incomplete windows excluded using database maxima. Missing links are not proof of failure. Compare only common coverage years. Seasons are averaged across all recruits and NBA PPG is weighted by games.
- `v_move_pairs` compares consecutive playing records only. `v_move_comparison` requires at least ten games in each year and known PPG. For each matched mover subtract the mean stayer change in the same season, class, 5-PPG band and 10-game band. No adjustment for minutes, competition or selection. This is not a causal effect or a transfer rate. For rates use `rates.csv` with population, season, entrants and unresolved.
- DuckDB example: `SELECT season, avg(pts36) FROM nba_rates WHERE minutes>=1000 GROUP BY season ORDER BY season;` Each qualifying player-season has equal weight.
