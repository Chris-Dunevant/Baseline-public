-- One person cannot play for two schools on one date. A player's ESPN numbers come from matching school, season and name.
-- A 'number' row is ESPN's own mix-up: one athlete number with games for two schools that day. It cannot show which
-- of our players is wrong, so for those numbers only the seasons matched to a player count toward a 'player' row.
WITH days AS (SELECT DISTINCT season,team_id,athlete_id,game_date,
  regexp_replace(lower(strip_accents(athlete_display_name)),'[^a-z0-9]','','g') name FROM games),
mixed AS (SELECT DISTINCT athlete_id FROM days GROUP BY athlete_id,game_date HAVING count(DISTINCT team_id)>1),
matched AS (SELECT DISTINCT c.player_id,d.athlete_id,d.season,d.team_id FROM college_media c
  JOIN (SELECT DISTINCT player_id,regexp_replace(lower(strip_accents(name)),'[^a-z0-9]','','g') name FROM players) p USING(player_id)
  JOIN days d USING(season,team_id,name)),
played AS (
  SELECT m.player_id,d.game_date,d.team_id FROM (SELECT DISTINCT player_id,athlete_id FROM matched) m
    JOIN days d USING(athlete_id) WHERE athlete_id NOT IN (FROM mixed)
  UNION SELECT m.player_id,d.game_date,d.team_id FROM matched m
    JOIN days d USING(athlete_id,season,team_id) WHERE athlete_id IN (FROM mixed)),
clashes AS (
  SELECT 'player' kind,player_id id,game_date FROM played GROUP BY ALL HAVING count(DISTINCT team_id)>1
  UNION ALL SELECT 'number',athlete_id,game_date FROM days GROUP BY ALL HAVING count(DISTINCT team_id)>1)
SELECT kind,id,CASE kind WHEN 'player' THEN (SELECT min(name) FROM players WHERE player_id=id)
  ELSE (SELECT min(athlete_display_name) FROM games WHERE athlete_id=id) END person,count(*) dates
FROM clashes GROUP BY kind,id ORDER BY kind,id
