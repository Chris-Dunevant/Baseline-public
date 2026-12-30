CREATE TABLE nba_file(season INTEGER NOT NULL,kind TEXT NOT NULL,url TEXT NOT NULL,digest TEXT NOT NULL CHECK(length(digest)=64),PRIMARY KEY(season,kind));
CREATE TABLE nba_advanced(season INTEGER NOT NULL,nba_id INTEGER NOT NULL REFERENCES nba_identity,off_rating REAL,def_rating REAL,net_rating REAL,pace REAL,poss INTEGER,ast_pct REAL,reb_pct REAL,usage_pct REAL,PRIMARY KEY(season,nba_id));
CREATE TABLE nba_team(season INTEGER NOT NULL,team TEXT NOT NULL,name TEXT NOT NULL,games INTEGER NOT NULL CHECK(games>0),wins INTEGER NOT NULL CHECK(wins BETWEEN 0 AND games),
 points INTEGER,rebounds INTEGER,assists INTEGER,steals INTEGER,blocks INTEGER,turnovers INTEGER,fgm INTEGER,fga INTEGER,three_pm INTEGER,three_pa INTEGER,ftm INTEGER,fta INTEGER,
 off_rating REAL,def_rating REAL,net_rating REAL,pace REAL,poss INTEGER,ast_pct REAL,reb_pct REAL,PRIMARY KEY(season,team));
CREATE TABLE nba_profile(season INTEGER NOT NULL,nba_id INTEGER NOT NULL REFERENCES nba_identity,age REAL,height_in INTEGER,weight_lb INTEGER,country TEXT,tracking_gp INTEGER,drives INTEGER,drive_pts INTEGER,passes INTEGER,potential_ast INTEGER,ast_created INTEGER,touches INTEGER,seconds_per_touch REAL,catch_fga INTEGER,catch_efg REAL,pull_fga INTEGER,pull_efg REAL,PRIMARY KEY(season,nba_id));
CREATE TABLE nba_zone(season INTEGER NOT NULL,nba_id INTEGER NOT NULL REFERENCES nba_identity,team TEXT NOT NULL,zone TEXT NOT NULL,fgm INTEGER NOT NULL,fga INTEGER NOT NULL CHECK(fga>0 AND fgm BETWEEN 0 AND fga),PRIMARY KEY(season,nba_id,team,zone)) WITHOUT ROWID;
CREATE TABLE nba_game(season INTEGER NOT NULL,game_id TEXT NOT NULL,team TEXT NOT NULL,game_date TEXT NOT NULL,opponent TEXT NOT NULL,home INTEGER NOT NULL,points INTEGER NOT NULL,allowed INTEGER NOT NULL,PRIMARY KEY(season,game_id,team)) WITHOUT ROWID;
CREATE TABLE nba_appearance(season INTEGER NOT NULL,game_id TEXT NOT NULL,team TEXT NOT NULL,nba_id INTEGER NOT NULL REFERENCES nba_identity,seconds INTEGER,points INTEGER,rebounds INTEGER,assists INTEGER,steals INTEGER,blocks INTEGER,turnovers INTEGER,fgm INTEGER,fga INTEGER,three_pm INTEGER,three_pa INTEGER,ftm INTEGER,fta INTEGER,plus_minus INTEGER,
 PRIMARY KEY(season,nba_id,game_id),FOREIGN KEY(season,game_id,team) REFERENCES nba_game) WITHOUT ROWID;
CREATE TABLE nba_lineup(season INTEGER NOT NULL,team TEXT NOT NULL,members TEXT NOT NULL,label TEXT NOT NULL,size INTEGER NOT NULL CHECK(size BETWEEN 2 AND 5),games INTEGER,minutes REAL,poss INTEGER,off_rating REAL,def_rating REAL,net_rating REAL,pace REAL,efg_pct REAL,ts_pct REAL,PRIMARY KEY(season,team,members)) WITHOUT ROWID;
CREATE TABLE nba_media(season INTEGER NOT NULL,team TEXT NOT NULL,nba_id INTEGER NOT NULL CHECK(nba_id>=0),path TEXT NOT NULL,source_url TEXT NOT NULL,digest TEXT NOT NULL CHECK(length(digest)=64),PRIMARY KEY(season,team,nba_id));
CREATE VIEW v_nba_players AS
 SELECT n.season,i.nba_id,n.player_id,p.name,n.reported_team team,n.team_count,n.games,n.minutes,n.points,n.rebounds,n.assists,n.steals,n.blocks,n.turnovers,n.fgm,n.fga,n.three_pm,n.three_pa,n.ftm,n.fta,
  1.0*n.points/n.games ppg,1.0*n.rebounds/n.games rpg,1.0*n.assists/n.games apg,n.minutes/n.games mpg,
  100.0*n.fgm/nullif(n.fga,0) fg_pct,100.0*(n.fgm-n.three_pm)/nullif(n.fga-n.three_pa,0) two_pct,100.0*n.three_pm/nullif(n.three_pa,0) three_pct,100.0*n.ftm/nullif(n.fta,0) ft_pct,
  100.0*(n.fgm+0.5*n.three_pm)/nullif(n.fga,0) efg_pct,50.0*n.points/nullif(n.fga+0.44*n.fta,0) ts_pct,
  a.off_rating,a.def_rating,a.net_rating,a.pace,a.poss,a.ast_pct,a.reb_pct,a.usage_pct,b.age,b.height_in,b.weight_lb,b.country,c.wingspan_in,c.standing_reach_in,
  b.tracking_gp,b.drives,b.drive_pts,b.passes,b.potential_ast,b.ast_created,b.touches,b.seconds_per_touch,b.catch_fga,b.catch_efg,b.pull_fga,b.pull_efg,
  m.path photo,l.path logo
 FROM nba n JOIN player p USING(player_id) JOIN nba_identity i USING(player_id)
 LEFT JOIN nba_advanced a ON a.nba_id=i.nba_id AND a.season=n.season
 LEFT JOIN nba_profile b ON b.nba_id=i.nba_id AND b.season=n.season
 LEFT JOIN combine c ON c.player_id=n.player_id AND c.combine_year=(SELECT max(c2.combine_year) FROM combine c2 WHERE c2.player_id=n.player_id AND c2.combine_year<n.season)
 LEFT JOIN nba_media m ON m.season=n.season AND m.team=n.reported_team AND m.nba_id=i.nba_id
 LEFT JOIN nba_media l ON l.season=n.season AND l.team=n.reported_team AND l.nba_id=0;
CREATE VIEW v_nba_teams AS SELECT t.*,100.0*wins/games win_pct,1.0*points/games ppg,1.0*rebounds/games rpg,1.0*assists/games apg,
 100.0*fgm/nullif(fga,0) fg_pct,100.0*(fgm-three_pm)/nullif(fga-three_pa,0) two_pct,100.0*three_pm/nullif(three_pa,0) three_pct,100.0*ftm/nullif(fta,0) ft_pct,
 100.0*(fgm+0.5*three_pm)/nullif(fga,0) efg_pct,50.0*points/nullif(fga+0.44*fta,0) ts_pct,l.path logo
 FROM nba_team t LEFT JOIN nba_media l ON l.season=t.season AND l.team=t.team AND l.nba_id=0;
CREATE VIEW v_nba_logs AS SELECT a.*,g.game_date,g.opponent,g.home,g.points team_points,g.allowed FROM nba_appearance a JOIN nba_game g USING(season,game_id,team);
