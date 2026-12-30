CREATE TABLE player(player_id INTEGER PRIMARY KEY, name TEXT NOT NULL);

CREATE TABLE source(source_id INTEGER PRIMARY KEY, title TEXT NOT NULL, url TEXT NOT NULL UNIQUE);

CREATE TABLE college(player_id INTEGER NOT NULL REFERENCES player,season INTEGER NOT NULL,school TEXT NOT NULL,class TEXT,torvik_height_in REAL,games INTEGER NOT NULL CHECK(games>0),ppg REAL,rpg REAL,apg REAL,spg REAL,bpg REAL,ftm INTEGER,fta INTEGER,two_pm INTEGER,two_pa INTEGER,three_pm INTEGER,three_pa INTEGER,source_id INTEGER REFERENCES source,PRIMARY KEY(player_id,season));

CREATE TABLE college_roster(player_id INTEGER NOT NULL REFERENCES player,season INTEGER NOT NULL,school TEXT NOT NULL,ncaa_player_id TEXT,listed_height_in REAL,high_school TEXT,games INTEGER,match_basis TEXT NOT NULL,source_id INTEGER REFERENCES source,PRIMARY KEY(player_id,season,school));

CREATE TABLE nba_identity(nba_id INTEGER PRIMARY KEY,player_id INTEGER NOT NULL UNIQUE REFERENCES player,match_basis TEXT NOT NULL);

CREATE TABLE nba(player_id INTEGER NOT NULL REFERENCES player,season INTEGER NOT NULL,reported_team TEXT,team_count INTEGER,games INTEGER,minutes REAL,points INTEGER,rebounds INTEGER,assists INTEGER,steals INTEGER,blocks INTEGER,turnovers INTEGER,fgm INTEGER,fga INTEGER,three_pm INTEGER,three_pa INTEGER,ftm INTEGER,fta INTEGER,source_id INTEGER REFERENCES source,PRIMARY KEY(player_id,season));

CREATE TABLE draft(player_id INTEGER NOT NULL REFERENCES player,draft_year INTEGER NOT NULL,pick INTEGER,team TEXT,organization TEXT,source_id INTEGER REFERENCES source,PRIMARY KEY(player_id,draft_year));

CREATE TABLE combine(player_id INTEGER NOT NULL REFERENCES player,combine_year INTEGER NOT NULL,without_shoes_in REAL,with_shoes_in REAL,wingspan_in REAL,standing_reach_in REAL,weight_lb REAL,source_id INTEGER REFERENCES source,PRIMARY KEY(player_id,combine_year));

CREATE TABLE prep_stat(player_id INTEGER NOT NULL REFERENCES player,season INTEGER NOT NULL,school TEXT NOT NULL,ppg REAL,rpg REAL,apg REAL,spg REAL,bpg REAL,source_id INTEGER REFERENCES source,PRIMARY KEY(player_id,season,school));

CREATE TABLE euro(player_id INTEGER NOT NULL REFERENCES player,euro_id TEXT NOT NULL,season INTEGER NOT NULL,club TEXT NOT NULL,games INTEGER,minutes REAL,points INTEGER,rebounds INTEGER,assists INTEGER,steals INTEGER,blocks INTEGER,turnovers INTEGER,source_id INTEGER REFERENCES source,match_basis TEXT NOT NULL,PRIMARY KEY(euro_id,season,club));

CREATE TABLE ranking(player_id INTEGER NOT NULL REFERENCES player,class_year INTEGER NOT NULL,provider TEXT NOT NULL,national_rank INTEGER CHECK(national_rank>0),stars INTEGER,rating REAL,high_school TEXT,reported_name TEXT NOT NULL,source_id INTEGER NOT NULL REFERENCES source,priority INTEGER NOT NULL,PRIMARY KEY(player_id,class_year,provider,source_id));

CREATE TABLE college_milestone(player_id INTEGER NOT NULL REFERENCES player,season INTEGER NOT NULL,event TEXT NOT NULL CHECK(event IN ('degree','college_career_ended','eligibility_exhausted')),source_id INTEGER REFERENCES source,PRIMARY KEY(player_id,season,event));

CREATE TABLE portal_move(player_id INTEGER NOT NULL REFERENCES player,season INTEGER NOT NULL,origin TEXT NOT NULL,destination TEXT NOT NULL,source_id INTEGER REFERENCES source,PRIMARY KEY(player_id,season,destination));

CREATE TABLE coverage(season INTEGER PRIMARY KEY,college_complete INTEGER NOT NULL CHECK(college_complete IN (0,1)));

CREATE TABLE guide(topic TEXT PRIMARY KEY, detail TEXT NOT NULL);

CREATE INDEX college_year ON college(season,school);

CREATE INDEX roster_person_year ON college_roster(player_id,season);

CREATE INDEX rankings_provider ON ranking(provider,class_year,national_rank);

CREATE INDEX euro_person_year ON euro(player_id,season);

CREATE INDEX player_name ON player(name);

CREATE VIEW v_rankings AS
WITH observations AS (
 SELECT r.*, s.title AS publication FROM ranking r JOIN source s USING(source_id)
), coverage_by_publication AS (
 SELECT class_year,provider,publication,count(DISTINCT CASE WHEN national_rank BETWEEN 1 AND 100 THEN national_rank END) AS positions,
        count(DISTINCT national_rank) AS ranks, min(priority) AS priority
 FROM observations GROUP BY class_year,provider,publication
), preferred AS (
 SELECT *, row_number() OVER(PARTITION BY class_year,provider ORDER BY CASE WHEN publication='247Sports | editorial national rankings' AND positions>=85 THEN 0 ELSE 1 END,positions DESC,ranks DESC,priority,publication) AS edition
 FROM coverage_by_publication
), ranked AS (
 SELECT o.*,row_number() OVER(PARTITION BY o.player_id,o.class_year,o.provider ORDER BY o.national_rank IS NULL,o.source_id) AS choice
 FROM observations o JOIN preferred f USING(class_year,provider,publication) WHERE f.edition=1
)
SELECT r.player_id,p.name,r.class_year,r.provider,r.national_rank,r.stars,r.rating,r.high_school,r.source_id
FROM ranked r JOIN player p USING(player_id) WHERE choice=1;

CREATE VIEW v_ranking_coverage AS
SELECT class_year,provider,COUNT(*) AS player_records,
 count(national_rank) AS numeric_ranks,count(DISTINCT CASE WHEN national_rank<=100 THEN national_rank END) AS top100_positions_observed,
 sum(CASE WHEN national_rank<=100 THEN 1 ELSE 0 END) AS top100_people,
 sum(CASE WHEN national_rank<=100 AND EXISTS (SELECT 1 FROM college c WHERE c.player_id=r.player_id) THEN 1 ELSE 0 END) AS top100_linked_to_college
FROM v_rankings r GROUP BY class_year,provider;

CREATE VIEW v_height_comparison AS
WITH pairs AS (
 SELECT c.player_id,p.name,c.season AS college_season,c.school,b.combine_year,
 coalesce(r.listed_height_in,c.torvik_height_in) AS college_listed_in,
 CASE WHEN r.listed_height_in IS NOT NULL THEN 'NCAA team roster' ELSE 'Torvik college listing' END AS college_height_source,
 b.without_shoes_in,b.with_shoes_in,
 CASE WHEN r.listed_height_in IS NOT NULL THEN r.source_id ELSE c.source_id END AS college_source_id,b.source_id AS combine_source_id,
 row_number() OVER(PARTITION BY c.player_id,b.combine_year ORDER BY c.season DESC) AS choice
 FROM combine b JOIN college c ON c.player_id=b.player_id AND c.season<=b.combine_year
 JOIN player p ON p.player_id=c.player_id
 LEFT JOIN college_roster r ON (r.player_id,r.season,r.school)=(c.player_id,c.season,c.school)
 WHERE coalesce(r.listed_height_in,c.torvik_height_in) IS NOT NULL
)
SELECT player_id,name,college_season,school,combine_year,college_listed_in,college_height_source,without_shoes_in,with_shoes_in,
 college_listed_in-without_shoes_in AS listed_minus_barefoot_in,college_listed_in-with_shoes_in AS listed_minus_shoes_in,college_source_id,combine_source_id
FROM pairs WHERE choice=1;

CREATE VIEW v_college_transition AS
WITH history AS (
 SELECT c.*,row_number() OVER w AS played_season_number,lead(season) OVER w AS next_played_year,lead(school) OVER w AS next_played_school
 FROM college c WINDOW w AS (PARTITION BY player_id ORDER BY season)
), next_roster AS (
 SELECT player_id,season,min(school) AS school FROM college_roster GROUP BY player_id,season HAVING count(DISTINCT school)=1
), evidence AS (
 SELECT h.*,r.school AS next_roster_school,m.destination AS published_destination,
 coalesce(cv.college_complete,0) AS has_followup,
 EXISTS(SELECT 1 FROM college_milestone a WHERE a.player_id=h.player_id AND a.season<=h.season AND a.event='degree') AS known_degree,
 EXISTS(SELECT 1 FROM college_milestone a WHERE a.player_id=h.player_id AND a.season=h.season AND a.event IN ('eligibility_exhausted','college_career_ended')) AS known_end,
 EXISTS(SELECT 1 FROM draft d WHERE d.player_id=h.player_id AND d.draft_year=h.season) AS drafted,
 EXISTS(SELECT 1 FROM nba n WHERE n.player_id=h.player_id AND n.season=h.season+1) AS played_nba_next,
 EXISTS(SELECT 1 FROM euro e WHERE e.player_id=h.player_id AND e.season=h.season+1) AS played_euro_next
 FROM history h LEFT JOIN next_roster r ON r.player_id=h.player_id AND r.season=h.season+1
 LEFT JOIN portal_move m ON m.player_id=h.player_id AND m.season=h.season
 LEFT JOIN coverage cv ON cv.season=h.season+1
)
SELECT player_id,season,school,class,played_season_number,
 (played_season_number=1 AND class='Fr') AS first_played_freshman_season,
 next_played_year,next_played_school,next_roster_school,published_destination,has_followup,
 known_degree,known_end,drafted,played_nba_next,played_euro_next,
 CASE WHEN next_played_year=season+1 THEN next_played_school ELSE coalesce(next_roster_school,published_destination) END AS next_school,
 CASE WHEN has_followup=0 THEN 'followup_incomplete'
      WHEN next_played_year=season+1 THEN CASE WHEN school=next_played_school THEN 'stayed' ELSE 'transferred' END
      WHEN next_roster_school IS NOT NULL THEN CASE WHEN school=next_roster_school THEN 'stayed' ELSE 'transferred' END
      WHEN published_destination IS NOT NULL THEN 'transferred'
      WHEN drafted OR played_nba_next THEN 'nba_exit'
      WHEN played_euro_next THEN 'euroleague_exit'
      WHEN known_end THEN 'documented_college_end'
      WHEN next_played_year>season+1 THEN 'gap_timing_unknown'
      WHEN class='Sr' OR played_season_number>=4 THEN 'possible_completion_unknown'
      ELSE 'unknown' END AS outcome
FROM evidence;

CREATE VIEW v_transfer_counts AS
WITH members AS (
 SELECT DISTINCT player_id,provider FROM v_rankings WHERE national_rank BETWEEN 1 AND 100
), cohorts AS (
 SELECT t.*, 'All D-I players' AS ranking_group FROM v_college_transition t WHERE has_followup=1
 UNION ALL
 SELECT t.*,m.provider FROM v_college_transition t JOIN members m USING(player_id) WHERE has_followup=1
), risk_sets AS (
 SELECT c.*, 'All playing seasons' AS population FROM cohorts c
 UNION ALL SELECT c.*, 'First freshman season' FROM cohorts c WHERE first_played_freshman_season=1
), counts AS (
 SELECT season,ranking_group,population,count(*) AS entrants,sum(outcome='transferred') AS transfers,sum(outcome='stayed') AS stayed,
 sum(outcome='nba_exit') AS nba_exits,sum(outcome='euroleague_exit') AS euroleague_exits,sum(outcome='documented_college_end') AS documented_ends,
 sum(outcome='gap_timing_unknown') AS unresolved_gaps,sum(outcome='possible_completion_unknown') AS possible_completions,
 sum(outcome='unknown') AS other_unknown,sum(played_season_number>=5) AS fifth_or_later_seasons
 FROM risk_sets GROUP BY season,ranking_group,population
)
SELECT * FROM counts
UNION ALL
SELECT NULL,ranking_group,population,sum(entrants),sum(transfers),sum(stayed),sum(nba_exits),sum(euroleague_exits),sum(documented_ends),sum(unresolved_gaps),sum(possible_completions),sum(other_unknown),sum(fifth_or_later_seasons)
FROM counts GROUP BY ranking_group,population;

CREATE VIEW v_transfer_rates AS
SELECT *, unresolved_gaps+possible_completions+other_unknown AS unresolved,
 round(100.0*transfers/entrants,2) AS observed_transfer_pct,
 round(100.0*(transfers+unresolved_gaps+possible_completions+other_unknown)/entrants,2) AS upper_if_all_unknown_transferred_pct,
 round(100.0*transfers/nullif(entrants-unresolved_gaps-possible_completions-other_unknown,0),2) AS pct_among_resolved,
 round(100.0*transfers/nullif(transfers+stayed,0),2) AS pct_among_known_college_continuers,
 round(1.0*transfers/nullif(entrants-transfers,0),4) AS observed_odds_to_one
FROM v_transfer_counts;

CREATE VIEW v_career_transfers AS
SELECT p.player_id,p.name,min(t.season) AS first_observed_season,max(t.season) AS last_observed_season,count(*) AS seasons_played,
 max(t.first_played_freshman_season) AS observed_freshman_entry,
 max(CASE WHEN t.outcome='transferred' OR (t.next_played_school IS NOT NULL AND t.next_played_school<>t.school) THEN 1 ELSE 0 END) AS ever_observed_d1_transfer,
 max(t.has_followup=0) AS active_at_coverage_end
FROM v_college_transition t JOIN player p USING(player_id) GROUP BY p.player_id;

CREATE VIEW v_player_pathway AS
SELECT p.player_id,p.name,'College' AS level,c.season,c.school AS team,c.games,c.ppg,c.rpg,c.apg,c.spg,c.bpg,c.source_id
FROM college c JOIN player p USING(player_id)
UNION ALL SELECT p.player_id,p.name,'High school',s.season,s.school,NULL,s.ppg,s.rpg,s.apg,s.spg,s.bpg,s.source_id FROM prep_stat s JOIN player p USING(player_id)
UNION ALL SELECT p.player_id,p.name,'EuroLeague',s.season,s.club,s.games,round(1.0*s.points/s.games,3),round(1.0*s.rebounds/s.games,3),round(1.0*s.assists/s.games,3),round(1.0*s.steals/s.games,3),round(1.0*s.blocks/s.games,3),s.source_id FROM euro s JOIN player p USING(player_id)
UNION ALL SELECT p.player_id,p.name,'NBA',s.season,s.reported_team,s.games,round(1.0*s.points/s.games,3),round(1.0*s.rebounds/s.games,3),round(1.0*s.assists/s.games,3),round(1.0*s.steals/s.games,3),round(1.0*s.blocks/s.games,3),s.source_id FROM nba s JOIN player p USING(player_id);

CREATE VIEW v_transfer_after_first_played_season AS
SELECT t.player_id,p.name,t.season,t.school,t.outcome,t.next_played_year,t.next_played_school,t.known_degree,t.drafted,t.played_nba_next,
 CASE WHEN t.outcome='transferred' THEN 1 WHEN t.next_played_school<>t.school THEN 1
      WHEN t.next_played_school=t.school OR t.outcome IN ('nba_exit','euroleague_exit','documented_college_end') THEN 0 END AS changed_school_by_next_played_season
FROM v_college_transition t JOIN player p USING(player_id)
WHERE t.first_played_freshman_season=1;
