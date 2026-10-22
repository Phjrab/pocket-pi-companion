import tempfile,unittest
from pathlib import Path
from PIL import Image
from pocket_pi.render import Renderer
from pocket_pi.state import Companion,Mood
class APNGTest(unittest.TestCase):
    def test_alpha_timing_disposal(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'usagi';root.mkdir()
            a=Image.new('RGBA',(10,10));a.putpixel((1,1),(255,0,0,255))
            b=Image.new('RGBA',(10,10));b.putpixel((8,8),(0,0,255,255))
            a.save(root/'idle.png',save_all=True,append_images=[b],duration=[100,300],disposal=[1,0],blend=[0,1],loop=0)
            r=Renderer(d);f=r.sprite('usagi',Mood.IDLE,.15)
            self.assertEqual(f.getpixel((1,1))[3],0);self.assertEqual(f.getpixel((8,8)),(0,0,255,255))
            self.assertEqual(r.sprite('usagi',Mood.IDLE,.45).getpixel((1,1)),(255,0,0,255))
            canvas=r.draw(Companion(),.15)
            self.assertEqual(canvas.getpixel((155,43)),(21,34,53))
    def test_cache_budget_eviction(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'usagi';root.mkdir()
            for name in ('idle','touch'):Image.new('RGBA',(10,10),'red').save(root/(name+'.png'))
            r=Renderer(d,cache_bytes=400);r.sprite('usagi',Mood.IDLE);r.sprite('usagi',Mood.TOUCH)
            self.assertEqual(r.cached_bytes,400);self.assertEqual(len(r.frame_cache),1)
            with self.assertRaises(ValueError):Renderer(d,cache_bytes=399).sprite('usagi',Mood.IDLE)
    def test_apng_default_poster_not_animation(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'usagi';root.mkdir()
            a=Image.new('RGBA',(4,4),'red');b=Image.new('RGBA',(4,4),'blue')
            a.save(root/'idle.png',save_all=True,append_images=[b],default_image=True,duration=100)
            self.assertEqual(Renderer(d).sprite('usagi',Mood.IDLE).getpixel((0,0)),(0,0,255,255))
