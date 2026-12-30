SELECT season, population, ranking_group, entrants, transfers, unresolved,
       observed_transfer_pct, upper_if_all_unknown_transferred_pct
FROM v_transfer_rates
WHERE season = 2025 AND ranking_group = 'All D-I players'
ORDER BY population;
