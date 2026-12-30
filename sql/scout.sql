CREATE TABLE registry AS
WITH teams AS (SELECT season,team_id,mode(team_location ORDER BY team_location) school,
 string_agg(DISTINCT team_display_name,' / ' ORDER BY team_display_name) labels FROM games GROUP BY ALL
 UNION ALL -- Teams in the latest standings feed that have no player box yet. Earlier seasons list only teams that played.
 SELECT season,team_id,min(team_location),min(team_display_name) FROM standings s
 WHERE season=(SELECT max(season) FROM standings) AND NOT EXISTS (SELECT 1 FROM games g WHERE g.season=s.season AND g.team_id=s.team_id) GROUP BY ALL),
 -- An event such as the College Basketball Crown is listed like a conference. With two listings, keep
 -- the one that also lists every opponent in the team's conference games.
 meetings AS (SELECT DISTINCT season,team_id,opponent_team_id FROM games JOIN schedules USING(season,game_id) WHERE conference_competition),
 listed AS (SELECT s.season,s.team_id,s.group_name,bool_and(EXISTS(SELECT 1 FROM standings o WHERE o.season=m.season
 AND o.team_id=m.opponent_team_id AND o.group_name=s.group_name)) own
 FROM (SELECT DISTINCT season,team_id,group_name FROM standings) s LEFT JOIN meetings m USING(season,team_id) GROUP BY ALL),
 affiliations AS (SELECT season,team_id,CASE WHEN count(*)=1 THEN min(group_name)
 WHEN count(*) FILTER(own)=1 THEN min(group_name) FILTER(own) END conference,
 CASE WHEN count(*) FILTER(own)=1 THEN 1 ELSE count(*) END affiliations FROM listed GROUP BY ALL)
SELECT *,lag(conference) OVER(PARTITION BY team_id ORDER BY season) previous_observed_conference
FROM teams LEFT JOIN affiliations USING(season,team_id);

CREATE TABLE team_context AS
WITH sides AS (
 SELECT t.season,t.game_id,t.team_id,t.opponent_team_id,t.team_score,o.team_score allowed,
 t.field_goals_attempted+0.475*t.free_throws_attempted+t.total_turnovers used,
 (t.field_goals_attempted+0.475*t.free_throws_attempted+t.total_turnovers-t.offensive_rebounds+
 o.field_goals_attempted+0.475*o.free_throws_attempted+o.total_turnovers-o.offensive_rebounds)/2 poss,
 t.total_rebounds+o.total_rebounds boards,t.field_goals_made team_fg,
 t.team_score>o.team_score won
 FROM team_boxes t JOIN team_boxes o ON t.season=o.season AND t.game_id=o.game_id AND t.opponent_team_id=o.team_id
), strength AS (
 SELECT *, (sum(won::int) OVER w-won::int)/nullif(count(*) OVER w-1,0) win_ex_game,
 (sum(allowed) OVER w-allowed)*100/nullif(sum(poss) OVER w-poss,0) def_ex_game
 FROM sides WINDOW w AS (PARTITION BY season,team_id)
), clocks AS (SELECT season,game_id,team_id,sum(minutes)/5 duration FROM games GROUP BY ALL)
SELECT t.*,c.duration,o.win_ex_game opponent_win,o.def_ex_game opponent_def,
 100*t.team_score/nullif(t.poss,0) offense,100*t.allowed/nullif(t.poss,0) defense,
 t.poss*40/nullif(c.duration,0) pace
FROM strength t JOIN strength o ON t.season=o.season AND t.game_id=o.game_id AND t.opponent_team_id=o.team_id
LEFT JOIN clocks c ON c.season=t.season AND c.game_id=t.game_id AND c.team_id=t.team_id;

CREATE TABLE populations AS
SELECT DISTINCT g.season,g.game_id,g.team_id,g.season_type=2 regular,g.season_type=3 postseason,
 s.conference_competition conference_game,s.neutral_site,
 g.season_type=3 AND regexp_matches(lower(s.notes_headline),'ncaa (men.s |division i )?(basketball )?(tournament|championship)|men.s basketball championship') ncaa,
 r.affiliations>0 listed_opponent,
 gap.game_id IS NULL AND t.duration BETWEEN 38 AND 70 AND t.poss>0 AND o.duration BETWEEN 38 AND 70 clean
FROM (SELECT DISTINCT season,game_id,team_id,opponent_team_id,season_type FROM games) g
LEFT JOIN schedules s USING(season,game_id)
LEFT JOIN registry r ON r.season=g.season AND r.team_id=g.opponent_team_id
LEFT JOIN (SELECT DISTINCT season,game_id FROM game_gaps) gap ON gap.season=g.season AND gap.game_id=g.game_id
LEFT JOIN team_context t ON t.season=g.season AND t.game_id=g.game_id AND t.team_id=g.team_id
LEFT JOIN team_context o ON o.season=g.season AND o.game_id=g.game_id AND o.team_id=g.opponent_team_id;

CREATE TEMP TABLE log AS
SELECT g.*,p.* EXCLUDE(season,game_id,team_id),t.opponent_win,t.opponent_def,t.poss,t.duration,t.used,t.boards,t.team_fg,
 row_number() OVER(PARTITION BY g.season,g.team_id,g.athlete_id ORDER BY game_date DESC,g.game_id DESC) recent
FROM games g JOIN populations p USING(season,game_id,team_id) LEFT JOIN team_context t USING(season,game_id,team_id);

CREATE TABLE splits AS SELECT season,athlete_id,team_id,population,count(*) gp,sum(points) pts,round(avg(points),2) ppg,
 round(avg(minutes),2) mpg,round(avg(rebounds),2) rpg,round(avg(assists),2) apg,
 round(50*sum(points)/nullif(sum(field_goals_attempted+.44*free_throws_attempted),0),2) ts_pct
FROM (SELECT *,unnest([if(regular,'Regular',NULL),if(postseason,'Postseason',NULL),if(ncaa,'NCAA',NULL),if(conference_game,'Conference',NULL),if(listed_opponent,'Listed opponent',NULL),if(clean,'Score checked',NULL)]) population FROM log)
WHERE population IS NOT NULL GROUP BY ALL;

CREATE TABLE scouting AS
WITH stats AS (SELECT season,athlete_id,team_id,mode(athlete_display_name ORDER BY athlete_display_name) name,
 count(*) gp,sum(points) pts,avg(points) ppg,avg(minutes) mpg,avg(rebounds) rpg,avg(assists) apg,
 sum(field_goals_made) fgm,sum(three_point_field_goals_made) threes,sum(field_goals_attempted) fga,sum(free_throws_attempted) fta,
 stddev_samp(points) volatility,quantile_cont(points,.1) floor_pts,quantile_cont(points,.9) ceiling_pts,
 avg(opponent_win)*100 sos,count(opponent_win) sos_gp,avg(points) FILTER(opponent_win>=.65) strong_ppg,
 count(*) FILTER(clean) clean_gp,
 100*sum(points) FILTER(clean)/nullif(sum(poss*minutes/duration) FILTER(clean),0) pts100,
 100*sum(field_goals_attempted+.475*free_throws_attempted+turnovers) FILTER(clean)/nullif(sum(used*minutes/duration) FILTER(clean),0) usage_pct,
 100*sum(rebounds) FILTER(clean)/nullif(sum(boards*minutes/duration) FILTER(clean),0) reb_pct,
 100*sum(assists) FILTER(clean)/nullif(sum(team_fg*minutes/duration-field_goals_made) FILTER(clean),0) ast_pct,
 avg(points) FILTER(recent<=5) last5,avg(points) FILTER(recent BETWEEN 6 AND 15) prior10,
 avg(minutes) FILTER(recent<=5) last_mpg, avg(minutes) FILTER(recent BETWEEN 6 AND 15) prior_mpg
 FROM log GROUP BY season,athlete_id,team_id),
 rates AS (SELECT *,50*pts/nullif(fga+.44*fta,0) ts_pct,100*(fgm+.5*threes)/nullif(fga,0) efg_pct,
 count(*) OVER(PARTITION BY season,athlete_id) stints FROM stats),
 changes AS (SELECT a.*,a.ppg-b.ppg delta_ppg,(a.mpg-b.mpg)*b.ppg/b.mpg role_change,
 a.mpg*(a.ppg/a.mpg-b.ppg/b.mpg) rate_change FROM rates a LEFT JOIN rates b ON a.athlete_id=b.athlete_id AND a.season=b.season+1 AND a.stints=1 AND b.stints=1 AND a.gp>=10 AND b.gp>=10)
SELECT c.* REPLACE (if(ast_pct BETWEEN 0 AND 100,ast_pct,NULL) AS ast_pct,
 if(usage_pct BETWEEN 0 AND 100,usage_pct,NULL) AS usage_pct,if(reb_pct BETWEEN 0 AND 100,reb_pct,NULL) AS reb_pct),r.school,r.conference,c.gp>=15 AND last5-prior10>=5 AND last_mpg>=20 surge,
 last5-prior10 form_change,last_mpg-prior_mpg minutes_change FROM changes c JOIN registry r USING(season,team_id);
