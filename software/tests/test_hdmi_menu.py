import json
import tempfile
import unittest
import types
from pathlib import Path
from unittest.mock import Mock, patch

from pocket_pi.app import App, MENU_NEXT_RECT
from pocket_pi.render import Renderer
from pocket_pi.settings import Settings
from pocket_pi.state import Companion
from pocket_pi.display import TkDisplay, Viewport


class HDMIMenuTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.app = App(Settings(self.root/'settings.json'), {}, {}, Renderer())
        self.addCleanup(self.app.close)

    def click(self, pos):
        self.app.event('pointer_down', pos)
        self.app.event('pointer_up', pos)

    def test_visible_arrow_rectangle_advances_and_wraps(self):
        self.app.menu = True
        with patch('pocket_pi.app.ImageDraw.Draw') as draw:
            self.app.frame(0)
        self.assertTrue(any(c.args[0] == MENU_NEXT_RECT
                            for c in draw.return_value.rounded_rectangle.call_args_list))
        x0, y0, x1, y1 = MENU_NEXT_RECT
        center = ((x0+x1)//2, (y0+y1)//2)
        self.click(center)
        self.assertEqual(self.app.selected, 8)
        self.assertTrue(self.app.menu)
        self.click(center)
        self.assertEqual(self.app.selected, 0)
        self.click((30, 18))
        self.assertFalse(self.app.menu)

    def test_rapid_same_and_adjacent_rows_are_independent(self):
        self.app.menu = True
        with patch('pocket_pi.app.time.monotonic', return_value=100):
            self.click((100, 70))
            self.click((100, 70))
            self.click((100, 91))
            self.app.tick()
        self.assertEqual(self.app.settings.values['volume'], 80)
        self.assertEqual(self.app.settings.values['brightness'], 80)
        self.assertIsNone(self.app.gestures.pending)
        self.assertEqual(Settings(self.root/'settings.json').values['volume'], 80)

    def test_menu_drag_and_cancel_do_not_activate_row(self):
        self.app.menu = True
        self.app.event('pointer_down', (100, 70))
        self.app.event('pointer_move', (200, 70))
        self.app.event('pointer_up', (100, 70))
        self.assertEqual(self.app.settings.values['volume'], 60)
        self.app.event('pointer_down', (100, 70))
        self.app.event('cancel')
        self.app.event('menu')
        self.app.event('pointer_up', (100, 70))
        self.assertEqual(self.app.settings.values['volume'], 60)

    def test_touch_only_windowed_and_quit_through_hdmi_viewport(self):
        root = Mock()
        with patch('tkinter.Tk', return_value=root), patch('tkinter.Canvas'):
            display = TkDisplay(self.app, fullscreen=True)
        display.viewport = Viewport.fit(1920, 1080)

        def touch(x, y):
            event = types.SimpleNamespace(x=240+x*4.5, y=y*4.5)
            display.pointer('pointer_down', event)
            display.pointer('pointer_up', event)

        with patch('pocket_pi.app.time.monotonic', return_value=100) as clock:
            touch(304, 15)
            clock.return_value=100.4
            self.app.tick()
            self.assertTrue(self.app.menu)
            touch(294, 18)
            self.assertEqual(self.app.selected, 8)
            with patch('pocket_pi.app.ImageDraw.Draw') as draw:
                self.app.frame(0)
            labels=[c.args[1] for c in draw.return_value.text.call_args_list]
            self.assertTrue(any('WINDOWED' in label for label in labels))
            self.assertTrue(any('QUIT APP' in label for label in labels))
            for key in ('windowed', 'quit_app'):
                index=self.app.menu_keys.index(key)
                touch(100, 50+(index%8)*21)
                if key=='windowed':
                    root.attributes.assert_called_with('-fullscreen', False)
                    self.assertFalse(self.app.closed)
            self.assertTrue(self.app.closed)
            root.destroy.assert_called_once()

    def test_display_actions_are_absent_from_legacy_menu(self):
        from pocket_pi.app import MENU_KEYS
        self.assertEqual(self.app.menu_keys, MENU_KEYS)
        self.assertNotIn('windowed', self.app.menu_keys)
        self.assertNotIn('quit_app', self.app.menu_keys)

    def test_display_menu_wrap_and_empty_row(self):
        self.app.display_actions={'windowed': Mock(), 'quit_app': Mock()}
        self.app.menu=True
        self.click((294,18))
        self.assertEqual(self.app.selected,8)
        self.click((100,197))  # second-page eighth row is empty
        for callback in self.app.display_actions.values():callback.assert_not_called()
        self.click((294,18))
        self.assertEqual(self.app.selected,0)

    def test_release_on_another_menu_target_does_not_activate(self):
        cases=[((100,155),(100,176)),  # WINDOWED -> QUIT APP
               ((100,176),(100,155)),
               ((100,70),(100,91)),
               ((270,18),(274,18)),  # close -> next, only four pixels
               ((274,18),(270,18)),
               ((100,34),(100,40))]  # header -> first row
        self.app.display_actions={'windowed': Mock(), 'quit_app': Mock()}
        for down,up in cases:
            with self.subTest(down=down,up=up):
                self.app.menu=True;self.app.selected=8
                before=dict(self.app.settings.values)
                self.app.event('pointer_down',down)
                self.app.event('pointer_up',up)
                self.assertTrue(self.app.menu)
                self.assertEqual(self.app.selected,8)
                self.assertEqual(self.app.settings.values,before)
                self.assertFalse(self.app.closed)
                for callback in self.app.display_actions.values():callback.assert_not_called()

    def test_crossing_to_another_row_and_returning_cancels_click(self):
        self.app.display_actions={'windowed': Mock(), 'quit_app': Mock()}
        self.app.menu=True;self.app.selected=8
        self.app.event('pointer_down',(100,176))
        self.app.event('pointer_move',(100,155))
        self.app.event('pointer_up',(100,176))
        self.app.display_actions['quit_app'].assert_not_called()

    def manifest(self, spec):
        directory = self.root/'assets/usagi'
        directory.mkdir(parents=True, exist_ok=True)
        (directory/'animation.json').write_text(json.dumps({'states': {'idle': spec}}))
        return Renderer(directory.parent)

    def test_missing_single_and_sequence_frames_show_text(self):
        for frames in (['absent.png'], ['absent.png', 'other.png']):
            with self.subTest(frames=frames):
                renderer = self.manifest({'frames': frames})
                with patch('pocket_pi.render.ImageDraw.Draw') as draw:
                    renderer.draw(Companion())
                self.assertTrue(renderer.missing_asset)
                self.assertTrue(any(c.args[1] == '캐릭터 파일 누락'
                                    for c in draw.return_value.text.call_args_list))

    def test_missing_file_does_not_hide_unsafe_or_invalid_manifest(self):
        renderer = self.manifest({'frames': ['absent.png', '../../../escape.png']})
        with self.assertRaisesRegex(ValueError, 'escapes root'):
            renderer.draw(Companion())
        renderer = self.manifest({'frames': ['absent.png'], 'frame_ms': 1})
        with self.assertRaisesRegex(ValueError, 'frame duration'):
            renderer.draw(Companion())
        renderer = self.manifest({'frames': ['absent.png']})
        (self.root/'assets/usagi/animation.json').write_text('{broken')
        with self.assertRaises(json.JSONDecodeError):
            renderer.draw(Companion())
