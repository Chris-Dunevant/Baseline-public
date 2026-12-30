-- Run on the private research/lab.duckdb. Fixed cutoff; newest five vs preceding five.
WITH sample AS (
  SELECT game_id,game_date,team,opponent,home,points,allowed,
         row_number() OVER (ORDER BY game_date DESC,game_id DESC) AS rn
  FROM nba_game WHERE team='DEN' AND season=2027 AND game_date<=DATE '2026-12-19'
  QUALIFY rn<=10
), sides AS (
  SELECT s.game_id,s.rn,s.home,g.team,g.points,g.allowed,
         sum(l.points) AS logged,sum(l.fgm) AS fgm,sum(l.fga) AS fga,
         sum(l.three_pm) AS threes,sum(l.three_pa) AS attempts3,
         sum(l.ftm) AS ftm,sum(l.fta) AS fta,sum(l.turnovers) AS player_tov
  FROM sample s JOIN nba_game g ON g.game_id=s.game_id AND g.season=2027
    AND g.team IN (s.team,s.opponent)
  LEFT JOIN nba_logs l ON l.game_id=g.game_id AND l.team=g.team AND l.season=g.season
  GROUP BY ALL
)
SELECT rn<=5 AS recent,team='DEN' AS denver,count(*) AS games,
       count(*) FILTER (WHERE logged=points AND 2*fgm+threes+ftm=points) AS reconciled,
       sum(home) AS denver_home,sum((points>allowed)::INT) AS wins,
       avg(points) AS ppg,avg(points-allowed) AS margin,median(points-allowed) AS median_margin,
       sum(fgm-threes)*2 AS pts2,sum(threes)*3 AS pts3,sum(ftm) AS pts_ft,
       sum(fta) AS fta,sum(attempts3) AS attempts3,
       round(100*sum(fgm+0.5*threes)/nullif(sum(fga),0),1) AS efg_pct,sum(player_tov) AS player_tov
FROM sides GROUP BY ALL ORDER BY recent,denver DESC;
