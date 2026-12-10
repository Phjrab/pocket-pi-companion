import json
import tempfile
import unittest
from pathlib import Path
from PIL import Image
from pocket_pi.motions import MOTIONS, names, offset, select
from pocket_pi.render import Renderer
from pocket_pi.state import Companion, Mood
from pocket_pi.app import App
from pocket_pi.settings import Settings

class MotionsTest(unittest.TestCase):
    def test_twelve_active_presets(self):
        self.assertEqual({c: len(names(c)) for c in MOTIONS}, {'usagi': 6, 'chiikawa': 6})
        self.assertEqual(names('hachiware'), ())
        self.assertEqual(names('unknown'), ())

    def test_bounded_and_closed(self):
        for motions in MOTIONS.values():
            for m in motions.values():
                self.assertEqual(offset(m, 0), (0, 0))
                self.assertEqual(offset(m, 4), (0, 0))
                for n in range(401):
                    x,y=offset(m,n/100)
                    self.assertLessEqual(abs(x),m.x+1e-9)
                    self.assertLessEqual(abs(y),m.y+1e-9)

    def test_idle_rotation_and_quiet_gap(self):
        for c in MOTIONS:
            self.assertIsNone(select(c,'idle','neutral',0)[0])
            self.assertIsNone(select(c,'idle','neutral',7)[0])
            self.assertEqual(len({select(c,'idle','neutral',t)[0] for t in (9,21,33)}),3)
            self.assertIsNone(select(c,'idle','neutral',12)[0])

    def test_no_override_voice_sleep_or_authored_emotion(self):
        for mood in ('listen','think','speak','error','dark'):
            self.assertIsNone(select('usagi',mood,'neutral',9)[0])
        for emotion in ('sleepy','happy'):
            self.assertIsNone(select('chiikawa','idle',emotion,9)[0])

    def test_each_preset_changes_frame_and_stays_in_area(self):
        with tempfile.TemporaryDirectory() as tmp:
            for c in MOTIONS:
                root=Path(tmp)/c;root.mkdir()
                Image.new('RGBA',(40,80),'red').save(root/'idle.png')
                (root/'animation.json').write_text(json.dumps({'states':{'idle':{'frames':['idle.png']}}}))
                for name in names(c):
                    r=Renderer(tmp);s=Companion(character=c,emotion=name)
                    a=r.draw(s,0,bottom_reserved=40)
                    b=r.draw(s,.67,bottom_reserved=40)
                    self.assertTrue(any(a.tobytes()!=r.draw(s,t,bottom_reserved=40).tobytes() for t in (.3,.67,1.2,2.1)),name)
                    self.assertFalse(r.expression_fallback)
                    red=[(x,y) for y in range(240) for x in range(320) if b.getpixel((x,y))==(255,0,0)]
                    self.assertTrue(red)
                    self.assertGreaterEqual(min(x for x,y in red),8)
                    self.assertLess(max(x for x,y in red),312)
                    self.assertLess(max(y for x,y in red),200)

    def test_authored_preset_takes_precedence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/'usagi';root.mkdir()
            Image.new('RGBA',(30,60),'red').save(root/'art.png')
            (root/'animation.json').write_text(json.dumps({'states':{'idle':{'frames':['art.png']},'motion_hop':{'frames':['art.png']}}}))
            r=Renderer(tmp)
            a=r.draw(Companion(emotion='motion_hop'),1.2)
            b=r.draw(Companion(emotion='neutral'),1.2)  # 'happy' now has its own hop pose.
            self.assertTrue(a.tobytes()==b.tobytes())
            self.assertFalse(r.procedural_fallback)

    def test_missing_assets_do_not_advertise_presets(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/'usagi';root.mkdir()
            (root/'animation.json').write_text(json.dumps({'states':{'idle':{'frames':['missing.png']}}}))
            settings=Settings(Path(tmp)/'settings.json');settings.update(character='usagi')
            app=App(settings,{}, {},Renderer(tmp))
            self.assertEqual(app.available_motions(),[])
            Image.new('RGBA',(20,20),'red').save(root/'missing.png')
            self.assertTrue(set(names('usagi')).issubset(app.available_motions()))

if __name__=='__main__':unittest.main()
