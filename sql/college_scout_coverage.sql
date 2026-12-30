-- DuckDB after research.py, dashboard minimum sample.
SELECT count(*) AS player_rows,count(l.path) AS with_logo,count(*)-count(l.path) AS without_logo,
 round(100.0*count(l.path)/count(*),2) AS coverage_pct
FROM scouting s LEFT JOIN college_logos l USING(season,team_id) WHERE s.gp>=10;
