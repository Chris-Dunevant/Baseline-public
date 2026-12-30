# NBA regular-season feed

Run from the project root with DuckDB installed and the development database available:

```sh
python nba_feed.py
python -m unittest discover -s tests -p test_nba_feed.py
```

The first command downloads missing files into `dev.LOCAL.parent / 'raw'`, verifies every SHA-256 against `nba_feed.json`, and checks joins using `dev.readonly(dev.LOCAL)`. It never writes SQLite. Subsequent loads can run offline. A digest mismatch stops the load; move the offending cache file aside and retry the pinned download rather than accepting a new digest. Integration tests skip if the cache or database is absent.

## API

```python
from contextlib import closing
import dev, nba_feed

with closing(dev.readonly(dev.LOCAL)) as db:
    feed = nba_feed.load(db)
```

`feed` contains three lists of dictionaries. `season` is the ending year, 1997–2026. Only league `00`, `Regular Season`, `Totals` records are used.

- `players`: 14,569 rows keyed by `(season, nba_id)`. Use `nba_identity.nba_id` to obtain the internal `player_id`. Player-specific fields: `nba_id`, `team_count`, `usage_pct`. The loader reconciles reported team, team count, games, field goals made and attempted against `nba`. The 1,782 multi-team rows cover the full player season, **not** the reported team's stint.
- `teams`: 892 rows keyed by `(season, team)`. Team-specific fields: `wins`, `points`, `rebounds`, `assists`, `steals`, `blocks`, `turnovers`, `three_pm`, `three_pa`, `ftm`, `fta`. Independent team base and advanced files must agree on season, team ID, name, games and record. The player file supplies only the season-specific team ID/abbreviation mapping, never any team statistic. `team` matches `nba.reported_team` even for historical codes such as `NOK`.
- `sources`: 90 rows with `season`, `kind` (`player_advanced`, `team_advanced`, `team_base`), `url`, `digest` (SHA-256 hex). `nba_feed.sources()` returns the same manifest without downloading anything.

Shared player/team fields: `season`, `team`, `team_id` (NBA team ID), `name`, `games`, `fgm`, `fga`, `off_rating`, `def_rating`, `net_rating`, `pace`, `poss`, `ast_pct`, `reb_pct`, `oreb_pct`, `dreb_pct`. Ratings are the published non-estimated values; net rating can differ from subtraction after rounding. Percentages are on a 0–100 scale. Missing values are `None`. For the one zero-possession player (2010, NBA ID 201191), `poss` remains 0 and rates and pace are `None`. Positive-possession samples retain source values, including zeros and small-sample extremes.

## Provenance

All files come from `sportsdataverse/hoopR-nba-stats-data` at `634d595f3742ea6d8d8960be14af75dc7bc1418d`, directory `nba_stats/leaguedash/parquet`, the same revision and directory as the existing 30 player base URLs in `source`. `nba_feed.json` maps exact upstream filenames to digests. Regenerate neither the revision nor the digests automatically: review them together with the source table and reconciliation tests before changing snapshots.
