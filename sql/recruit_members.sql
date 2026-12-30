-- Completed archive only. Keep the same observation windows as v_recruit_results.
WITH ranks AS (
  SELECT provider,class_year,national_rank,player_id,name,
    CASE WHEN national_rank<=10 THEN '01-10' WHEN national_rank<=25 THEN '11-25'
         WHEN national_rank<=50 THEN '26-50' ELSE '51-100' END band
  FROM v_rankings WHERE national_rank BETWEEN 1 AND 100
), schools AS (
  SELECT player_id,group_concat(season||' '||school,' · ') path
  FROM (SELECT player_id,season,school FROM college WHERE games>0 ORDER BY player_id,season,school)
  GROUP BY player_id
)
SELECT r.provider,r.class_year,r.band,r.national_rank,r.player_id,r.name,s.path,
  (SELECT min(draft_year) FROM draft d WHERE d.player_id=r.player_id AND pick>0
   AND draft_year BETWEEN r.class_year+1 AND r.class_year+5) drafted,
  count(n.season) seasons,sum(n.games) games,sum(n.points) points
FROM ranks r JOIN v_recruit_results v USING(provider,class_year,band)
LEFT JOIN schools s ON s.player_id=r.player_id
LEFT JOIN nba n ON n.player_id=r.player_id AND n.season BETWEEN r.class_year+2 AND r.class_year+6 AND n.games>0
GROUP BY r.provider,r.class_year,r.band,r.national_rank,r.player_id,r.name,s.path
ORDER BY r.provider,r.class_year,r.national_rank,r.player_id
