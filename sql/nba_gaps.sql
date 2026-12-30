WITH games AS (
 SELECT season,team,count(*) gp,sum(points) pts FROM nba_game GROUP BY 1,2
), logs AS (
 SELECT season,nba_id,count(*) gp,sum(points) pts FROM nba_appearance GROUP BY 1,2
)
SELECT 'player' AS kind,v.season,name,team,games,gp,points,pts,v.nba_id FROM v_nba_players v LEFT JOIN logs USING(season,nba_id)
 WHERE games IS NOT gp OR points IS NOT pts
UNION ALL
SELECT 'team',v.season,name,team,games,gp,points,pts,NULL FROM v_nba_teams v LEFT JOIN games USING(season,team)
 WHERE games IS NOT gp OR points IS NOT pts
ORDER BY season,name;
