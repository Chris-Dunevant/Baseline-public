-- Local only. Match the leaderboard's filter, ordering and tiebreaker.
CREATE INDEX dev_scorers ON college(season, ppg DESC, player_id);
ANALYZE dev_scorers;
