import json,tempfile,unittest,hashlib
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from pocket_pi.app import App
from pocket_pi.render import Renderer
from pocket_pi.settings import Settings
from pocket_pi.state import CHARACTERS
ROOT=Path(__file__).resolve().parents[1]/'assets/private_characters'
@unittest.skipUnless((ROOT/'speaki/cleaning.png').exists(),'Private cleaning pack not installed')
class CleaningAsset(unittest.TestCase):
    def test_original_timing_hash_and_cache(self):
        credits=json.loads((ROOT/'speaki/CLEANING_SOURCE_CREDITS.json').read_text())
        p=ROOT/'speaki/cleaning.png'
        self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(),credits['output_sha256'])
        self.assertEqual(hashlib.sha256((ROOT/'speaki/cleaning-original.gif').read_bytes()).hexdigest(),credits['raw_sha256'])
        with Image.open(p) as im:
            self.assertEqual(im.n_frames,87);dur=[]
            for i in range(im.n_frames):im.seek(i);dur.append(im.info['duration'])
            self.assertEqual(dur,credits['durations_ms']);self.assertEqual(sum(dur),2910)
        r=Renderer(ROOT);r.load_frame(p,.5);self.assertLessEqual(r.cached_bytes,32*1024*1024)
    def test_mapping_cancel_timeout_and_character_change(self):
        for c in CHARACTERS:
            if c == 'speaki':continue
            self.assertNotIn('cleaning',json.loads((ROOT/c/'animation.json').read_text())['states'])
        with tempfile.TemporaryDirectory() as d,patch('pocket_pi.app.time.monotonic',return_value=100) as clock:
            st=Settings(Path(d)/'settings');st.update(character='speaki',favorites={'speaki':'cleaning'})
            a=App(st,{}, {},Renderer(ROOT));self.addCleanup(a.close);a.event('favorite');self.assertEqual(a.state.emotion,'cleaning')
            a.event('next');self.assertEqual(a.state.character,CHARACTERS[(CHARACTERS.index('speaki')+1)%len(CHARACTERS)]);self.assertEqual(a.state.emotion,'neutral')
            st.update(character='speaki');a.apply_settings();a.event('clean');self.assertEqual(a.state.emotion,'cleaning')
            a.event('cancel');self.assertEqual(a.state.emotion,'neutral');self.assertEqual(a.clean_until,0)
            a.event('clean');clock.return_value=116;a.tick();self.assertEqual(a.clean_until,0);self.assertEqual(a.state.emotion,'neutral')
