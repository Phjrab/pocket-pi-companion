import json
from pathlib import Path
import tempfile
import unittest
from pocket_pi.app import App, MENU_KEYS
from pocket_pi.state import CHARACTERS, Companion, Mood
from pocket_pi.settings import Settings, validate
from pocket_pi.render import Renderer
from pocket_pi.persona_speech import speech_text
ROOT=Path(__file__).resolve().parents[1]
ASSETS=ROOT/'assets/private_characters'

class HachiwareTests(unittest.TestCase):
    def test_three_character_cycle(self):
        c=Companion()
        seen=[]
        for _ in CHARACTERS:
            seen.append(c.character);c.event('next',0)
        self.assertEqual(seen, ['usagi', 'chiikawa', 'hachiware'])
        self.assertEqual(set(seen), set(CHARACTERS))
        self.assertEqual(c.character,'usagi')

    def test_settings_and_favorites(self):
        d=validate({'character':'hachiware','favorites':{'hachiware':'wave'}})
        self.assertEqual(d['character'],'hachiware')
        with self.assertRaises(ValueError):validate({'character':'unknown'})

    def test_menu_and_button_cycle(self):
        with tempfile.TemporaryDirectory() as d:
            a=App(Settings(Path(d)/'settings.json'),{},json.loads((ROOT/'config/personas.json').read_text()),Renderer(ASSETS))
            try:
                a.event('next')
                self.assertEqual(a.state.character, 'chiikawa')
                a.event('next')
                self.assertEqual(a.state.character,'hachiware')
                self.assertIn('hachiware',a.memories)
                a.selected=MENU_KEYS.index('character');a.change()
                self.assertEqual(a.state.character,CHARACTERS[(CHARACTERS.index('hachiware')+1)%len(CHARACTERS)])
            finally:a.close()

    def test_full_text_voice(self):
        self.assertEqual(speech_text('hachiware','같이 해보자!'),'같이 해보자!')

    def test_rendered_assets(self):
        root=ASSETS/'hachiware';manifest=json.loads((root/'animation.json').read_text())
        self.assertIn('Tenor',manifest['provenance'])
        r=Renderer(ASSETS)
        for emotion in ('idle','wave','hop','listen','speak','sleepy'):
            a=r.sprite('hachiware',Mood.IDLE,0,emotion)
            b=r.sprite('hachiware',Mood.IDLE,.75,emotion)
            self.assertIsNotNone(a.getbbox());self.assertNotEqual(a.tobytes(),b.tobytes())
