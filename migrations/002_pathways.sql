CREATE TABLE migration(version INTEGER PRIMARY KEY, digest TEXT NOT NULL, applied TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE import_log(digest TEXT PRIMARY KEY, target TEXT NOT NULL, rows INTEGER NOT NULL, applied TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE UNIQUE INDEX one_portal_outcome ON portal_move(player_id,season);

-- Existing provider records remain authoritative. Scores are review priorities, not probabilities.
CREATE TABLE external_id(provider TEXT NOT NULL CHECK(provider NOT IN ('NBA','Torvik','EuroLeague','NCAA roster')),
 external_id TEXT NOT NULL, player_id INTEGER NOT NULL REFERENCES player, basis TEXT NOT NULL,
 source_id INTEGER NOT NULL REFERENCES source, PRIMARY KEY(provider,external_id));
CREATE VIEW v_player_ids AS
 SELECT 'NBA' provider, CAST(nba_id AS TEXT) external_id, player_id, match_basis basis FROM nba_identity
 UNION ALL SELECT DISTINCT 'Torvik',CAST(player_id AS TEXT),player_id,'college record' FROM college
 UNION ALL SELECT DISTINCT 'NCAA roster',ncaa_player_id,player_id,match_basis FROM college_roster WHERE ncaa_player_id IS NOT NULL
 UNION ALL SELECT 'EuroLeague',euro_id,player_id,min(match_basis) FROM euro GROUP BY euro_id,player_id
 UNION ALL SELECT provider,external_id,player_id,basis FROM external_id;
CREATE TABLE identity_review(provider TEXT NOT NULL, external_id TEXT NOT NULL, player_id INTEGER NOT NULL REFERENCES player,
 verdict TEXT NOT NULL CHECK(verdict IN ('confirmed','rejected')), note TEXT NOT NULL CHECK(length(trim(note))>0),
 reviewed TEXT DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(provider,external_id,player_id));
CREATE VIEW v_identity AS SELECT i.*, r.verdict,
 CASE WHEN verdict='confirmed' THEN 100 WHEN verdict='rejected' THEN 0
 WHEN basis LIKE '%ID only' THEN 40 WHEN basis LIKE '%name%' THEN 70 ELSE 90 END confidence
 FROM v_player_ids i LEFT JOIN identity_review r USING(provider,external_id,player_id);
CREATE VIEW v_review_queue AS SELECT * FROM v_identity WHERE verdict IS NULL AND confidence<90;
CREATE TABLE player_alias(player_id INTEGER NOT NULL REFERENCES player, alias TEXT NOT NULL, source_id INTEGER NOT NULL REFERENCES source,
 PRIMARY KEY(player_id,alias,source_id));
CREATE VIEW v_aliases AS SELECT * FROM player_alias UNION SELECT player_id,reported_name,source_id FROM ranking;

CREATE TABLE team(team_id INTEGER PRIMARY KEY, league TEXT NOT NULL, name TEXT NOT NULL, UNIQUE(league,name));
INSERT INTO team(league,name)
 SELECT 'D-I',school FROM college UNION SELECT 'D-I',school FROM college_roster
 UNION SELECT 'NBA',reported_team FROM nba WHERE reported_team IS NOT NULL
 UNION SELECT 'EuroLeague',club FROM euro UNION SELECT 'Prep',school FROM prep_stat;
CREATE TABLE team_alias(league TEXT NOT NULL, label TEXT NOT NULL, first_year INTEGER NOT NULL, last_year INTEGER NOT NULL,
 team_id INTEGER NOT NULL REFERENCES team, source_id INTEGER REFERENCES source,
 CHECK(first_year<=last_year), PRIMARY KEY(league,label,first_year));
INSERT INTO team_alias SELECT league,name,0,9999,team_id,NULL FROM team;
CREATE TRIGGER valid_alias BEFORE INSERT ON team_alias BEGIN
 SELECT RAISE(ABORT,'invalid league or overlapping alias') WHERE NOT EXISTS
 (SELECT 1 FROM team WHERE team_id=new.team_id AND league=new.league) OR EXISTS
 (SELECT 1 FROM team_alias WHERE league=new.league AND label=new.label AND first_year<=new.last_year AND last_year>=new.first_year);
END;
CREATE TRIGGER replace_alias BEFORE UPDATE ON team_alias BEGIN SELECT RAISE(ABORT,'delete then insert alias periods in a transaction'); END;
CREATE TABLE affiliation(team_id INTEGER NOT NULL REFERENCES team, season INTEGER NOT NULL, conference TEXT NOT NULL,
 source_id INTEGER NOT NULL REFERENCES source, PRIMARY KEY(team_id,season));
CREATE VIEW v_college_team AS SELECT c.*,a.team_id,t.name canonical_school,f.conference FROM college c
 LEFT JOIN team_alias a ON a.league='D-I' AND a.label=c.school AND c.season BETWEEN a.first_year AND a.last_year
 LEFT JOIN team t ON t.team_id=a.team_id LEFT JOIN affiliation f ON f.team_id=a.team_id AND f.season=c.season;

CREATE TABLE timeline(player_id INTEGER NOT NULL REFERENCES player, season INTEGER NOT NULL,
 kind TEXT NOT NULL CHECK(kind IN ('commitment','withdrawal','redshirt','draft_declaration','pro_contract','portal_entry','graduation','transfer')),
 event_date TEXT NOT NULL CHECK(date(event_date,'+0 days') IS event_date), detail TEXT NOT NULL, source_id INTEGER NOT NULL REFERENCES source,
 PRIMARY KEY(player_id,kind,event_date,detail));
CREATE VIEW v_events AS SELECT * FROM timeline
 UNION ALL SELECT player_id,season,event,NULL,NULL,source_id FROM college_milestone
 UNION ALL SELECT player_id,season,'portal_move',NULL,origin||' -> '||destination,source_id FROM portal_move
 UNION ALL SELECT player_id,draft_year,'draft_record',NULL,team,source_id FROM draft;

CREATE VIEW v_quality AS
 SELECT 'missing college box stats' issue, player_id,season,school detail FROM college WHERE ppg IS NULL OR rpg IS NULL OR apg IS NULL
 UNION ALL SELECT 'shooting makes exceed attempts',player_id,season,school FROM college WHERE ftm>fta OR two_pm>two_pa OR three_pm>three_pa
 UNION ALL SELECT 'unmapped school',player_id,season,school FROM v_college_team WHERE team_id IS NULL
 UNION ALL SELECT 'roster disagreement',c.player_id,c.season,c.school||' vs '||r.school FROM college c JOIN college_roster r USING(player_id,season) WHERE c.school<>r.school
 UNION ALL SELECT 'incomplete college coverage',NULL,season,NULL FROM coverage WHERE college_complete=0 OR NOT EXISTS(SELECT 1 FROM college c WHERE c.season=coverage.season)
 UNION ALL SELECT DISTINCT 'missing coverage flag',NULL,season,NULL FROM college WHERE season NOT IN (SELECT season FROM coverage)
 UNION ALL SELECT 'identity review',player_id,NULL,provider||':'||external_id FROM v_review_queue
 UNION ALL SELECT 'conflicting provider ID',NULL,NULL,provider||':'||external_id FROM v_player_ids GROUP BY provider,external_id HAVING count(DISTINCT player_id)>1
 UNION ALL SELECT 'rejected identity',player_id,NULL,provider||':'||external_id FROM identity_review WHERE verdict='rejected'
 UNION ALL SELECT 'missing barefoot height',player_id,combine_year,NULL FROM combine WHERE without_shoes_in IS NULL;
