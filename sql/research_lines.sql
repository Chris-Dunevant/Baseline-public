SELECT v.player_id,v.name,v.season,v.level,v.team,v.games,round(v.ppg,2) ppg,round(v.rpg,2) rpg,round(v.apg,2) apg,s.efg_pct,s.ts_pct,s.scoring_discrepancy
FROM v_player_pathway v LEFT JOIN v_shooting s ON s.player_id=v.player_id AND s.level=v.level AND s.season=v.season
ORDER BY v.player_id,v.season,v.level,v.team;
