from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import json

from PIL import Image, ImageDraw

from pocket_pi.app import App
from pocket_pi.ascii_cache import AsciiCache, ART_SIZE
from pocket_pi.ascii_prepare import build
from pocket_pi.chat_provider import ChatProviderStore
from pocket_pi.display import TkDisplay
from pocket_pi.render import Renderer
from pocket_pi.settings import Settings
from pocket_pi.state import CHARACTERS, Mood

FONT = next((p for p in (Path('/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf'),
                        Path('/System/Library/Fonts/Menlo.ttc')) if p.exists()),
            Path('/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf'))


class CacheTests(unittest.TestCase):
    def test_damaged_index_and_png_use_same_frame_as_missing_cache(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            index = root / 'index.json'
            frame = root / 'idle.png'
            definition = {
                'schema': 1, 'states': {c: {'idle': 'pose'} for c in CHARACTERS},
                'clips': {'pose': {'frames': ['idle.png'], 'duration_ms': [100]}},
            }
            settings = Settings(root / 'settings.json')
            assets = root / 'assets'
            for position, character in enumerate(CHARACTERS):
                folder = assets / character
                folder.mkdir(parents=True)
                Image.new('RGB', (48, 64), (30 + 40 * position, 60, 80)).save(folder / 'idle.png')

            def rendered_frames():
                app = App(settings, {}, {}, Renderer(assets, ascii_cache=root),
                          chat_store=ChatProviderStore(root / 'provider'))
                try:
                    rendered = {}
                    for character in CHARACTERS:
                        settings.update(character=character, visual_mode='ascii', animation=False)
                        app.state.character = character
                        rendered[character] = app.frame(0, scene_only=True).tobytes()
                        self.assertEqual(Settings(settings.path).values['visual_mode'], 'ascii')
                    return rendered
                finally:
                    app.close()

            missing = rendered_frames()
            self.assertEqual(len(set(missing.values())), len(CHARACTERS))
            index.write_text('{"schema":')
            self.assertEqual(rendered_frames(), missing)
            index.write_text(json.dumps(definition))
            frame.write_bytes(b'\x89PNG\r\n\x1a\ntruncated')
            self.assertEqual(rendered_frames(), missing)
            Image.new('RGB', (ART_SIZE, ART_SIZE), 'gold').save(frame)
            restored = rendered_frames()
            for character in CHARACTERS:
                self.assertNotEqual(restored[character], missing[character])

    def test_invalid_paths_and_intervals_fall_back(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work) / 'cache'
            root.mkdir()
            outside = root.parent / 'outside.png'
            Image.new('RGB', (ART_SIZE, ART_SIZE), 'white').save(outside)
            (root / 'index.json').write_text(json.dumps({
                'schema': 1,
                'states': {'usagi': {'idle': 'outside'}, 'hachiware': {'idle': 'bad-time'}},
                'clips': {'outside': {'frames': ['../outside.png'], 'duration_ms': [100]},
                          'bad-time': {'frames': ['bad.png'], 'duration_ms': [0]}},
            }))
            cache = AsciiCache(root)
            self.assertFalse(cache.has_idle('usagi'))
            self.assertIsNone(cache.frame('usagi', 'idle', 'neutral', 0))
            self.assertIsNone(cache.frame('hachiware', 'idle', 'neutral', 0))

    def test_unsupported_character_assets_are_never_selected(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            retired = 'superseded'
            path = root / retired
            path.mkdir()
            Image.new('RGB', (ART_SIZE, ART_SIZE), 'white').save(path / 'idle.png')
            (root / 'index.json').write_text(json.dumps({
                'schema': 1, 'states': {retired: {'idle': 'old'}},
                'clips': {'old': {'frames': [f'{retired}/idle.png'], 'duration_ms': [100]}},
            }))
            cache = AsciiCache(root)
            self.assertNotIn(retired, cache.states)
            self.assertNotIn('old', cache.clips)
            self.assertFalse(cache.has_idle(retired))
            self.assertEqual(cache.supported_motions(retired), [])
            self.assertIsNone(cache.frame(retired, 'idle', 'neutral', 0))
            self.assertIsNone(Renderer(root).sprite(retired, Mood.IDLE))

    def test_renderer_marks_missing_cache_and_does_not_enable_ascii_by_default(self):
        with tempfile.TemporaryDirectory() as work:
            settings = Settings(Path(work) / 'settings')
            renderer = Renderer(ascii_cache=None)
            app = App(settings, {}, {}, renderer)
            initial = app.frame(0)
            self.assertIsNone(renderer.ascii_cache)
            settings.update(visual_mode='ascii')
            fallback = app.frame(0)
            self.assertEqual(initial.size, fallback.size)
            self.assertNotEqual(initial.tobytes(), fallback.tobytes())
            self.assertEqual(Settings(settings.path).values['visual_mode'], 'ascii')
            settings.update(visual_mode='2d')
            self.assertEqual(app.frame(0).tobytes(), initial.tobytes())
            app.close()


@unittest.skipUnless(FONT.exists(), 'Offline preview fixture needs a local monospace font')
class OfflineCompilerTests(unittest.TestCase):
    def test_product_character_timing_aliases_and_app_frames(self):
        try:
            import numpy  # noqa: F401
        except ImportError:
            self.skipTest('Offline compiler extra is not installed')
        with tempfile.TemporaryDirectory() as work:
            source, dest = Path(work) / 'sources', Path(work) / 'cache'
            for i, c in enumerate(CHARACTERS):
                d = source / c
                d.mkdir(parents=True)
                clips = []
                for x in (20, 33):
                    im = Image.new('RGBA', (64, 48))
                    ImageDraw.Draw(im).rectangle((x, 8, x + 10, 36),
                                                 fill=(i * 35, 20, 70, 255))
                    clips.append(im)
                clips[0].save(d / 'motion.png', save_all=True, append_images=clips[1:],
                              duration=[30, 70], loop=0)
                clips[0].save(d / 'pose0.png')
                clips[1].save(d / 'pose1.png')
                (d / 'animation.json').write_text(json.dumps({'states': {
                    'idle': {'frames': ['motion.png']},
                    'happy': {'frames': ['motion.png']},
                    'touch': {'frames': ['pose0.png', 'pose1.png'], 'frame_ms': 125},
                    'dark': {'frames': ['not-hydrated.png']},
                }}))
            result = build(source, dest, FONT)
            self.assertEqual(len(result['clips']), 2 * len(CHARACTERS))
            self.assertEqual(set(result['states']), set(CHARACTERS))
            cache = AsciiCache(dest, limit=ART_SIZE * ART_SIZE * 3 * 2)
            settings = Settings(Path(work) / 'settings')
            settings.update(visual_mode='ascii')
            self.assertEqual(Settings(settings.path).values['visual_mode'], 'ascii')
            app = App(settings, {}, {}, Renderer(source, ascii_cache=dest))
            for c, states in result['states'].items():
                self.assertIsNone(states['dark'])
                self.assertEqual(states['idle'], states['happy'])
                self.assertEqual(result['clips'][states['idle']]['duration_ms'], [30.0, 70.0])
                self.assertEqual(result['clips'][states['touch']]['duration_ms'], [125, 125])
                self.assertTrue(cache.has_idle(c))
                self.assertIsNone(cache.frame(c, 'dark', 'neutral', 0))
                self.assertNotEqual(cache.frame(c, 'idle', 'neutral', 0).tobytes(),
                                    cache.frame(c, 'idle', 'neutral', .03).tobytes())
                self.assertLessEqual(len(cache.frames), 2)
                app.state.character = c
                app.state.mood = Mood.TOUCH
                before = app.frame(0, output_size=(900, 675))
                after = app.frame(.125, output_size=(900, 675))
                self.assertEqual(before.size, (900, 675))
                self.assertNotEqual(before.tobytes(), after.tobytes())
            with patch('pocket_pi.app.time.monotonic', return_value=100):
                app.event('tap', (150, 110))
            settings.update(animation=False)
            with patch('pocket_pi.app.time.monotonic', return_value=100.06):
                same_a = app.frame(.05)
            with patch('pocket_pi.app.time.monotonic', return_value=100.12):
                same_b = app.frame(.6)
            self.assertEqual(same_a.tobytes(), same_b.tobytes())
            display = object.__new__(TkDisplay)
            display.app = app
            display.three_d = Mock()
            view = display.three_d
            self.assertFalse(display.update_three_d((900, 675), True))
            view.close.assert_called_once()
            self.assertEqual(settings.values['visual_mode'], 'ascii')
            app.close()


if __name__ == '__main__':
    unittest.main()
