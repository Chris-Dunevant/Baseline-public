-- Team boxes are a comparison feed, not an authoritative schedule.
CREATE TABLE game_gaps AS
WITH p AS (SELECT season,game_id,team_id,sum(points) player_total FROM games GROUP BY ALL)
SELECT season,game_id,team_id,team_score,player_total,
 CASE WHEN team_score IS NULL THEN 'no team score' WHEN player_total IS NULL THEN 'no played rows' ELSE 'score mismatch' END issue
FROM team_boxes FULL JOIN p USING(season,game_id,team_id)
WHERE team_score IS DISTINCT FROM player_total;

CREATE TABLE coverage_monitor AS
WITH t AS (SELECT season,count(distinct game_id) team_games FROM team_boxes GROUP BY season),
p AS (SELECT season,count(distinct game_id) player_games,count(*) appearances FROM games GROUP BY season),
g AS (SELECT season,count(*) FILTER(issue='no team score') missing_team_sides,
 count(*) FILTER(issue='no played rows') missing_player_sides,count(*) FILTER(issue='score mismatch') disagreements FROM game_gaps GROUP BY season),
s AS (SELECT *,lag(player_games) OVER(ORDER BY season) prior_games FROM p JOIN t USING(season) LEFT JOIN g USING(season))
SELECT season,team_games,player_games,appearances,coalesce(missing_team_sides,0) missing_team_rows,
 coalesce(missing_player_sides,0) missing_player_rows,coalesce(disagreements,0) scoring_gaps,
 round(100.0*(player_games-prior_games)/prior_games,1) change_pct,
 coalesce(abs(player_games-prior_games)>0.15*prior_games,false) volume_alert FROM s ORDER BY season;

CREATE TABLE reliability AS
WITH played AS (
 SELECT season,athlete_id athlete,team_location team,count(*) linked_games,sum(points) linked_points,
 count(*) FILTER(season_type=2) type2_games,sum(points) FILTER(season_type=2) type2_points,
 count(*) FILTER(season_type=3) type3_games,mode(athlete_jersey ORDER BY athlete_jersey) jersey,
 mode(athlete_position_abbreviation ORDER BY athlete_position_abbreviation) position_code,
 count(*) FILTER(gap.issue IS NOT NULL) suspect_games
 FROM games LEFT JOIN game_gaps gap USING(season,game_id,team_id) GROUP BY season,athlete_id,team_location
), zeros AS (
 SELECT season,athlete_id athlete,team_location team,count(distinct game_id) zero_games,sum(points) zero_points
 FROM raw_players WHERE minutes=0 AND NOT did_not_play AND athlete_id IS NOT NULL GROUP BY ALL
), matched AS (
 SELECT r.*,p.* EXCLUDE(season,athlete,team),coalesce(z.zero_games,0) zero_games,coalesce(z.zero_points,0) zero_points,
 count(distinct player_id) OVER(PARTITION BY r.athlete) id_count,
 count(*) OVER(PARTITION BY player_id,r.athlete ORDER BY season RANGE BETWEEN 1 PRECEDING AND 1 FOLLOWING)>1 adjacent
 FROM reconciliation r LEFT JOIN links l USING(player_id,season,athlete)
 LEFT JOIN played p USING(season,athlete,team) LEFT JOIN zeros z USING(season,athlete,team)
)
SELECT * EXCLUDE(id_count,adjacent),
 CASE WHEN athlete IS NULL THEN 'unlinked' WHEN id_count>1 THEN 'ID collision' WHEN status='confirmed' THEN 'reviewed'
 WHEN adjacent THEN 'adjacent season' ELSE 'single season evidence' END identity_evidence,
 CASE WHEN ppg IS NULL OR linked_games IS NULL THEN 'incomplete'
 WHEN flagged OR id_count>1 OR suspect_games>0 OR games<>linked_games OR abs(reported-linked_points)>1 THEN 'conflicting'
 WHEN status='confirmed' THEN 'reviewed agreement' WHEN status='corroborated' THEN 'corroborated' ELSE 'limited evidence' END confidence,
 CASE WHEN linked_games IS NULL OR ppg IS NULL THEN 'insufficient evidence'
 WHEN linked_games=games AND abs(linked_points-reported)<0.1 THEN 'positive minutes'
 WHEN linked_games<>games AND abs(linked_points-ppg*linked_games)<0.1 THEN 'PPG fits box denominator'
 WHEN type3_games>0 AND type2_games=games AND abs(type2_points-reported)<0.1 THEN 'type 2 only'
 WHEN zero_games>0 AND linked_games+zero_games=games AND abs(linked_points+zero_points-reported)<0.1 THEN 'include zero minutes'
 ELSE 'no tested match' END population_fit
FROM matched ORDER BY season,player_id;
