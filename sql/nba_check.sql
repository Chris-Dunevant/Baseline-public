SELECT team,group_concat(distinct name) names, min(season) since,max(season) until,
 sum(games<>gp) AS gp_disagreements,sum(wins<>w) AS win_disagreements,sum(points<>pts) AS point_disagreements
 FROM nba_team JOIN (SELECT season,team,count(*) gp,sum(points>allowed) w,sum(points) pts FROM nba_game GROUP BY 1,2) USING(season,team) GROUP BY team ORDER BY team;
