DROP VIEW v_box_candidates;
CREATE VIEW v_box_candidates AS
WITH candidates AS (
 SELECT b.*,c.school,c.games base_games,c.ppg,c.two_pm*2+c.three_pm*3+c.ftm shot_points,
 count(*) OVER(PARTITION BY b.player_id,b.season) alternatives,
 count(*) OVER(PARTITION BY b.athlete,b.season) teams
 FROM box_season b INDEXED BY box_candidate JOIN college c USING(player_id,season)
), evidence AS (
 SELECT b.*,r.verdict,r.note,
 CASE WHEN r.verdict IS NOT NULL THEN r.verdict
 WHEN alternatives>1 OR teams>1 THEN 'ambiguous'
 WHEN games=base_games AND games>=10 AND abs(points-ppg*games)<0.1 THEN 'corroborated'
 ELSE 'review' END status
 FROM candidates b LEFT JOIN identity_review r ON r.provider='hoopR' AND r.external_id=cast(b.athlete AS TEXT) AND r.player_id=b.player_id
)
SELECT * FROM evidence;
