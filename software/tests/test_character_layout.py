import tempfile,unittest,json
from pathlib import Path
from unittest.mock import patch
from PIL import Image,ImageDraw
from pocket_pi.render import Renderer
from pocket_pi.state import Companion,Mood
class CharacterLayout(unittest.TestCase):
    def test_fixed_union_bounds(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'usagi';root.mkdir()
            a=Image.new('RGBA',(100,100));b=a.copy()
            ImageDraw.Draw(a).rectangle((10,10,30,30),fill='red')
            ImageDraw.Draw(b).rectangle((60,60,90,90),fill='blue')
            a.save(root/'idle.png',save_all=True,append_images=[b],duration=[100,100],disposal=[0,0],blend=[0,0])
            r=Renderer(d);r.draw(Companion(),.01);bounds=r.current_bounds
            r.draw(Companion(),.15);self.assertEqual(bounds,r.current_bounds);self.assertEqual(bounds,(10,10,91,91))
    def test_large_layout_and_no_labels(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'usagi';root.mkdir();Image.new('RGBA',(50,100),'red').save(root/'idle.png')
            r=Renderer(d)
            with patch('PIL.ImageDraw.ImageDraw.text') as text:
                im=r.draw(Companion(message='SOURCE ART / filename.png'),0)
                text.assert_not_called()
            mask=im.point(lambda v:v)
            red=[(x,y) for y in range(240) for x in range(320) if im.getpixel((x,y))==(255,0,0)]
            self.assertGreater(max(y for x,y in red)-min(y for x,y in red),200)
            self.assertGreater(min(y for x,y in red),0);self.assertLess(max(y for x,y in red),240)
    def test_dialogue_caption_kept(self):
        with patch('PIL.ImageDraw.ImageDraw.text') as text:
            Renderer().draw(Companion(mood=Mood.SPEAK,message='안녕!'),0)
            self.assertTrue(any(c.args[1]=='안녕!' for c in text.call_args_list))

    def test_multifile_union_stable(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'usagi';root.mkdir()
            Image.new('RGBA',(10,20),'red').save(root/'a.png');Image.new('RGBA',(30,10),'blue').save(root/'b.png')
            (root/'animation.json').write_text(json.dumps({'states':{'idle':{'frames':['a.png','b.png'],'frame_ms':100}}}))
            r=Renderer(d);a=r.sprite('usagi',Mood.IDLE,0);bounds=r.current_bounds
            b=r.sprite('usagi',Mood.IDLE,.15)
            self.assertEqual(a.size,b.size);self.assertEqual(bounds,r.current_bounds);self.assertEqual(bounds,(0,0,30,20))

    def test_clean_countdown_area_not_over_character(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'usagi';root.mkdir();Image.new('RGBA',(50,100),'red').save(root/'idle.png')
            im=Renderer(d).draw(Companion(),.5,bottom_reserved=40)
            self.assertFalse(any(im.getpixel((x,y))==(255,0,0) for y in range(200,240) for x in range(320)))
