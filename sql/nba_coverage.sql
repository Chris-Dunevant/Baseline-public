WITH individuals AS (
 SELECT season, count(*) AS players, count(photo) AS photos, count(logo) AS with_logo,
        count(usage_pct) AS with_usage, count(tracking_gp) AS tracked,
        sum(games<>gp OR points<>pts OR gp IS NULL) AS log_differences
 FROM v_nba_players LEFT JOIN (
    SELECT season,nba_id,count(*) gp,sum(points) pts FROM nba_appearance GROUP BY season,nba_id
 ) USING(season,nba_id) GROUP BY season
), clubs AS (
 SELECT season,count(*) AS teams,count(logo) AS logos,sum(games)/2 AS games
 FROM v_nba_teams GROUP BY season
), totals AS (SELECT * FROM individuals JOIN clubs USING(season))
SELECT *,round(100.0*photos/players,1) photo_pct FROM totals
UNION ALL SELECT '2016 onward',sum(players),sum(photos),sum(with_logo),sum(with_usage),sum(tracked),sum(log_differences),sum(teams),sum(logos),sum(games),round(100.0*sum(photos)/sum(players),1) FROM totals WHERE season>=2016
UNION ALL SELECT 'Total',sum(players),sum(photos),sum(with_logo),sum(with_usage),sum(tracked),sum(log_differences),sum(teams),sum(logos),sum(games),round(100.0*sum(photos)/sum(players),1) FROM totals;
