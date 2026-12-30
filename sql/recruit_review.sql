-- SQLite, completed dev.sqlite only. Preserve recruits without a linked appearance.
WITH recruits AS (
  SELECT class_year, player_id,
         CASE WHEN national_rank <= 10 THEN '01-10'
              WHEN national_rank <= 25 THEN '11-25'
              WHEN national_rank <= 50 THEN '26-50' ELSE '51-100' END AS band
  FROM v_rankings
  WHERE provider = '247Sports Composite' AND national_rank BETWEEN 1 AND 100
    AND class_year BETWEEN 2006 AND 2020
    AND class_year + 6 <= (SELECT max(season) FROM nba)
    AND class_year + 5 <= (SELECT max(draft_year) FROM draft)
), follow_up AS (
  SELECT r.class_year, r.band, r.player_id, sum(n.games) AS games_seen
  FROM recruits r LEFT JOIN nba n ON n.player_id = r.player_id AND n.games > 0
    AND n.season BETWEEN r.class_year + 2 AND r.class_year + 6
  GROUP BY r.class_year, r.band, r.player_id
)
SELECT class_year, band, count(*) AS recruits, count(games_seen) AS appeared,
       count(*) FILTER (WHERE games_seen >= 100) AS games_100_plus
FROM follow_up GROUP BY class_year, band ORDER BY class_year, band;
