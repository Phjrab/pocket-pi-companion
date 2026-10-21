import unittest,tempfile,hashlib
from PIL import Image
from pathlib import Path
from pocket_pi.gestures import Gestures
from pocket_pi.state import Companion,Mood
from pocket_pi.app import App,MENU_KEYS
from pocket_pi.settings import Settings
from pocket_pi.render import Renderer
class Interactions(unittest.TestCase):
    def test_tap_double_long_pet(self):
        g=Gestures();g.feed('down',(50,50),0);g.feed('up',(50,50),.1)
        self.assertEqual(g.tick(.5),[('tap',(50,50))])
        g.feed('down',(50,50),1);g.feed('up',(50,50),1.1);g.feed('down',(50,50),1.2)
        self.assertEqual(g.feed('up',(50,50),1.3)[0][0],'doubletap');self.assertEqual(g.tick(2),[])
        g.feed('down',(50,50),3);self.assertEqual(g.feed('up',(50,50),4)[0][0],'longpress')
        g.feed('down',(50,50),5);g.feed('move',(100,50),5.1);self.assertEqual(g.feed('up',(50,50),5.2)[0][0],'pet')
    def test_decay_priority_cancel(self):
        s=Companion();self.assertTrue(s.react('happy',0,.8,2,4));self.assertFalse(s.react('sleepy',1,.5,1))
        s.tick(2);self.assertAlmostEqual(s.intensity,.4);s.tick(5);self.assertEqual(s.emotion,'neutral')
        s.event('listen',6);self.assertFalse(s.react('happy',7));s.event('cancel',8);self.assertEqual(s.intensity,0)
    def test_menu_reaction_and_demo(self):
        with tempfile.TemporaryDirectory() as d:
            a=App(Settings(Path(d)/'s'),{}, {},Renderer());a.menu=True;a.selected=MENU_KEYS.index('reaction');a.change()
            self.assertEqual(a.settings.values['reaction'],80)
            a.selected=MENU_KEYS.index('emotion_demo');a.change();self.assertFalse(a.menu);self.assertEqual(a.state.emotion,'happy')
            a.cancel();self.assertEqual(a.state.emotion,'neutral');a.close()
    def test_persona_mapping_and_busy(self):
        with tempfile.TemporaryDirectory() as d:
            a=App(Settings(Path(d)/'s'),{}, {'usagi':{'emotion_map':{'pet':'curious'}}},Renderer())
            a.event('pet',(100,100));self.assertEqual(a.state.emotion,'curious')
            a.state.event('think',1);a.event('touch');self.assertEqual(a.state.mood,Mood.THINK);a.close()

    def test_cache_resizes_without_changing_source(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'usagi';p.mkdir();f=p/'idle.gif';Image.new('RGB',(406,406),'red').save(f)
            before=hashlib.sha256(f.read_bytes()).hexdigest();im=Renderer(d).sprite('usagi',Mood.IDLE)
            self.assertLessEqual(im.width,172);self.assertLessEqual(im.height,146)
            self.assertEqual(hashlib.sha256(f.read_bytes()).hexdigest(),before)
