-- Reviewed December 29, 2026. Each number below joined two people. Rows move whole; no statistic changes.
-- A number stays with whoever played more games. espn is hoopR's athlete number for the seasons that move.
CREATE TEMP TABLE correction(old_id INTEGER,new_id INTEGER,first_season INTEGER,last_season INTEGER,espn INTEGER,name TEXT,note TEXT);
INSERT INTO correction VALUES
 (66063,48780,2022,2022,4897771,'A.J. Lawson',
  'The Texas Southern season belongs to the North Texas and McNeese player. The South Carolina player entered the 2021 NBA draft. Sources: https://www.sports-reference.com/cbb/players/aj-lawson-1.html https://www.sports-reference.com/cbb/players/aj-lawson-12.html https://www.nba.com/draft/2021/prospects/a-j-lawson'),
 (72134,75808,2020,2020,4597906,'Jordan Johnson',
  'The Mississippi Valley State player appeared on 31 dates in 2021-24 when this player appeared for Denver or New Orleans (hoopR player boxes). Sources: https://www.sports-reference.com/cbb/players/jordan-johnson-4.html https://www.sports-reference.com/cbb/players/jordan-johnson-5.html'),
 (37020,10005426,2018,2018,3130568,'Andre Walker',
  'The Loyola Maryland player appeared on 16 dates in 2014-17 when this player appeared for Hofstra (hoopR player boxes). Sources: https://www.sports-reference.com/cbb/players/andre-walker-2.html https://www.sports-reference.com/cbb/players/andre-walker-3.html'),
 (49716,10005427,2008,2008,37647,'Andrew Jackson',
  'Mississippi Valley State player from Dallas, Texas; the Winston-Salem State player is from Wilmington, N.C. Sources: https://www.sports-reference.com/cbb/players/andrew-jackson-3.html https://www.sports-reference.com/cbb/players/andrew-jackson-1.html https://www.espn.com/mens-college-basketball/player/bio/_/id/37647 https://www.espn.com/mens-college-basketball/player/bio/_/id/46846'),
 (66268,10005428,2023,2023,5107367,'Blake Harris',
  'Furman player from Greenville, S.C.; the NC State and North Carolina A&T player is from Chapel Hill, N.C. Sources: https://www.sports-reference.com/cbb/players/blake-harris-2.html https://www.sports-reference.com/cbb/players/blake-harris-1.html https://www.espn.com/mens-college-basketball/player/bio/_/id/5107367 https://www.espn.com/mens-college-basketball/player/bio/_/id/4278106'),
 (34620,10005429,2015,2015,3137157,'Brandon Thompson',
  'Citadel freshman from Gaithersburg, Md.; the Arizona State and LIU player is from San Antonio, Texas. Sources: https://www.sports-reference.com/cbb/players/brandon-thompson-2.html https://www.sports-reference.com/cbb/players/brandon-thompson-1.html https://www.espn.com/mens-college-basketball/player/bio/_/id/3137157 https://www.espn.com/mens-college-basketball/player/bio/_/id/45859'),
 (15883,10005430,2014,2015,66781,'C.J. Washington',
  'UAB player from Augusta, Ga.; the Oklahoma player, a senior in 2011-12, is from Stringtown, Okla. Sources: https://www.sports-reference.com/cbb/players/cj-washington-2.html https://www.sports-reference.com/cbb/players/cj-washington-1.html https://www.espn.com/mens-college-basketball/player/bio/_/id/66781 https://www.espn.com/mens-college-basketball/player/bio/_/id/51484'),
 (42069,10005431,2015,2015,3138566,'CJ Davis',
  'UT Martin player from Scottsdale, Ariz., later at Colorado Mesa; the Columbia player is from Far Rockaway, N.Y. Sources: https://www.sports-reference.com/cbb/players/cj-davis-2.html https://www.sports-reference.com/cbb/players/cj-davis-1.html https://www.espn.com/mens-college-basketball/player/bio/_/id/3138566 https://www.espn.com/mens-college-basketball/player/bio/_/id/3948605'),
 (16925,10005432,2016,2016,3913222,'Chris Crawford',
  'Oral Roberts player from Tulsa, Okla.; the Memphis player finished four seasons in 2013-14. Sources: https://www.sports-reference.com/cbb/players/chris-crawford-4.html https://www.sports-reference.com/cbb/players/chris-crawford-3.html https://www.espn.com/mens-college-basketball/player/bio/_/id/3913222 https://www.espn.com/mens-college-basketball/player/bio/_/id/51258'),
 (31475,10005433,2010,2010,42804,'Cody Larson',
  'Weber State guard from Ogden, Utah; the Florida and South Dakota State forward is from Sioux Falls, S.D. Sources: https://www.sports-reference.com/cbb/players/cody-larson-2.html https://www.sports-reference.com/cbb/players/cody-larson-1.html https://www.espn.com/mens-college-basketball/player/bio/_/id/42804 https://www.espn.com/mens-college-basketball/player/bio/_/id/51333'),
 (67572,10005434,2020,2021,4397015,'Elijah Elliott',
  'Kansas and Stephen F. Austin player from Southlake, Texas; the Mount St. Mary''s to New Mexico State player is from Houston, Texas. Sources: https://www.sports-reference.com/cbb/players/elijah-elliott-1.html https://www.sports-reference.com/cbb/players/elijah-elliott-2.html https://www.espn.com/mens-college-basketball/player/bio/_/id/4397015 https://www.espn.com/mens-college-basketball/player/bio/_/id/4897978'),
 (18997,10005435,2011,2012,51138,'Jarvis Williams',
  'Green Bay player from Milwaukee, Wis., a senior in 2011-12; the Murray State player is from Macon, Ga. Sources: https://www.sports-reference.com/cbb/players/jarvis-williams-2.html https://www.sports-reference.com/cbb/players/jarvis-williams-3.html https://www.espn.com/mens-college-basketball/player/bio/_/id/51138 https://www.espn.com/mens-college-basketball/player/bio/_/id/66904'),
 (104,10005436,2008,2008,34719,'Kevin White',
  'Jackson State player from Gary, Ind.; the Maryland Eastern Shore player is from Brooklyn, N.Y. Sources: https://www.sports-reference.com/cbb/players/kevin-white-1.html https://www.sports-reference.com/cbb/players/kevin-white-4.html https://www.espn.com/mens-college-basketball/player/bio/_/id/34719 https://www.espn.com/mens-college-basketball/player/bio/_/id/46537'),
 (12422,10005437,2010,2010,46965,'Malik Thomas',
  'Memphis player from Forestville, Md.; the Boston University and Norfolk State player is from Harlem, N.Y. Sources: https://www.sports-reference.com/cbb/players/malik-thomas-3.html https://www.sports-reference.com/cbb/players/malik-thomas-1.html https://www.espn.com/mens-college-basketball/player/bio/_/id/46965 https://www.espn.com/mens-college-basketball/player/bio/_/id/51096'),
 (22505,10005438,2012,2012,61008,'Patrick Johnson',
  'NC State player from Raleigh, N.C.; the Texas Southern player is from New Orleans, La. Sources: https://www.sports-reference.com/cbb/players/patrick-johnson-3.html https://www.sports-reference.com/cbb/players/patrick-johnson-2.html https://www.espn.com/mens-college-basketball/player/bio/_/id/61008 https://www.espn.com/mens-college-basketball/player/bio/_/id/46776'),
 (38006,10005439,2015,2015,3151457,'Tommy Williams',
  'East Tennessee State player from Augusta, Ga.; the Delaware player, a senior in 2013-14, is from Hamden, Conn. Sources: https://www.sports-reference.com/cbb/players/tommy-williams-2.html https://www.sports-reference.com/cbb/players/tommy-williams-1.html https://www.espn.com/mens-college-basketball/player/bio/_/id/3151457 https://www.espn.com/mens-college-basketball/player/bio/_/id/57265'),
 (2615,10005440,2008,2008,40651,'Tony Johnson',
  'Southeastern Louisiana player in 2007-08, when the Lafayette player was still at Folsom High School. Sources: https://www.sports-reference.com/cbb/players/tony-johnson-2.html https://www.sports-reference.com/cbb/players/tony-johnson-4.html https://goleopards.com/sports/mens-basketball/roster/tony-johnson/658');
INSERT INTO player SELECT new_id,name FROM correction WHERE new_id>=10005426;
UPDATE college SET player_id=new_id FROM correction WHERE player_id=old_id AND season BETWEEN first_season AND last_season;
UPDATE college_roster SET player_id=new_id FROM correction WHERE player_id=old_id AND season BETWEEN first_season AND last_season;
UPDATE box_season SET player_id=new_id FROM correction WHERE player_id=old_id AND season BETWEEN first_season AND last_season;
INSERT INTO identity_review(provider,external_id,player_id,verdict,note)
 SELECT 'hoopR',espn,old_id,'rejected','Player '||new_id||' instead. '||note FROM correction;
DROP TABLE temp.correction;
-- The NBA's A.J. Lawson is the South Carolina player, not the North Texas one.
UPDATE nba_identity SET player_id=66063 WHERE nba_id=1630639 AND player_id=48780;
UPDATE nba SET player_id=66063 WHERE player_id=48780;
UPDATE combine SET player_id=66063 WHERE player_id=48780;
INSERT INTO identity_review(provider,external_id,player_id,verdict,note) VALUES
 ('NBA','1630639',66063,'confirmed','NBA.com lists South Carolina, junior, 179 lb, and an invitation to the 2021 combine. Source: https://www.nba.com/draft/2021/prospects/a-j-lawson'),
 ('NBA','1630639',48780,'rejected','Played for Texas Southern in 2021-22, after this NBA player had left college. Source: https://www.sports-reference.com/cbb/players/aj-lawson-1.html');
