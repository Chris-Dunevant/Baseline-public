"""Build the offline research bundle from one SQLite read transaction."""
import csv
import json
import tempfile
from contextlib import closing
from datetime import datetime, timezone
import duckdb
import dev
import pipeline
import nba_bundle
import current
import conference_media
import college_scores
import team_home

OUT = dev.LOCAL.parent / 'research'
QUERIES = {
    'players': (dev.ROOT/'sql/research_lines.sql').read_text(encoding='utf8'),
    'recruiting': 'SELECT * FROM v_recruit_results ORDER BY class_year DESC,provider,band',
    'moves': 'SELECT * FROM v_move_comparison ORDER BY season DESC',
    'pairs': 'SELECT * FROM v_move_pairs ORDER BY player_id,season',
    'rates': 'SELECT * FROM v_transfer_rates ORDER BY season,population,ranking_group',
    'nba_rates': 'SELECT * FROM v_nba_rates ORDER BY player_id,season',
    'shooting': 'SELECT * FROM v_shooting ORDER BY player_id,season,level',
    'college_history': 'SELECT * FROM archive_college ORDER BY season,external_id,team',
    'impact': 'SELECT * FROM archive_impact ORDER BY season,external_id',
    'sources': 'SELECT * FROM source ORDER BY source_id',
    'reconciliation': 'SELECT * FROM v_reconcile ORDER BY season,player_id',
}


def check_same_day(lab):
    """Stop when a player has games for two schools on one date. Returns ESPN numbers that do."""
    rows = lab.execute((dev.ROOT/'sql/same_day.sql').read_text(encoding='utf8')).fetchall()
    wrong = [f'{pid} {name} ({days} dates)' for kind,pid,name,days in rows if kind=='player']
    if wrong:
        raise ValueError('Players with two schools on one date; split them in a reviewed migration: '+', '.join(wrong))
    return [row[1:] for row in rows]


def build(folder):
    data = {}
    stamp = datetime.now(timezone.utc).isoformat(timespec='seconds')
    provisional=current.PINS.exists() and (current.RAW/'mbb-player_box.parquet').exists()
    cutoffs=current.build() if provisional else {}
    with closing(dev.readonly(current.DB if provisional else dev.LOCAL)) as db, \
            closing(dev.readonly(dev.LOCAL)) as archive, duckdb.connect(str(folder/'lab.duckdb')) as lab:
        db.execute('BEGIN')
        # The archive supplies transfers and recruiting, so both must carry the same corrections.
        if pipeline.pending(db) or pipeline.pending(archive):
            raise ValueError('Migrate first')
        dev.check(db)
        queries = QUERIES.copy()
        if db.execute('SELECT 1 FROM nba_team LIMIT 1').fetchone():
            queries.update(nba_bundle.QUERIES)
            data['nba'] = nba_bundle.build(db,folder)
        historical=db.execute("SELECT 1 FROM sqlite_master WHERE name='college_standings'").fetchone()
        if historical:
            for table in ('college_standings','college_results','college_leaders','early_college','historical_schools','historical_nba_ids','historical_stints','historical_score_review','history_inputs'):
                queries[table]='SELECT * FROM '+table
        data['conferenceLogos'] = conference_media.logos(folder)
        if db.execute('SELECT 1 FROM college_logo LIMIT 1').fetchone():
            queries['college_logos'] = 'SELECT * FROM v_college_logos ORDER BY season,team_id'
            queries['college_media'] = 'SELECT * FROM v_college_media ORDER BY player_id,season'
            data['collegeIds'] = dict(db.execute('SELECT school,team_id FROM college_identity WHERE school IS NOT NULL'))
            art = nba_bundle.copy_art(db,folder,'college_logo')
            data['collegeLogos'] = [(y,t,art[p]) for y,t,p in db.execute('SELECT season,team_id,path FROM college_logo')]
        for name, sql in queries.items():
            # A partial season must not advance follow-up or transfer windows.
            source = archive if name in ('moves','pairs','recruiting','rates','reconciliation') else db
            cur = source.execute(sql)
            rows = cur.fetchall()
            header = [col[0] for col in cur.description]
            if not rows:
                raise ValueError('No rows: '+name+'; load history first')
            if name == 'players' and provisional:
                renamed = dict(db.execute('SELECT player_id,name FROM current_name'))
                rows = [(row[0],renamed[row[0]],*row[2:]) if row[0] in renamed and row[2]==current.SEASON else row for row in rows]
            if name == 'nba_gaps':
                data['nbaGaps'] = [dict(zip(header,row)) for row in rows if row[0]=='player']
                previous = OUT / 'nba_gaps.csv'
                added = None
                if previous.exists():
                    with previous.open(encoding='utf8', newline='') as prior:
                        added = nba_bundle.new_gaps(list(csv.DictReader(prior)), data['nbaGaps'])
                print('New NBA player gaps:', 'establishing ID baseline' if added is None else len(added))
                (folder/'new_nba_gaps.json').write_text(json.dumps(added, indent=2), encoding='utf8')
            if name in ('players','moves','recruiting'):
                data[name] = [header,rows]
            file = folder/(name+'.csv')
            with file.open('w',newline='',encoding='utf8') as f:
                writer = csv.writer(f)
                writer.writerow(header)
                writer.writerows(rows)
            # Keep external identifiers, labels and recruiting bands as strings.
            types = {h: 'VARCHAR' for h in header if h in ('external_id','band','class','team','name','origin','destination','members','game_id','country','url','path','digest','ref','code','slug','team1','team2')}
            options = ',types=?' if types else ''
            params = [str(file), types] if types else [str(file)]
            lab.execute(f'CREATE TABLE {name} AS SELECT * FROM read_csv(?,header=true,sample_size=-1{options})', params)
            dest = folder/(name+'.parquet')
            lab.execute(f'COPY {name} TO ? (FORMAT PARQUET, COMPRESSION ZSTD)', [str(dest)])
            if lab.execute('SELECT count(*) FROM read_parquet(?)',[str(dest)]).fetchone()[0] != len(rows):
                raise ValueError(name)
            print(name,len(rows))
        import history
        inputs = db.execute('SELECT season,digest,appearances FROM box_file ORDER BY season').fetchall()
        if inputs:
            paths = [str(history.cached(f'box{year}.parquet',history.BOX.format(year),digest)) for year,digest,_ in inputs]
            teams = json.loads((dev.ROOT/'teams.json').read_text())
            team_url = history.BOX.replace('player_box','team_box')
            files = [str(history.cached(f'team{y}.parquet',team_url.format(y),teams[str(y)])) for y,_,_ in inputs]
            if provisional:
                paths.append(str(current.RAW/'final-player_box.parquet'))
                files.append(str(current.RAW/'final-team_box.parquet'))
            lab.execute('CREATE TABLE team_boxes AS SELECT season,game_id,game_date,season_type,team_id,team_score,opponent_team_id,field_goals_attempted,field_goals_made,free_throws_attempted,total_turnovers,offensive_rebounds,total_rebounds FROM read_parquet(?,union_by_name=true)',[files])
            lab.execute('CREATE UNIQUE INDEX side ON team_boxes(season,game_id,team_id)')
            lab.execute('CREATE TEMP TABLE raw_players AS SELECT season,athlete_id,team_location,game_id,points,minutes,did_not_play FROM read_parquet(?,union_by_name=true) WHERE minutes=0',[paths])
            lab.execute('''CREATE TABLE games AS SELECT season,game_id,game_date,season_type,athlete_id,athlete_display_name,
                team_id,opponent_team_id,athlete_jersey,athlete_position_abbreviation,
                team_location,team_display_name,opponent_team_display_name,home_away,starter,minutes,points,
                field_goals_made,field_goals_attempted,three_point_field_goals_made,three_point_field_goals_attempted,
                free_throws_made,free_throws_attempted,rebounds,assists,steals,blocks,turnovers
                FROM read_parquet(?,union_by_name=true) WHERE minutes>0 AND athlete_id IS NOT NULL''',[paths])
            # The latest season's player rows, including appearances ESPN shows as 0 minutes.
            lab.execute('''CREATE TABLE appearances AS SELECT season,game_id,game_date,team_id,athlete_id,athlete_display_name,
                minutes,points,rebounds,assists,steals,blocks,did_not_play FROM read_parquet(?) WHERE athlete_id IS NOT NULL''',[paths[-1]])
            if provisional:
                n=lab.execute('SELECT count(*) FROM read_parquet(?) WHERE minutes>0 AND athlete_id IS NOT NULL',[paths[-1]]).fetchone()[0]
                inputs.append((current.SEASON,None,n))
            if lab.execute('SELECT season,count(*) FROM games GROUP BY season ORDER BY season').fetchall() != [(y,n) for y,_,n in inputs]:
                raise ValueError('Game count mismatch')
            if 'college_media' in queries:
                print('ESPN numbers with two schools on one date:', check_same_day(lab))
            print('games',sum(n for _,_,n in inputs))
            lab.execute('CREATE TEMP TABLE links(player_id BIGINT, season INTEGER, athlete BIGINT, team VARCHAR)')
            expected = lab.execute('SELECT count(*) FROM reconciliation').fetchone()[0]
            with (folder/'links.csv').open('w',newline='',encoding='utf8') as f:
                csv.writer(f).writerows(db.execute('SELECT player_id,season,athlete,team FROM box_season WHERE player_id IS NOT NULL'))
            lab.execute('COPY links FROM ? (FORMAT CSV, HEADER FALSE)',[str(folder/'links.csv')])
            lab.execute((dev.ROOT/'sql/reliability.sql').read_text(encoding='utf8'))
            if lab.execute('SELECT count(*),count(distinct (player_id,season)) FROM reliability').fetchone() != (expected,expected):
                raise ValueError('Duplicate or missing player seasons')
            manifest = json.loads((dev.ROOT/'context.json').read_text())
            for kind,stem,cols in [('schedules','mbb_schedule','game_id,conference_competition,neutral_site,notes_headline'),('standings','standings','team_id,group_name,team_location,team_display_name')]:
                url = history.BOX.replace('player_box/parquet/player_box',f'{kind}/parquet/{stem}')
                paths = [str(history.cached(f'{kind}{y}.parquet',url.format(y),manifest[f'{kind}{y}.parquet'])) for y,_,_ in inputs if not provisional or y!=current.SEASON]
                if provisional:
                    paths.append(str(current.RAW/f'mbb-{stem}.parquet'))
                lab.execute(f'CREATE TABLE {kind} AS SELECT DISTINCT season,{cols} FROM read_parquet(?,union_by_name=true)',[paths])
                if kind=='schedules' and provisional:
                    current.add_headlines(lab)
                if kind=='standings':
                    lab.execute('''CREATE TABLE published_records AS SELECT team_id,
                        max(display_value) FILTER(stat_type='total') record,max(display_value) FILTER(stat_type='vsconf') conference_record
                        FROM read_parquet(?) GROUP BY team_id''',[paths[-1]])
            lab.execute((dev.ROOT/'sql/scout.sql').read_text(encoding='utf8'))
            if lab.execute('SELECT sum(gp) FROM scouting').fetchone()[0] != sum(n for _,_,n in inputs):
                raise ValueError('Scouting grain mismatch')
            data['home']=team_home.build(lab,folder)
            if provisional and 'nba' in data:
                nba_bundle.add_box_fields(lab,folder,current.SEASON)
            if historical:
                import college_archive
                data['archive']=college_archive.publish(lab,folder,data['home']['year'])
            (folder/'programs.json').write_text(json.dumps([i for i,_ in data['home']['schools']]))
            data['coverage'] = lab.execute('SELECT * FROM coverage_monitor ORDER BY season DESC').fetchall()
            scout = lab.execute('''SELECT name,school,conference,season,gp,round(ppg,2) AS ppg,round(mpg,1) AS mpg,round(ts_pct,1) AS ts_pct,round(usage_pct,1) AS usage_pct,round(sos,1) AS sos,round(volatility,1) AS volatility,round(pts100,1) AS pts100,round(form_change,1) AS form_change,surge,round(role_change,2) AS role_change,round(rate_change,2) AS rate_change,clean_gp,round(last5,1) AS last5,round(prior10,1) AS prior10,round(rpg,1) AS rpg,round(apg,1) AS apg,athlete_id,team_id FROM scouting WHERE gp>=10 OR (season=? AND conference IS NOT NULL) ORDER BY season DESC,ppg DESC,athlete_id,team_id''',[current.SEASON if provisional else None])
            data['scoutColumns'] = [c[0] for c in scout.description]
            if data['scoutColumns'] != 'name school conference season gp ppg mpg ts_pct usage_pct sos volatility pts100 form_change surge role_change rate_change clean_gp last5 prior10 rpg apg athlete_id team_id'.split():
                raise ValueError('Unexpected scouting schema; review table and CSV order')
            data['scout'] = scout.fetchall()
            year = data['home']['year']
            if provisional and year != current.SEASON:
                raise ValueError('Overlay season does not match the team registry')
            data['release'] = dict(schema=1, built=stamp, year=year,
                active=year if provisional else None,
                completed=archive.execute('SELECT max(season) FROM college').fetchone()[0],
                transferOrigin=lab.sql('SELECT max(season) FROM moves').fetchall()[0][0],
                collegeThrough=str(lab.sql('SELECT max(game_date) FROM team_boxes').fetchall()[0][0]),
                nbaThrough=str(lab.sql('SELECT max(game_date) FROM nba_game').fetchall()[0][0]),
                ratingsThrough=cutoffs.get('ratingsThrough'),
                contextThrough=cutoffs.get('contextThrough'),
                roundedDay=cutoffs.get('roundedDay'))
            data['home']['ranges'] = lab.execute((dev.ROOT/'sql/margin_range.sql').read_text(encoding='utf8'),
                                                 {'completed':data['release']['completed']}).fetchall()
            if [r[:2] for r in data['home']['ranges']] != [('college',10),('college',21),('nba',10)]:
                raise ValueError('Unexpected margin ranges')
            import dashboard_data
            data['scoutColumns'].extend(dashboard_data.SCOUT_FIELDS)
            data['scout']=list(dashboard_data.extend_scout(data['scout'],dashboard_data.scout_extras(lab)))
            data['directory'] = dashboard_data.search_directory(lab,data['players'][1])
            data['careerIds'] = dashboard_data.career_ids(lab,data['players'][1])
            data['recruitMembers'] = dashboard_data.recruit_members(archive,dev.ROOT,data['recruiting'][1])
            if provisional:
                data['release']['collegeScores']=college_scores.write(lab,folder,data['release'])
            dashboard_data.split(data, folder, archive)
            for table in ('coverage_monitor','game_gaps','reliability','registry','scouting','splits','team_context'):
                lab.execute(f'COPY {table} TO ? (FORMAT CSV, HEADER TRUE)',[str(folder/(table+'.csv'))])
                lab.execute(f'COPY {table} TO ? (FORMAT PARQUET)',[str(folder/(table+'.parquet'))])
            (folder/'links.csv').unlink()
        latest = data['moves'][1][0]
        summary = f'''# Pathways research | {stamp}

Origin season ending {latest[0]}: {latest[1]} movers played at least ten games in both seasons with known PPG. Average change: {latest[3]:+.3f} PPG. For {latest[2]} matched movers, change relative to stayers: {latest[4]:+.3f} PPG. Descriptive only; same origin season, class, five-point scoring band and ten-game band, not minutes or opponent strength.

Recruiting: top-100 preferred lists only. Five draft years after class, NBA seasons ending two through six years after class. Missing links count as no observed result. Compare common years and inspect small denominators.

Shooting discrepancies: {db.execute('SELECT count(*) FROM v_shooting WHERE scoring_discrepancy=1').fetchone()[0]} records differ by more than one point. Use shot totals for TS, original averages for PPG. See sources.csv and queries.json for provenance.
'''
        (folder/'report.md').write_text(summary,encoding='utf8')
        (folder/'queries.json').write_text(json.dumps(queries,indent=2),encoding='utf8')
        template = dashboard_data.template(dev.ROOT)
        payload = json.dumps(data,ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c')
        (folder/'index.html').write_text(template.replace('@STAMP@',stamp).replace('@DATA@',payload),encoding='utf8')
        from publish_nba import record_assets
        record_assets(folder,data['release']['built'])


if __name__ == '__main__':
    OUT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        folder = OUT / tmp
        build(folder)
        for file in sorted(folder.iterdir(),key=lambda f:f.name=='index.html'):
            file.replace(OUT/file.name)
    print(OUT/'index.html')
