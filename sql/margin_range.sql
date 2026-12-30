-- How large is a usual change between two back-to-back five-game windows?
-- One row per league and stage: eight in ten changes in average scoring margin are within +/- `typical` points.
-- Fixed by the ten seasons ending with $completed, so games in progress never move it.
--   Teams: every NBA club; college teams listed in a conference that season, against any opponent, as on the team page.
--   Games: regular season, which in college includes conference tournaments. NBA play-in and postseason are not in the input.
--   Windows: skip a team's first 0-9 games (rotating by team and season, so every point of a season is sampled),
--     then compare games 1-5 with 6-10 of each following block of ten. No game is used twice for a team and no block crosses seasons.
--   College is split at 20 team games: early schedules mix strong and weak opponents, and one range would be too
--     narrow before that point and too wide after it. The NBA shows no such break.
-- Descriptive only. It does not adjust for opponents and says nothing about the next games. See RESEARCH.md.
WITH sides AS (
 SELECT 'nba' league,season,team,game_date,game_id,points-allowed margin FROM nba_game
 UNION ALL
 SELECT 'college',season,team_id::VARCHAR,b.game_date,game_id::VARCHAR,t.team_score-t.allowed
 FROM team_context t JOIN team_boxes b USING(season,game_id,team_id) JOIN registry r USING(season,team_id)
 WHERE b.season_type=2 AND r.affiliations>0
), numbered AS (
 SELECT *,row_number() OVER(PARTITION BY league,season,team ORDER BY game_date,game_id) played,
  (dense_rank() OVER(PARTITION BY league ORDER BY team)+season)%10 skipped
 FROM sides WHERE season BETWEEN $completed-9 AND $completed AND margin IS NOT NULL
), changes AS (
 SELECT league,season,team,max(played) played,
  avg(margin) FILTER((played-skipped-1)%10>=5)-avg(margin) FILTER((played-skipped-1)%10<5) change
 FROM numbered WHERE played>skipped
 GROUP BY league,season,team,(played-skipped-1)//10 HAVING count(*)=10
)
SELECT league,if(league='college' AND played>20,21,10) from_game,round(quantile_cont(abs(change),.8),1) typical,
 min(season) first_season,max(season) last_season,count(*) windows
FROM changes GROUP BY ALL ORDER BY league,from_game;
