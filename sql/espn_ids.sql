-- ESPN athlete numbers that open one career. A career season counts when its school, season and name match one athlete,
-- and no other career matches that athlete in that season. A number that ever matches a second career also needs its
-- season; the first one is used, because it stays the same as seasons are added.
WITH days AS (SELECT DISTINCT season,team_id,athlete_id,
  regexp_replace(lower(strip_accents(athlete_display_name)),'[^a-z0-9]','','g') name FROM games),
matched AS (SELECT DISTINCT c.player_id,d.athlete_id,d.season,d.team_id FROM college_media c
  JOIN (SELECT DISTINCT player_id,regexp_replace(lower(strip_accents(name)),'[^a-z0-9]','','g') name FROM players) p USING(player_id)
  JOIN days d USING(season,team_id,name)),
checked AS (SELECT *,
  count(DISTINCT athlete_id) OVER (PARTITION BY player_id,season,team_id)=1
    AND count(DISTINCT player_id) OVER (PARTITION BY athlete_id,season)=1 exact,
  count(DISTINCT player_id) OVER (PARTITION BY athlete_id)>1 shared FROM matched)
SELECT player_id,athlete_id,CASE WHEN shared THEN min(season) END season
FROM checked WHERE exact GROUP BY player_id,athlete_id,shared ORDER BY player_id,shared,athlete_id
