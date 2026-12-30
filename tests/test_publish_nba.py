import unittest
from pathlib import Path
from tempfile import TemporaryDirectory


class StaticFiles(unittest.TestCase):
    def test_failed_route_rolls_back_new_and_changed_files(self):
        from unittest.mock import patch
        import publish_nba as web
        with TemporaryDirectory() as temp:
            root=Path(temp)
            site=root/'site';site.mkdir()
            candidate=root/'build';candidate.mkdir()
            (candidate/'release.json').write_text('{"active":null}')
            original={'index.html':b'previous','program-150.js':b'old program'}
            for name,body in original.items():
                (site/name).write_bytes(body)
            for name in [*original,'bundle-directory.js']:
                (candidate/name).write_bytes(b'candidate')
            def failed_route():
                self.assertEqual((site/'index.html').read_bytes(),b'candidate')
                self.assertTrue((site/'bundle-directory.js').is_file())
                raise RuntimeError('broken route')
            with patch.object(web,'SITE',site),patch.object(web,'OUT',candidate),patch.object(web.dev,'LOCAL',root/'dev.sqlite'),\
                    patch.object(web,'release_files',return_value=web.files(candidate)),\
                    patch.object(web,'build_opener') as opener:
                opener.return_value.open.side_effect=lambda url,timeout: (site/url.split('/')[-1]).open('rb')
                with self.assertRaisesRegex(RuntimeError,'broken route'):
                    web.publish(check_routes=failed_route)
            self.assertEqual({p.name:p.read_bytes() for p in site.iterdir()},original)

    def test_mixed_release(self):
        import publish_nba as web
        with TemporaryDirectory() as temp:
            root=Path(temp)
            for name in ('index.html','bundle-directory.js','private.csv'):
                (root/name).write_bytes(b'candidate')
            self.assertIn('bundle-directory.js',[p.name for p in web.files(root)])
            web.record_assets(root,'build-a')
            self.assertNotIn('private.csv',(root/'asset-checks.json').read_text())
            web.verify_assets(root,'build-a',web.files(root))
            with self.assertRaises(ValueError):
                web.verify_assets(root,'build-b',web.files(root))
            (root/'bundle-directory.js').write_bytes(b'olderfile')
            with self.assertRaisesRegex(ValueError,'bundle-directory.js'):
                web.verify_assets(root,'build-a',web.files(root))

    def test_preflight_is_read_only(self):
        import publish_nba as web
        with TemporaryDirectory() as temp:
            root=Path(temp)
            candidate=root/'new'
            old=root/'old'
            candidate.mkdir();old.mkdir()
            for name in ['index.html','program-150.js','program-999.js']:
                (candidate/name).write_bytes(b'new')
            (old/'index.html').write_bytes(b'old')
            (old/'program-1.js').write_bytes(b'old')
            (old/'private.csv').touch()
            required={'index.html','program-150.js'}
            report=web.preflight(candidate,old,required)
            self.assertEqual(report['new'],['program-150.js'])
            self.assertEqual(report['changed'],['index.html'])
            self.assertEqual(report['stale'],['program-1.js'])
            self.assertEqual(report['unexpected'],['private.csv'])
            self.assertEqual(report['excluded'],['program-999.js'])
            self.assertEqual((old/'index.html').read_bytes(),b'old')
            self.assertFalse((old/'program-150.js').exists())
            with self.assertRaises(ValueError):
                web.preflight(candidate,old,required|{'bundle-pro.js'})
    def test_only_dashboard_assets(self):
        from publish_nba import files
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            for name in ['index.html','lab.duckdb','nba_file.csv','players.csv','dev.sqlite','art-1234.webp','nba-2026.js','report.md','nba-x.js']:
                (folder/name).touch()
            for name in ('program-153.js','program-x.js','program-153.json','bundle-careers.js','bundle-pro.js','bundle-recruits.js','bundle-scout-2026.js','bundle-other.js','bundle-careers.bin','bundle-gaps.js','bundle-logos.js','bundle-pro.bin','nba-2026.bin','bundle-scout-2026.bin','other.bin'):
                (folder/name).touch()
            self.assertEqual({f.name for f in files(folder)}, {'index.html','nba-2026.js','program-153.js','bundle-careers.js','bundle-pro.js','bundle-recruits.js','bundle-scout-2026.js','bundle-careers.bin','bundle-gaps.js','bundle-logos.js','bundle-pro.bin','nba-2026.bin'})
            self.assertEqual(files(folder)[-1].name,'index.html')

    def test_release_not_stale_file_selects_database(self):
        from unittest.mock import patch
        import json, publish_nba, dev, current
        with TemporaryDirectory() as temp, patch.object(publish_nba, 'OUT', Path(temp)):
            root = Path(temp)
            (root / 'nba-2027.js').touch()
            release = dict(year=2026, active=None, completed=2026, schema=2, transferOrigin=2025)
            (root / 'release.json').write_text(json.dumps(release))
            class StopBeforePublish(Exception):
                pass
            with patch.object(dev, 'readonly', side_effect=StopBeforePublish) as opening:
                with self.assertRaises(StopBeforePublish):
                    publish_nba.publish()
                opening.assert_called_once_with(dev.LOCAL)
                opening.reset_mock()
                (root / 'nba-2027.js').unlink()
                release.update(year=current.SEASON, active=current.SEASON)
                (root / 'release.json').write_text(json.dumps(release))
                with self.assertRaises(StopBeforePublish):
                    publish_nba.publish()
                opening.assert_called_once_with(current.DB)
