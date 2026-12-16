"""Screen cleaning is a timed touch lock with no required animation asset."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pocket_pi.app import App
from pocket_pi.render import Renderer
from pocket_pi.settings import Settings


class ScreenCleaningTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        clock = patch('pocket_pi.app.time.monotonic', return_value=100)
        self.clock = clock.start()
        self.addCleanup(clock.stop)
        settings = Settings(Path(folder.name) / 'settings.json')
        settings.update(character='chiikawa', sleep_seconds=0)
        self.app = App(settings, {}, {}, Renderer())
        self.addCleanup(self.app.close)

    def tap(self):
        self.app.event('pointer_down', (150, 100))
        self.app.event('pointer_up', (150, 100))

    def test_clean_blocks_touch_and_controls_then_cancel_restores_input(self):
        self.tap()  # Starting the lock must discard a tap already in flight.
        self.app.event('clean')
        self.assertEqual(self.app.clean_until, 115)
        self.assertEqual(self.app.state.emotion, 'neutral')
        with patch.object(self.app, 'talk') as talk:
            self.tap()
            for event in ('menu', 'next', 'favorite', 'listen'):
                self.app.event(event)
            self.clock.return_value = 101
            self.app.tick()
            talk.assert_not_called()
        self.assertEqual(self.app.state.character, 'chiikawa')
        self.assertFalse(self.app.menu)
        self.assertEqual(self.app.state.emotion, 'neutral')

        self.app.event('cancel')
        self.assertEqual(self.app.clean_until, 0)
        self.app.tick()
        self.assertEqual(self.app.state.emotion, 'neutral')
        self.tap()
        self.clock.return_value = 101.5
        self.app.tick()
        self.assertEqual(self.app.state.emotion, 'happy')

    def test_clean_countdown_renders_without_asset_and_expires(self):
        self.app.event('clean')
        self.clock.return_value = 100.25
        with patch('pocket_pi.app.ImageDraw.Draw') as draw:
            self.app.frame(0)
        self.assertIn('15초', draw.return_value.text.call_args.args[1])
        self.assertIn('취소', draw.return_value.text.call_args.args[1])

        self.clock.return_value = 115
        self.app.tick()
        self.assertEqual(self.app.clean_until, 0)
        self.assertEqual(self.app.state.emotion, 'neutral')
        self.app.event('menu')
        self.assertTrue(self.app.menu)
