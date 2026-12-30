"""Compare the rendered rank crosswalk against independent archive joins."""
from contextlib import closing
import csv
import dev
from qa_review import DashboardCase, show


class ProviderCompare(DashboardCase):
    def test_crosswalk(self):
        p=self.page
        show(p, 'recruiting')
        p.select_option('#provider','247Sports')
        p.select_option('#year','2020')
        p.click('#recruitDetail summary')
        p.wait_for_selector('#classRows tbody tr')
        self.assertTrue(p.is_visible('#peerProvider'))
        p.select_option('#peerProvider','ESPN')
        self.assertIn('9 of 10',p.inner_text('#peerCounts'))
        self.assertIn('8 of 9',p.inner_text('#peerCounts'))
        self.assertIn('Not linked',p.inner_text('#classRows'))
        self.assertFalse(p.evaluate('!!researchData.careers || !!researchData.pro'))
        with closing(dev.readonly(dev.LOCAL)) as db:
            for band,low,high in [('01-10',1,10),('11-25',11,25),('26-50',26,50),('51-100',51,100)]:
                p.select_option('#classBand',band)
                with p.expect_download() as saved:
                    p.click('#classDownload')
                with saved.value.path().open(encoding='utf-8-sig') as stream:
                    rows=list(csv.DictReader(stream))
                expected=db.execute('''SELECT a.player_id,a.national_rank,b.national_rank
                    FROM v_rankings a LEFT JOIN v_rankings b ON a.player_id=b.player_id
                      AND a.class_year=b.class_year AND b.provider='ESPN' AND b.national_rank BETWEEN 1 AND 100
                    WHERE a.provider='247Sports' AND a.class_year=2020 AND a.national_rank BETWEEN ? AND ?
                    ORDER BY a.national_rank,a.player_id''',(low,high)).fetchall()
                actual=[(int(r['Player ID']),int(r['Rank']),int(r['Peer rank']) if r['Peer rank'] else None) for r in rows]
                self.assertEqual(actual,expected)
                self.assertTrue(all(r['Peer provider']=='ESPN' for r in rows))
                for r in rows:
                    self.assertEqual(r['Rank difference'],str(int(r['Peer rank'])-int(r['Rank'])) if r['Peer rank'] else '')
        p.select_option('#provider','ESPN')
        self.assertEqual(p.input_value('#peerProvider'),'')
        self.assertFalse(p.is_visible('#peerCounts'))
        self.assertNotIn('Peer rank',p.inner_text('#classRows'))
        self.assertTrue(p.evaluate('document.documentElement.scrollWidth<=innerWidth'))
