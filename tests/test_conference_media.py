import unittest
import dev
from pathlib import Path
from tempfile import TemporaryDirectory
from PIL import Image


@unittest.skipUnless((dev.ROOT/'media/conferences/sources.csv').is_file(), 'Artwork is not in this repository')
class ConferenceMediaTests(unittest.TestCase):
    def test_offline_images(self):
        import conference_media
        from publish_nba import ASSET
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        folder = Path(temp.name)
        art = conference_media.logos(folder)
        self.assertEqual(37, len(art))  # 32 current, 3 legacy names, 2 NBA
        for name in ('Metro Conference', 'United Athletic Conference', 'Western Athletic Conference',
                     'Metro Atlantic Athletic Conference', 'Eastern Conference', 'Western Conference'):
            self.assertIn(name, art)
        for name, file in art.items():
            with self.subTest(name=name):
                self.assertRegex(file, ASSET)
                with Image.open(folder / file) as image:
                    self.assertEqual('PNG', image.format)
                    self.assertEqual(96, max(image.size))
                    self.assertIsNotNone(image.getbbox())

    def test_college_identity(self):
        self.check_js("""
            const target = {prepend(img){this.img = img}};
            for(const name of Object.keys(data.conferenceLogos)){
                conferenceLogo(target, 2027, name);
                assert.equal(target.img.src, data.conferenceLogos[name]);
                assert.equal(target.img.alt, '');
            }
            target.img = null;
            conferenceLogo(target, 2021, 'East');
            conferenceLogo(target, 2010, 'Pac-12 Conference');
            conferenceLogo(target, 2012, 'Great West');
            assert.equal(target.img, null);
            conferenceLogo(target, 2016, 'Mid-American - East');
            assert.equal(target.img.src, data.conferenceLogos['Mid-American Conference']);
        """)

    def check_js(self, checks):
        import json
        import subprocess
        import conference_media
        root = Path(__file__).resolve().parent.parent
        script = "const assert = require('node:assert/strict'); const document={createElement(){return {style:{}}}};"
        with TemporaryDirectory() as temp:
            script += 'const data={conferenceLogos:' + json.dumps(conference_media.logos(Path(temp))) + '};'
        script += (root / 'dashboard.js').read_text().split('const nbaLab=createNBALab();')[0]
        script += (root / 'nba.js').read_text()
        result = subprocess.run(['node'], input=script + checks, text=True, capture_output=True)
        self.assertEqual(0, result.returncode, result.stderr[-1000:])

    def test_nba_realignment(self):
        self.check_js("""
            assert.equal(nbaConference('NOH',2004),'Eastern Conference');
            assert.equal(nbaConference('NOH',2005),'Western Conference');
            assert.equal(nbaConference('NOK',2006),'Western Conference');
            assert.equal(nbaConference('NJN',1997),'Eastern Conference');
            assert.equal(nbaConference('SEA',2008),'Western Conference');
            assert.equal(nbaConference('BOS',2027),'Eastern Conference');
            assert.equal(nbaConference('TOT',2027),'');
        """)
