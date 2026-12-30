"""Run with the analytics Python after collection; all decisions are rolled back."""
import boxes
import dev
import pipeline

with pipeline.writer(dev.LOCAL) as db:
    assert db.execute('SELECT sum(appearances) FROM box_file').fetchone() == db.execute('SELECT sum(games) FROM box_season').fetchone()
    assert db.execute('SELECT count(*) FROM v_reconcile').fetchone() == db.execute('SELECT count(*) FROM college').fetchone()
    athlete, pid = db.execute("SELECT athlete,player_id FROM v_box_candidates WHERE status='corroborated' AND athlete NOT IN (SELECT CAST(external_id AS INTEGER) FROM identity_review WHERE provider='hoopR') LIMIT 1").fetchone()
    for decision in ('confirmed','rejected'):
        db.execute('SAVEPOINT test')
        boxes.review(db,athlete,pid,decision,'temporary fixture')
        assert db.execute('SELECT status FROM v_box_candidates WHERE athlete=? AND player_id=?',(athlete,pid)).fetchone()==(decision,)
        db.execute('ROLLBACK TO test')
    db.rollback()
print('Aggregate, grain and review checks passed')
