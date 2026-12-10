import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image, ImageDraw

from pocket_pi.app import App
from pocket_pi.ascii_cache import ART_SIZE, SCHEMA, VOLUME_INDEX, AsciiCache
from pocket_pi.render import Renderer
from pocket_pi.settings import Settings
from pocket_pi.state import Companion

MODEL = os.environ.get('POCKET_PI_TEST_CHIIKAWA_GLB')
FONT = os.environ.get('POCKET_PI_TEST_ASCII_FONT')


class AsciiOverlayTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.cache = self.root / 'cache'
        self.cache.mkdir()

    def index(self, index, filename, characters, color):
        frame = Image.new('RGB', (ART_SIZE, ART_SIZE), color)
        ImageDraw.Draw(frame).rectangle((230, 225, 300, 350), fill='#f12070')
        frame.save(self.cache / filename)
        (self.cache / index).write_text(json.dumps({
            'schema': SCHEMA, 'states': characters,
            'clips': {'idle': {'frames': [filename], 'duration_ms': [500]}},
        }))

    def test_overlay_preference_and_white_fallback_in_app(self):
        states = {char: {'idle': 'idle'} for char in ('chiikawa', 'usagi')}
        self.index('index.json', 'white.png', states, 'white')
        self.index(VOLUME_INDEX, 'volume.png', states, '#0c0f16')
        self.addCleanup(lambda: (self.cache / 'volume.png').unlink(missing_ok=True))
        settings = Settings(self.root / 'settings.json')
        # The default attic scene would show behind the overlay; this test checks the cache colors.
        settings.update(character='chiikawa', visual_mode='ascii', theme='classic')
        app = App(settings, {}, {}, Renderer(ascii_cache=self.cache))
        self.addCleanup(app.close)
        scene = {'scene_only': True, 'output_size': (640, 480)}
        frame = app.frame(0, **scene)
        self.assertEqual(frame.getpixel((320, 50)), (12, 15, 22))
        self.assertEqual(frame.getpixel((15, 220)), (12, 15, 22))  # No tile edge.
        with patch.object(Path, 'is_file', side_effect=AssertionError('index-only check')):
            self.assertTrue(app.renderer.ascii_cache.has_idle('chiikawa'))
        app.state.character = 'usagi'
        self.assertEqual(app.frame(0, **scene).getpixel((320, 50)), (255, 255, 255))
        app.state.character = 'chiikawa'
        (self.cache / 'volume.png').write_bytes(b'broken')
        app.renderer.ascii_cache = None  # A fresh app has not decoded the cached frame.
        self.assertEqual(app.frame(0, **scene).getpixel((320, 50)), (255, 255, 255))

    def test_supported_motions_require_files_and_keep_explicit_legacy_action(self):
        self.index('index.json', 'legacy.png', {
            'chiikawa': {'idle': 'idle', 'sad': 'idle', 'happy': 'uncompiled'}
        }, 'white')
        self.index(VOLUME_INDEX, 'volume.png', {
            'chiikawa': {'idle': 'idle', 'turn': 'idle', 'hop': 'missing'}
        }, '#0c0f16')
        cache = AsciiCache(self.cache)
        self.assertIn('motion_tiny_hop', cache.supported_motions('chiikawa'))
        self.assertIn('turn', cache.supported_motions('chiikawa'))
        self.assertNotIn('happy', cache.supported_motions('chiikawa'))
        self.assertNotIn('hop', cache.supported_motions('chiikawa'))
        legacy, translate, volume = cache.sample('chiikawa', 'idle', 'motion_tiny_hop', 1)
        self.assertTrue(translate)
        self.assertFalse(volume)
        self.assertEqual(legacy.getpixel((20, 20)), (255, 255, 255))
        self.assertEqual(cache.supported_motions('usagi'), [])
        self.assertEqual(cache.frame('chiikawa', 'idle', 'sad', 0).getpixel((20, 20)),
                         (255, 255, 255))
        (self.cache / 'volume.png').unlink()
        self.assertNotIn('turn', cache.supported_motions('chiikawa'))

    def test_procedural_hop_applies_once_and_honors_animation_toggle(self):
        self.index('index.json', 'white.png', {'chiikawa': {'idle': 'idle'}}, 'white')
        renderer = Renderer(ascii_cache=self.cache)
        settings = Settings(self.root / 'settings.json')
        settings.update(character='chiikawa', visual_mode='ascii')
        app = App(settings, {}, {}, renderer)
        self.addCleanup(app.close)
        app.state.react('motion_tiny_hop', 100)
        options = {'scene_only': True, 'output_size': (640, 480)}

        def marker_y(elapsed):
            with patch('pocket_pi.app.time.monotonic', return_value=100+elapsed):
                frame = app.frame(0, **options)
            pixels = frame.load()
            return next(y for y in range(frame.height) if pixels[320, y] == (241, 32, 112))

        self.assertLess(marker_y(1.6), marker_y(0))
        settings.update(animation=False)
        self.assertEqual(marker_y(1.6), marker_y(0))
        settings.update(animation=True)
        self.index(VOLUME_INDEX, 'baked.png', {
            'chiikawa': {'idle': 'idle', 'motion_tiny_hop': 'idle'}
        }, '#0c0f16')
        renderer.ascii_cache = None
        self.assertEqual(marker_y(1.6), marker_y(0))

    def test_native_2d_keeps_more_detail_without_breaking_cache_budget(self):
        source = self.root / 'assets' / 'chiikawa'
        source.mkdir(parents=True)
        art = Image.new('RGBA', (520, 460), 'white')
        art.save(source / 'idle.png')
        renderer = Renderer(source.parent)
        state = Companion(character='chiikawa')
        renderer.draw(state)
        self.assertGreater(renderer.current_bounds[3], 146)
        image = renderer.draw(state, scene_only=True, output_size=(800, 600))
        self.assertEqual(image.size, (800, 600))
        self.assertEqual(renderer.current_bounds, (0, 0, 520, 460))
        limited = Renderer(source.parent, cache_bytes=120_000)
        limited.draw(state, scene_only=True, output_size=(800, 600))
        self.assertLessEqual(limited.cached_bytes, 120_000)
        self.assertGreater(limited.current_bounds[3], 146)


@unittest.skipUnless(MODEL and FONT, 'Set POCKET_PI_TEST_CHIIKAWA_GLB and POCKET_PI_TEST_ASCII_FONT')
class AuthorizedMasterTests(unittest.TestCase):
    def test_bake_matches_live_poses_and_apps_pixels(self):
        from pocket_pi.ascii_prepare import build_volume
        from pocket_pi.ascii_volume import ChiikawaScene, FPS, VolumeGlyphs
        from PIL import ImageChops

        scene, glyphs = ChiikawaScene(MODEL), VolumeGlyphs(FONT)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            result = build_volume(Path(MODEL), root, FONT)
            cache = AsciiCache(root)
            for mode, i in [('idle', 0), ('idle', 24), ('blink', 6), ('touch', 16),
                            ('hop', 30), ('turn', 15), ('turn', 24)]:
                with self.subTest(mode=mode, i=i):
                    expected = glyphs.convert(scene.render(result['states']['chiikawa'][mode], i/FPS))
                    image = cache.frame('chiikawa', 'idle', mode, (i+.5)/FPS)
                    self.assertIsNone(ImageChops.difference(image, expected).getbbox())
            idle, _ = scene.pose('Idle', 0)
            peak, _ = scene.pose('Hop', 30/FPS)
            self.assertGreater(peak[:, 1].min()-idle[:, 1].min(), .16)
            self.assertIsNone(cache.frame('usagi', 'idle', 'neutral', 0))
            settings = Settings(root / 'settings')
            settings.update(character='chiikawa', visual_mode='ascii')
            app = App(settings, {}, {}, Renderer(ascii_cache=root))
            try:
                options = {'scene_only': True, 'output_size': (768, 576)}
                front = app.frame(0, **options)
                self.assertNotEqual(front.tobytes(), app.frame(1.5, **options).tobytes())
                self.assertEqual(front.getpixel((384, 44)), (12, 15, 22))
                app.event('tap', (160, 120))
                self.assertNotEqual(front.tobytes(), app.frame(0, **options).tobytes())
            finally:
                app.close()
