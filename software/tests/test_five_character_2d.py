import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from pocket_pi.app import App
from pocket_pi.hdmi_ui import NAMES
from pocket_pi.render import Renderer
from pocket_pi.settings import Settings
from pocket_pi.state import CHARACTERS, Mood

ASSETS = Path(__file__).resolve().parents[1]/'assets/private_characters'

class FiveWebClipTests(unittest.TestCase):
    def test_source_hash_frames_timing_and_decoded_pixels(self):
        renderer = Renderer(ASSETS)
        for character, count in (('hachiware', 3), ('kurimanju', 2)):
            root = ASSETS/character
            sources = json.loads((root/'WEB_SOURCES.json').read_text())['sources']
            self.assertEqual(len(sources), count)
            for source in sources:
                with self.subTest(character=character, file=source['file']):
                    path = root/source['file']
                    self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), source['sha256'])
                    elapsed = 0
                    unique = set()
                    with Image.open(path) as image:
                        self.assertEqual(image.n_frames, source['frames'])
                        for index in range(image.n_frames):
                            image.seek(index)
                            expected = image.convert('RGBA')
                            duration = image.info['duration']
                            actual = renderer.load_frame(path, (elapsed+duration/2)/1000)
                            self.assertEqual(actual.tobytes(), expected.tobytes())
                            unique.add(actual.tobytes())
                            elapsed += duration
                    self.assertAlmostEqual(elapsed, source['duration_ms'])
                    self.assertGreater(len(unique), 1)
                    self.assertEqual(renderer.load_frame(path, 0).tobytes(),
                                     renderer.load_frame(path, elapsed/1000+.001).tobytes())

    def test_auto_sleep_reuses_existing_idle_art(self):
        with tempfile.TemporaryDirectory() as directory:
            for character in ('hachiware', 'kurimanju'):
                settings = Settings(Path(directory)/'settings')
                settings.update(character=character, sleep_seconds=30)
                renderer = Renderer(ASSETS)
                app = App(settings, {}, {}, renderer)
                try:
                    with patch('pocket_pi.app.time.monotonic', return_value=app.last_input+31):
                        app.tick()
                    self.assertTrue(app.sleeping)
                    self.assertEqual(app.state.emotion, 'sleepy')
                    self.assertEqual(renderer.sprite(character, Mood.IDLE, .25, 'sleepy').tobytes(),
                                     renderer.sprite(character, Mood.IDLE, .25, 'idle').tobytes())
                    app.event('cancel')
                    self.assertFalse(app.sleeping)
                finally:
                    app.close()
