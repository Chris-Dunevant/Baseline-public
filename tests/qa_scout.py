import duckdb
from research import OUT
with duckdb.connect(str(OUT/'lab.duckdb'),read_only=True) as db:
    def n(q): return db.execute(q).fetchone()[0]
    assert n("select count(*) from information_schema.tables where table_name='scouting'")
    assert n('select sum(gp) from scouting')==n('select count(*) from games')
    assert n('select sum(pts) from scouting')==n('select sum(points) from games')
    # Listed teams without a player box appear only in the latest season.
    assert n('''select count(*) from registry where season<(select max(season) from registry)
        or (season,team_id) in (select (season,team_id) from games)''')==n('select count(distinct (season,team_id)) from games')
    assert n('select count(*) from scouting where surge and gp<15')==0
    assert n('select count(*) from scouting where abs(delta_ppg-role_change-rate_change)>0.03')==0
    assert n('select count(*) from scouting where sos not between 0 and 100 or clean_gp>gp')==0
    assert not n('select count(*) from scouting where ast_pct not between 0 and 100 or reb_pct not between 0 and 100 or usage_pct not between 0 and 100')
    assert n('select pts from scouting where athlete_id=5041939 and season=2025')==709
    print(db.execute('select count(*),sum(gp),sum(surge),sum(clean_gp),count(usage_pct),count(delta_ppg) from scouting').fetchone())
    print(db.execute('select count(*),count(conference),count(distinct conference) from registry').fetchone())
