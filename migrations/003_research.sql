CREATE VIEW v_shooting AS
WITH shots AS (
 SELECT player_id,season,'College' level,school team,games,two_pm+three_pm fgm,two_pa+three_pa fga,three_pm,fta,
  2*two_pm+3*three_pm+ftm points,ppg*games reported,source_id FROM college
 UNION ALL SELECT player_id,season,'NBA',reported_team,games,fgm,fga,three_pm,fta,points,points,source_id FROM nba
)
SELECT *,round(100.0*(fgm+0.5*three_pm)/nullif(fga,0),2) efg_pct,
 round(50.0*points/nullif(fga+0.44*fta,0),2) ts_pct,
 round(1.0*points/nullif(fga+0.44*fta,0),3) points_per_shooting_attempt,
 abs(reported-points)>1 scoring_discrepancy FROM shots;
CREATE VIEW v_nba_rates AS SELECT player_id,season,minutes,
 round(36.0*points/nullif(minutes,0),2) pts36,round(36.0*rebounds/nullif(minutes,0),2) reb36,
 round(36.0*assists/nullif(minutes,0),2) ast36,
 round(1.0*(points+rebounds+assists+steals+blocks-(fga-fgm)-(fta-ftm)-turnovers)/nullif(games,0),2) eff_per_game FROM nba;
CREATE VIEW v_recruit_results AS
WITH cohort AS (
 SELECT r.provider,r.class_year,r.player_id,CASE WHEN national_rank<=10 THEN '01-10' WHEN national_rank<=25 THEN '11-25' WHEN national_rank<=50 THEN '26-50' ELSE '51-100' END band,
 EXISTS(SELECT 1 FROM draft d WHERE d.player_id=r.player_id AND pick>0 AND draft_year BETWEEN class_year+1 AND class_year+5) drafted,
 count(n.season) seasons,sum(n.points) points,sum(n.games) games
 FROM v_rankings r LEFT JOIN nba n ON n.player_id=r.player_id AND n.season BETWEEN r.class_year+2 AND r.class_year+6 AND n.games>0
 WHERE national_rank BETWEEN 1 AND 100 AND class_year+6<=(SELECT max(season) FROM nba) AND class_year+5<=(SELECT max(draft_year) FROM draft)
 GROUP BY r.provider,r.class_year,r.player_id
)
SELECT provider,class_year,band,count(*) recruits,sum(drafted) drafted_5y,sum(seasons>0) nba_5y,
 round(100.0*avg(drafted),2) draft_pct,round(100.0*avg(seasons>0),2) nba_pct,
 round(avg(seasons),3) seasons_per_recruit,round(1.0*sum(points)/nullif(sum(games),0),2) nba_ppg FROM cohort GROUP BY provider,class_year,band;
CREATE VIEW v_move_pairs AS
SELECT c.player_id,c.season,c.school origin,n.school destination,c.school<>n.school moved,c.class,
 c.games games_before,n.games games_after,c.ppg before_ppg,n.ppg after_ppg,n.ppg-c.ppg delta_ppg,n.rpg-c.rpg delta_rpg,n.apg-c.apg delta_apg,
 CAST(c.ppg/5 AS INT) scoring_band,CAST(c.games/10 AS INT) games_band
FROM college c JOIN college n ON n.player_id=c.player_id AND n.season=c.season+1
JOIN coverage cv ON cv.season=n.season AND cv.college_complete=1;
CREATE VIEW v_move_comparison AS
WITH pairs AS (SELECT * FROM v_move_pairs WHERE games_before>=10 AND games_after>=10 AND delta_ppg IS NOT NULL),
 controls AS (SELECT season,class,scoring_band,games_band,avg(delta_ppg) change,count(*) peers FROM pairs WHERE NOT moved GROUP BY season,class,scoring_band,games_band)
SELECT p.season,count(*) paired_movers,count(c.change) matched_movers,round(avg(delta_ppg),3) raw_delta_ppg,
 round(avg(delta_ppg-c.change),3) matched_difference_ppg,round(avg(delta_rpg),3) raw_delta_rpg,round(avg(delta_apg),3) raw_delta_apg
FROM pairs p LEFT JOIN controls c USING(season,class,scoring_band,games_band) WHERE p.moved GROUP BY p.season;
CREATE TABLE archive_impact(external_id TEXT NOT NULL,name TEXT NOT NULL,season INTEGER NOT NULL,poss INTEGER,minutes INTEGER,raptor_total REAL,war_total REAL,source_id INTEGER NOT NULL REFERENCES source,PRIMARY KEY(external_id,season));
CREATE TABLE archive_college(external_id TEXT NOT NULL,name TEXT NOT NULL,season INTEGER NOT NULL,team TEXT NOT NULL,games INTEGER,minutes REAL,points INTEGER,source_id INTEGER NOT NULL REFERENCES source,PRIMARY KEY(external_id,season,team));
CREATE TABLE archive_batch(digest TEXT PRIMARY KEY,source_id INTEGER NOT NULL REFERENCES source,rows INTEGER NOT NULL);
