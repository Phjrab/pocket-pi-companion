import json
from pathlib import Path
import tempfile
import unittest
from PIL import Image
from pocket_pi.app import App, MENU_KEYS
from pocket_pi.state import CHARACTERS, Companion, Mood
from pocket_pi.settings import Settings, validate
from pocket_pi.render import Renderer
from pocket_pi.persona_speech import speech_text
from pocket_pi.hdmi_ui import NAMES
ROOT=Path(__file__).resolve().parents[1]
ASSETS=ROOT/'assets/private_characters'

class KurimanjuTests(unittest.TestCase):
    def test_cycle_five_characters(self):
        c=Companion();seen=[]
        for _ in CHARACTERS:
            seen.append(c.character);c.event('next',0)
        self.assertEqual(len(seen),5)
        self.assertEqual(seen,list(CHARACTERS))
        self.assertEqual(c.character,'usagi')

    def test_settings_label_and_memory(self):
        self.assertEqual(validate({'character':'kurimanju'})['character'],'kurimanju')
        self.assertEqual(NAMES['kurimanju'],'쿠리만쥬')
        with tempfile.TemporaryDirectory() as d:
            a=App(Settings(Path(d)/'settings.json'),{},json.loads((ROOT/'config/personas.json').read_text()),Renderer(ASSETS))
            try:
                for _ in range(4):a.event('next')
                self.assertEqual(a.state.character,'kurimanju')
                self.assertIn('kurimanju',a.memories)
                self.assertIsNot(a.memories['kurimanju'],a.memories['hachiware'])
                a.selected=MENU_KEYS.index('character');a.change()
                self.assertEqual(a.state.character,'usagi')
            finally:a.close()

    def test_voice_not_usagi_filter(self):
        self.assertEqual(speech_text('kurimanju','좋네. (잠깐 쉬자.)'),'좋네. (잠깐 쉬자.)')

    def test_web_asset_manifest_and_source(self):
        root=ASSETS/'kurimanju';manifest=json.loads((root/'animation.json').read_text())
        sources=json.loads((root/'WEB_SOURCES.json').read_text())['sources']
        self.assertEqual(len(sources),2)
        self.assertNotIn('sleep',manifest['states'])
        for source in sources:
            with Image.open(root/source['file']) as im:
                self.assertEqual(im.n_frames,source['frames'])
                self.assertGreater(im.n_frames,1)
                self.assertLessEqual(im.width,172);self.assertLessEqual(im.height,146)
        r=Renderer(ASSETS)
        for emotion in ('idle','wave','happy','listen','sleepy'):
            self.assertIsNotNone(r.sprite('kurimanju',Mood.IDLE,0,emotion).getbbox())
        a=r.sprite('kurimanju',Mood.IDLE,0,'wave');b=r.sprite('kurimanju',Mood.IDLE,.75,'wave')
        self.assertNotEqual(a.tobytes(),b.tobytes())
