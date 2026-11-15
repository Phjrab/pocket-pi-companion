import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from pocket_pi.app import App
from pocket_pi.display import TkDisplay, Viewport
from pocket_pi.hdmi_ui import TouchUI, layout, NAMES
from pocket_pi.state import CHARACTERS
from pocket_pi.render import Renderer
from pocket_pi.settings import Settings


class NativeTouchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.app = App(Settings(Path(self.tmp.name)/'settings'), {}, {}, Renderer())
        self.addCleanup(self.app.close)
        self.display = Mock(app=self.app, root=Mock(), canvas=Mock(), dragging=False)
        def widget(*args, **kwargs):
            result = Mock()
            result.winfo_children.return_value = []
            return result
        for name in ('Frame', 'Label', 'Button'):
            p = patch('pocket_pi.hdmi_ui.tk.'+name, side_effect=widget)
            setattr(self, name, p.start())
            self.addCleanup(p.stop)
        p = patch('pocket_pi.hdmi_ui.tkfont.families', return_value=('Noto Sans CJK KR',))
        p.start(); self.addCleanup(p.stop)
        self.ui = TouchUI(self.display)

    def test_native_geometry_and_compact_fallback(self):
        self.assertEqual(layout(1280,800)['scene'], (24,100,908,580))
        self.assertTrue(self.ui.refresh(1280,800))
        self.display.canvas.place.assert_called_with(x=24,y=100,width=908,height=580)
        v=Viewport.fit(*self.ui.scene_size)
        self.assertEqual(v.point(v.x+v.width/2,v.y+v.height/2), (160,120))
        self.assertIsNone(v.point(0,10))
        self.assertTrue(self.app.native_scene)
        self.assertFalse(self.ui.refresh(800,600))
        self.assertFalse(self.app.native_scene)
        self.display.canvas.pack.assert_called_with(fill='both',expand=True)
        self.assertIsNone(layout(1280,640))
        # Each button's container has a fixed minimum touch height.
        self.assertTrue(all(c.kwargs['height']>=56 for c in self.Frame.call_args_list if 'height' in c.kwargs))

    def test_native_controls_labels_and_character_change(self):
        self.ui.refresh(1280,800)
        labels=[c.kwargs['text'] for c in self.Button.call_args_list]
        self.assertIn('음성 데모 · 모의 대화',labels)
        self.assertIn('앱 종료',labels)
        self.assertIn('전체화면 전환',labels)
        choose=next(c.kwargs['command'] for c in self.Button.call_args_list if c.kwargs['text']=='스피키')
        choose()
        self.assertEqual(self.app.state.character,'speaki')
        self.assertEqual(Settings(self.app.settings.path).values['character'],'speaki')
        self.ui.refresh(1280,800)
        self.assertIn('스피키',self.ui.title.configure.call_args.kwargs['text'])

    def test_settings_pagination_and_scene_does_not_receive_menu_taps(self):
        self.app.display_actions={'windowed':Mock(),'quit_app':Mock()}
        self.app.menu=True
        self.ui.refresh(1280,800)
        self.ui.next_page();self.ui.refresh(1280,800)
        self.assertEqual(self.app.selected,6)
        self.ui.next_page();self.ui.refresh(1280,800)
        self.assertEqual(self.app.selected,12)
        self.assertIn('quit_app',self.ui.buttons)
        self.ui.setting('quit_app')
        self.app.display_actions['quit_app'].assert_called_once()
        display=object.__new__(TkDisplay)
        display.touch_ui=self.ui;display.app=self.app
        display.viewport=Viewport.fit(908,580);display.dragging=False
        with patch.object(self.app,'event') as event:
            display.pointer('pointer_down',Mock(x=400,y=300))
            event.assert_not_called()
        self.ui.next_page();self.ui.refresh(1280,800)
        self.assertEqual(self.app.selected,0)

    def test_scene_only_omits_bitmap_menu_and_caption(self):
        self.app.menu=True
        image=self.app.frame(0,scene_only=True)
        self.assertEqual(image.getpixel((300,10)),(21,34,53))
        self.assertTrue(self.app.menu)
        self.app.menu=False;self.app.native_scene=True
        self.app.event('tap',(300,10))
        self.assertFalse(self.app.menu)

    def test_native_focus_does_not_run_toplevel_shortcuts(self):
        display=object.__new__(TkDisplay)
        display.root=Mock()
        for widget_class in ('Button','Entry','Text','TButton','TCombobox'):
            with self.subTest(widget_class=widget_class):
                display.root.focus_get.return_value.winfo_class.return_value=widget_class
                callback=Mock()
                self.assertIsNone(display.shortcut(callback))
                callback.assert_not_called()
        for widget_class in ('Tk','Canvas'):
            display.root.focus_get.return_value.winfo_class.return_value=widget_class
            callback=Mock()
            self.assertEqual(display.shortcut(callback),'break')
            callback.assert_called_once()

    def test_space_on_setting_button_changes_only_once(self):
        self.app.menu=True
        self.app.selected=self.app.menu_keys.index('volume')
        self.app.change()  # Button class activation happens before root binding.
        display=object.__new__(TkDisplay)
        display.root=Mock()
        display.root.focus_get.return_value.winfo_class.return_value='Button'
        display.shortcut(lambda:self.app.event('listen'))
        self.assertEqual(self.app.settings.values['volume'],70)

    def test_bound_shortcuts_respect_native_focus_and_keep_safety_keys(self):
        root=Mock()
        root.focus_get.return_value.winfo_class.return_value='Button'
        with patch('tkinter.Tk',return_value=root),patch('tkinter.Canvas'):
            display=TkDisplay(self.app)
        bindings={c.args[0]:c.args[1] for c in root.bind.call_args_list}
        with patch.object(self.app,'event') as event,patch.object(display,'text_request') as dialog:
            for key in ('<space>','<Tab>','m','f','c','<Return>','t','d','l'):
                bindings[key](None)
            event.assert_not_called()
            dialog.assert_not_called()
            bindings['<Escape>'](None)
            event.assert_called_once_with('cancel')
            bindings['<F11>'](None)
        bindings['<Control-q>'](None)
        self.assertTrue(display.closed)
        self.assertTrue(self.app.closed)

    def test_all_five_bound_buttons_persist_and_restore(self):
        self.ui.refresh(1280, 800)
        self.assertEqual(tuple(self.ui.buttons), CHARACTERS)
        for character in CHARACTERS:
            command = next(c.kwargs['command'] for c in self.Button.call_args_list
                           if c.kwargs['text'] == NAMES[character])
            command()
            self.assertEqual(self.app.state.character, character)
            restored = App(Settings(self.app.settings.path), {}, {}, Renderer())
            try:
                self.assertEqual(restored.state.character, character)
            finally:
                restored.close()

    def test_sleep_wakes_and_cleaning_blocks_selection(self):
        self.app.sleeping = True
        self.ui.choose('hachiware')
        self.assertFalse(self.app.sleeping)
        self.assertEqual(self.app.state.character, 'hachiware')
        self.app.clean_until = 99999999999
        self.ui.choose('kurimanju')
        self.assertEqual(self.app.state.character, 'hachiware')

    def test_unchanged_refresh_skips_tk_updates_and_resize_repositions(self):
        self.ui.refresh(1280, 800)
        widgets = [self.ui.header, self.ui.panel, self.ui.caption, self.display.canvas]
        for widget in widgets:
            widget.place.reset_mock()
        self.ui.title.configure.reset_mock()
        self.ui.caption.configure.reset_mock()
        for button in self.ui.buttons.values():
            button.configure.reset_mock()
        self.ui.refresh(1280, 800)
        for widget in widgets:
            widget.place.assert_not_called()
        self.ui.title.configure.assert_not_called()
        self.ui.caption.configure.assert_not_called()
        for button in self.ui.buttons.values():
            button.configure.assert_not_called()
        self.ui.refresh(960, 720)
        for widget in widgets:
            widget.place.assert_called_once()
        self.ui.caption.configure.assert_called_once_with(wraplength=552)
        self.ui.refresh(800, 600)
        for widget in widgets[:3]:
            widget.place_forget.reset_mock()
        self.ui.refresh(800, 600)
        for widget in widgets[:3]:
            widget.place_forget.assert_not_called()
        for widget in widgets:
            widget.place.reset_mock()
        self.ui.refresh(960, 720)
        for widget in widgets:
            widget.place.assert_called_once()

    def test_changed_values_and_rebuilt_buttons_are_applied(self):
        from pocket_pi.state import Mood
        self.ui.refresh(1280, 800)
        old = self.ui.buttons
        self.ui.choose('hachiware')
        self.ui.refresh(1280, 800)
        self.assertIn('하치와레', self.ui.title.configure.call_args.kwargs['text'])
        self.assertEqual(old['hachiware'].configure.call_args.kwargs['bg'], '#96c7ed')
        self.assertEqual(old['usagi'].configure.call_args.kwargs['bg'], '#2b405b')
        self.app.state.mood = Mood.SPEAK
        self.app.state.message = '안녕하세요'
        self.ui.refresh(1280, 800)
        self.assertEqual(self.ui.caption.configure.call_args.kwargs['text'], '안녕하세요')
        with patch('pocket_pi.hdmi_ui.time.monotonic', return_value=100) as clock:
            self.app.clean_until = 115
            self.ui.refresh(1280, 800)
            self.assertIn('16초', self.ui.caption.configure.call_args.kwargs['text'])
            self.ui.caption.configure.reset_mock()
            self.ui.refresh(1280, 800)
            self.ui.caption.configure.assert_not_called()
            clock.return_value = 101
            self.ui.refresh(1280, 800)
            self.assertIn('15초', self.ui.caption.configure.call_args.kwargs['text'])
        self.app.clean_until = 0
        self.app.menu = True
        self.ui.refresh(1280, 800)
        volume = self.ui.buttons['volume']
        self.assertIn('60', volume.configure.call_args.kwargs['text'])
        self.app.settings.update(volume=70)
        self.ui.refresh(1280, 800)
        self.assertIn('70', volume.configure.call_args.kwargs['text'])
        self.ui.next_page()
        self.ui.refresh(1280, 800)
        self.assertIn('reaction', self.ui.buttons)
        self.app.menu = False
        self.ui.refresh(1280, 800)
        self.assertIsNot(self.ui.buttons['hachiware'], old['hachiware'])
        self.assertEqual(self.ui.buttons['hachiware'].configure.call_args.kwargs['bg'], '#96c7ed')
