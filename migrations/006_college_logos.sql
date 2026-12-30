CREATE TABLE college_identity(team_id INTEGER PRIMARY KEY CHECK(team_id>0),school TEXT UNIQUE,labels TEXT NOT NULL);
CREATE TABLE college_logo(season INTEGER NOT NULL,team_id INTEGER NOT NULL REFERENCES college_identity,
 source_label TEXT NOT NULL,source_url TEXT NOT NULL,year_url TEXT NOT NULL,path TEXT NOT NULL,digest TEXT NOT NULL CHECK(length(digest)=64),
 PRIMARY KEY(season,team_id)) WITHOUT ROWID;
CREATE VIEW v_college_media AS SELECT c.player_id,c.season,c.school,i.team_id,m.path logo,m.source_url
 FROM college c LEFT JOIN college_identity i USING(school) LEFT JOIN college_logo m USING(season,team_id);
CREATE VIEW v_college_logos AS SELECT l.season,l.team_id,i.school,i.labels,l.source_label,l.source_url,l.year_url,l.path,l.digest
 FROM college_logo l JOIN college_identity i USING(team_id);
