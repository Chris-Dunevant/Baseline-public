-- No games threshold: descriptive only, not official scoring eligibility.
SELECT c.player_id, p.name, c.school, c.games, c.ppg
FROM college AS c JOIN player AS p USING (player_id)
WHERE c.season = 2025 AND c.ppg IS NOT NULL
ORDER BY c.ppg DESC, c.player_id
LIMIT 25;
