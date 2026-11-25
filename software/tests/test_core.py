import json, tempfile, unittest
from pathlib import Path
from PIL import Image
from pocket_pi.state import Companion, Mood
from pocket_pi.settings import Settings, validate
from pocket_pi.render import Renderer, rgb565
from pocket_pi.hardware import ILI9341, PINS, validate_calibration
from unittest.mock import patch
import threading
from pocket_pi.app import App

class CoreTest(unittest.TestCase):
    def test_states(self):
        s=Companion();s.event('touch',1,'Hi');self.assertEqual(s.mood,Mood.TOUCH);s.tick(4);self.assertEqual(s.mood,Mood.IDLE)
        s.event('light',4,2);self.assertEqual(s.mood,Mood.DARK)
        s.event('think',5);s.event('tilt',5,50);self.assertEqual(s.mood,Mood.THINK)
        s.event('cancel',5);self.assertEqual(s.mood,Mood.IDLE)
    def test_settings_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'settings.json';s=Settings(p);s.update(volume=20,character='hachiware');self.assertEqual(Settings(p).values['volume'],20)
            with self.assertRaises(ValueError):s.update(volume=101)
            self.assertEqual(Settings(p).values['volume'],20)
            self.assertEqual(list(Path(d).glob('.settings-*')),[])
    def test_migrate_retired_saved_characters_and_favorites(self):
        for retired in ('kurimanju', 'speaki'):
            with self.subTest(character=retired), tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / 'settings.json'
                saved = {'character': retired, 'volume': 37, 'visual_mode': '3d',
                         'favorites': {retired: 'happy', 'usagi': 'wave'},
                         'three_d_favorites': {retired: 'hop', 'hachiware': 'wave'}}
                path.write_text(json.dumps(saved))
                settings = Settings(path)
                self.assertEqual(settings.values['character'], 'chiikawa')
                self.assertEqual(settings.values['volume'], 37)
                self.assertEqual(settings.values['visual_mode'], '3d')
                self.assertEqual(settings.values['favorites'], {'usagi': 'wave'})
                self.assertEqual(settings.values['ascii_favorites'], {'usagi': 'wave'})
                self.assertEqual(settings.values['three_d_favorites'], {'hachiware': 'wave'})
                self.assertEqual(json.loads(path.read_text()), saved)
                with self.assertRaises(ValueError):
                    settings.update(character=retired)
                settings.update(brightness=60)
                self.assertEqual(json.loads(path.read_text()), settings.values)

    def test_migrate_saved_favorites_without_changing_supported_selection(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'settings.json'
            saved = {'character': 'hachiware', 'ascii_favorites': {'usagi': 'hop', 'speaki': 'wave'}}
            path.write_text(json.dumps(saved))
            self.assertEqual(Settings(path).values['ascii_favorites'], {'usagi': 'hop'})
            self.assertEqual(Settings(path).values['character'], 'hachiware')
            saved['ascii_favorites']['unexpected'] = 'wave'
            path.write_text(json.dumps(saved))
            with self.assertRaises(ValueError):
                Settings(path)

    def test_reject_settings(self):
        for x in ({'volume':True},{'brightness':-1},{'pixel':1},{'character':'no'},{'other':1},[]):
            with self.assertRaises(ValueError):validate(x)
    def test_render_all(self):
        r=Renderer()
        for c in ('usagi','chiikawa','hachiware'):
            for m in Mood:self.assertEqual(r.draw(Companion(c,m),.3).size,(320,240))
        # Missing assets now show a stable, text-only error instead of fake animation.
        self.assertTrue(r.draw(Companion(mood=Mood.SPEAK),0).tobytes()==r.draw(Companion(mood=Mood.SPEAK),.5).tobytes())
    def test_rgb565(self):
        self.assertEqual(rgb565(Image.new('RGB',(1,1),'red')),b'\xf8\x00')
        self.assertEqual(rgb565(Image.new('RGB',(1,1),'green')),b'\x04\x00')
    def test_assets(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'usagi';p.mkdir();Image.new('RGBA',(10,10),'red').save(p/'idle.png')
            self.assertIsNotNone(Renderer(d).sprite('usagi',Mood.TOUCH))
    def test_menu_persistence(self):
        with tempfile.TemporaryDirectory() as d:
            a=App(Settings(Path(d)/'settings.json'),{}, {},Renderer())
            a.event('menu');self.assertTrue(a.menu);a.event('menu');self.assertEqual(a.selected,1)
            a.event('listen');self.assertEqual(a.settings.values['volume'],70)
            a.event('tap',(20,12));self.assertFalse(a.menu);a.close()
    def test_spi_contract(self):
        class SPI:
            def __init__(self):self.writes=[]
            def writebytes2(self,b):self.writes.append(bytes(b))
        class Pin:
            value=False
            def on(self):self.value=True
            def off(self):self.value=False
        spi=SPI();bl=Pin();lcd=ILI9341(spi,Pin(),Pin(),bl,sleep=lambda t:None)
        lcd.show(Image.new('RGB',(320,240),'red'));self.assertEqual(len(spi.writes[-1]),153600);self.assertTrue(bl.value)
        lcd.close();self.assertFalse(bl.value)
    def test_calibration(self):
        for c in ({}, {'x_min':0,'x_max':0,'y_min':0,'y_max':100}, {'x_min':0,'x_max':100,'y_min':0,'y_max':100,'swap_xy':1}):
            with self.assertRaises(ValueError):validate_calibration(c)
        self.assertIsNone(validate_calibration(None))
        self.assertEqual(validate_calibration(dict(x_min=1,x_max=4000,y_min=1,y_max=4000))['x_min'],1)
    def test_atomic_save_failure(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'settings.json';s=Settings(p);s.update(volume=20);before=p.read_bytes()
            with patch('pocket_pi.settings.os.replace',side_effect=OSError('disk failure')):
                with self.assertRaises(OSError):s.update(volume=30)
            self.assertEqual(p.read_bytes(),before);self.assertEqual(s.values['volume'],20)
    def test_audio_ack_and_stale_results(self):
        class HW:
            def brightness(self,v):pass
            def speaker(self,v):self.enabled=v
            def poll(self,n):return []
            def close(self):pass
        with tempfile.TemporaryDirectory() as d:
            hw=HW();a=App(Settings(Path(d)/'s.json'),{}, {},Renderer(),hw)
            ready=threading.Event();a.emit('audio_on',ready,a.generation);a.tick()
            self.assertTrue(ready.is_set());self.assertTrue(hw.enabled)
            gen=a.generation;a.cancel();a.emit('speak','stale',gen);a.tick()
            self.assertNotEqual(a.state.message,'stale');self.assertFalse(hw.enabled);a.close()
    def test_multiline_response_render(self):
        for text in ('Hello\nworld','안녕\r\n반가워','\n\n', 'one\rtwo'):
            self.assertEqual(Renderer().draw(Companion(message=text)).size,(320,240))
    def test_light_does_not_overwrite_other_reactions(self):
        with tempfile.TemporaryDirectory() as d:
            a=App(Settings(Path(d)/'s.json'),{}, {'usagi':{'reactions':{'touch':'hello','tilt':'careful','light':'dark'}}},Renderer())
            a.event('touch');a.event('light',100);self.assertEqual(a.state.message,'hello')
            a.event('cancel');a.event('tilt',40);a.event('light',100);self.assertEqual(a.state.message,'careful')
            a.event('cancel');a.event('light',2);self.assertEqual(a.state.message,'dark')
            a.state.message='do not repeat';a.event('light',2);self.assertEqual(a.state.message,'do not repeat');a.close()
    def test_original_animation_manifest(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'usagi';root.mkdir()
            for name,color in [('one','red'),('two','blue')]:Image.new('RGBA',(5,5),color).save(root/(name+'.png'))
            (root/'animation.json').write_text(json.dumps({'states':{'idle':{'frames':['one.png','two.png'],'frame_ms':100}}}))
            r=Renderer(d)
            self.assertNotEqual(r.sprite('usagi',Mood.IDLE,0).tobytes(),r.sprite('usagi',Mood.IDLE,.15).tobytes())
            self.assertEqual(r.sprite('usagi',Mood.TOUCH,0).tobytes(),r.sprite('usagi',Mood.IDLE,0).tobytes())
    def test_original_asset_path_escape(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'usagi';root.mkdir()
            (root/'animation.json').write_text(json.dumps({'states':{'idle':{'frames':['../../escape.png']}}}))
            with self.assertRaises(ValueError):Renderer(d).sprite('usagi',Mood.IDLE)
    def test_original_gif_timing(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'usagi';root.mkdir()
            a=Image.new('RGB',(4,4),'red');b=Image.new('RGB',(4,4),'blue')
            a.save(root/'idle.gif',save_all=True,append_images=[b],duration=[100,300],loop=0)
            r=Renderer(d)
            self.assertEqual(r.sprite('usagi',Mood.IDLE,.05).getpixel((0,0))[:3],(255,0,0))
            self.assertEqual(r.sprite('usagi',Mood.IDLE,.2).getpixel((0,0))[:3],(0,0,255))
            self.assertEqual(r.sprite('usagi',Mood.IDLE,.45).getpixel((0,0))[:3],(255,0,0))
    def test_manifest_symlink_escape(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);root=base/'assets'/'usagi';root.mkdir(parents=True)
            outside=base/'outside.json';outside.write_text('{}');(root/'animation.json').symlink_to(outside)
            with self.assertRaises(ValueError):Renderer(base/'assets').sprite('usagi',Mood.IDLE)
    def test_pinmap_reve(self):
        self.assertEqual(PINS,{'ptt':5,'back':6,'menu':16,'amp':22,'backlight':23,'reset':24,'dc':25,'touch_irq':17})
if __name__=='__main__':unittest.main()
