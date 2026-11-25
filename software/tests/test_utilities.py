import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from pocket_pi.app import App,MENU_KEYS
from pocket_pi.settings import Settings,validate
from pocket_pi.render import Renderer
from pocket_pi.state import Mood
class Utilities(unittest.TestCase):
    def make(self,d):return App(Settings(Path(d)/'settings.json'),{}, {},Renderer(Path(d)/'assets'))
    def test_sleep_first_contact_only_wakes(self):
        with tempfile.TemporaryDirectory() as d,patch('pocket_pi.app.time.monotonic',return_value=0) as clock:
            a=self.make(d);a.settings.update(sleep_seconds=30);clock.return_value=31;a.tick();self.assertTrue(a.sleeping)
            a.event('pointer_down',(100,100));self.assertFalse(a.sleeping)
            a.event('pointer_up',(100,100));clock.return_value=32;a.tick();self.assertEqual(a.state.emotion,'neutral')
            a.event('touch');self.assertEqual(a.state.emotion,'happy')
    def test_dialogue_prevents_sleep_and_disabled(self):
        with tempfile.TemporaryDirectory() as d,patch('pocket_pi.app.time.monotonic',return_value=0) as clock:
            a=self.make(d);a.state.event('think',0);clock.return_value=999;a.tick();self.assertFalse(a.sleeping)
            a.settings.update(sleep_seconds=0);a.state.event('cancel',999);a.tick();self.assertFalse(a.sleeping)
    def test_clean_blocks_touch_expires_cancel(self):
        with tempfile.TemporaryDirectory() as d,patch('pocket_pi.app.time.monotonic',return_value=100) as clock:
            a=self.make(d);a.event('clean');a.event('touch');a.event('menu');self.assertEqual(a.state.emotion,'neutral');self.assertFalse(a.menu)
            clock.return_value=116;a.tick();self.assertEqual(a.clean_until,0)
            a.event('clean');a.event('cancel');self.assertEqual(a.clean_until,0)
    def test_favorites_persist_and_missing_fallback(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'assets/usagi';root.mkdir(parents=True);Image.new('RGBA',(10,10),'red').save(root/'idle.png')
            (root/'animation.json').write_text(json.dumps({'states':{'idle':{'frames':['idle.png']},'missing':{'frames':['absent.png']}}}))
            a=self.make(d);a.selected=MENU_KEYS.index('favorite_select');a.change()
            self.assertEqual(Settings(Path(d)/'settings.json').values['favorites'],{'usagi':'idle'})
            a.settings.update(favorites={'usagi':'missing'});a.event('favorite');self.assertEqual(a.state.emotion,'idle')
            a.settings.update(character='hachiware');a.apply_settings();a.event('favorite');self.assertIn('없습니다',a.state.message)
    def test_bad_settings(self):
        for data in ({'sleep_seconds':True},{'sleep_seconds':-1},{'favorites':{'usagi':'../bad'}},{'favorites':[]}):
            with self.assertRaises(ValueError):validate(data)

    def test_blank_menu_rows_and_cancel_clean_emotion(self):
        with tempfile.TemporaryDirectory() as d:
            a=self.make(d);a.menu=True;a.selected=8;a.event('tap',(100,180))
            self.assertEqual(a.clean_until,0);self.assertTrue(a.menu)
            a.start_clean(10);a.state.emotion='cleaning';a.event('cancel');self.assertEqual(a.state.emotion,'neutral')
