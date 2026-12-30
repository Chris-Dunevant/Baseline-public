import duckdb
from research import OUT

with duckdb.connect(str(OUT/'lab.duckdb'),read_only=True) as db:
    def scalar(sql):
        return db.execute(sql).fetchone()[0]
    assert scalar("SELECT count(*) FROM information_schema.tables WHERE table_name='reliability'") == 1
    assert scalar('SELECT count(*) FROM reliability') == scalar('SELECT count(*) FROM reconciliation')
    assert scalar('SELECT count(distinct (player_id,season)) FROM reliability') == scalar('SELECT count(*) FROM reliability')
    assert not scalar('SELECT count(*) FROM reliability WHERE confidence IS NULL OR (flagged AND confidence NOT IN (\'conflicting\',\'incomplete\'))')
    assert scalar('SELECT sum(appearances) FROM coverage_monitor') == scalar('SELECT count(*) FROM games')
    assert scalar('SELECT count(*) FROM coverage_monitor') == scalar('SELECT count(distinct season) FROM games')
    assert not scalar('SELECT count(*) FROM reliability WHERE linked_games IS DISTINCT FROM box_games OR linked_points IS DISTINCT FROM box_points')
    assert scalar('SELECT linked_points FROM reliability WHERE player_id=127998 AND season=2025')==709
    assert not scalar("SELECT count(*) FROM reliability WHERE population_fit='PPG fits box denominator' AND (linked_games=games OR abs(ppg*linked_games-linked_points)>=0.1)")
    print('Reliability, coverage and population checks passed')
