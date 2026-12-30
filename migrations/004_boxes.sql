CREATE TABLE box_file(season INTEGER PRIMARY KEY, digest TEXT NOT NULL, source_id INTEGER NOT NULL REFERENCES source, appearances INTEGER NOT NULL CHECK(appearances>0));
CREATE TABLE box_season(season INTEGER REFERENCES box_file, athlete INTEGER, team TEXT, name TEXT NOT NULL,
 games INTEGER NOT NULL, points INTEGER NOT NULL, minutes REAL NOT NULL, player_id INTEGER REFERENCES player,
 PRIMARY KEY(season,athlete,team)) WITHOUT ROWID;
CREATE INDEX box_candidate ON box_season(player_id,season);
CREATE VIEW v_box_candidates AS
WITH candidates AS (
 SELECT b.*,c.school,c.games base_games,c.ppg,c.two_pm*2+c.three_pm*3+c.ftm shot_points,
 count(*) OVER(PARTITION BY b.player_id,b.season) alternatives,
 count(*) OVER(PARTITION BY b.athlete,b.season) teams
 FROM box_season b JOIN college c USING(player_id,season)
), evidence AS (
 SELECT b.*,r.verdict,r.note,
 CASE WHEN r.verdict IS NOT NULL THEN r.verdict
 WHEN alternatives>1 OR teams>1 THEN 'ambiguous'
 WHEN games=base_games AND games>=10 AND abs(points-ppg*games)<0.1 THEN 'corroborated'
 ELSE 'review' END status
 FROM candidates b LEFT JOIN identity_review r ON r.provider='hoopR' AND r.external_id=cast(b.athlete AS TEXT) AND r.player_id=b.player_id
)
SELECT * FROM evidence;
CREATE VIEW v_reconcile AS
WITH totals AS (
 SELECT c.player_id,c.season,c.school,c.games,c.ppg,c.ppg*c.games reported,c.two_pm*2+c.three_pm*3+c.ftm shot_points,
 b.athlete,b.status,b.games box_games,b.points box_points FROM college c LEFT JOIN v_box_candidates b
 ON c.player_id=b.player_id AND c.season=b.season AND b.alternatives=1 AND b.teams=1 AND b.status!='rejected'
)
SELECT *,abs(reported-shot_points)>1 flagged,
 CASE WHEN reported IS NULL OR shot_points IS NULL THEN 'missing'
 WHEN abs(reported-shot_points)<=1 THEN 'within tolerance'
 WHEN athlete IS NULL THEN 'no unique candidate'
 WHEN games<>box_games THEN 'different game count'
 WHEN abs(reported-box_points)<0.1 THEN 'box supports reported'
 WHEN shot_points=box_points THEN 'box supports shots'
 ELSE 'neither total' END comparison FROM totals;
