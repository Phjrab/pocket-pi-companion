import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from pocket_pi.app import App
from pocket_pi.display import TkDisplay, Viewport
from pocket_pi.hdmi_ui import TouchUI, layout, NAMES, dialogue_status
from pocket_pi.state import Mood
from pocket_pi.render import Renderer
from pocket_pi.settings import Settings
from pocket_pi.themes import THEME_LABELS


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
            result.winfo_reqheight.return_value = 24
            return result
        for name in ('Frame', 'Label', 'Button', 'Canvas', 'Scrollbar'):
            p = patch('pocket_pi.hdmi_ui.tk.'+name, side_effect=widget)
            setattr(self, name, p.start())
            self.addCleanup(p.stop)
        p = patch('pocket_pi.hdmi_ui.tkfont.families', return_value=('Noto Sans CJK KR',))
        p.start(); self.addCleanup(p.stop)
        self.ui = TouchUI(self.display)

    def test_native_geometry_and_compact_fallback(self):
        for width, height in ((1280,800),(960,720),(800,600)):
            with self.subTest(size=(width,height)):
                geometry=layout(width,height)
                self.assertTrue(self.ui.refresh(width,height))
                for x,y,w,h in geometry.values():
                    self.assertTrue(0<=x<x+w<=width and 0<=y<y+h<=height)
                v=Viewport.fit(*self.ui.scene_size)
                self.assertEqual(v.point(v.x+v.width/2,v.y+v.height/2), (160,120))
                self.assertIsNone(v.point(0,10))
                self.assertTrue(self.app.native_scene)
        self.assertFalse(self.ui.refresh(640,480))
        self.assertFalse(self.app.native_scene)
        self.display.canvas.place.assert_called_with(x=0,y=0,relwidth=0,relheight=0,width=640,height=480)
        self.display.canvas.place_forget.assert_not_called()
        self.assertIsNone(layout(1280,338))
        self.assertTrue(all(c.kwargs['height']>=56 for c in self.Frame.call_args_list if 'height' in c.kwargs))

    def test_home_has_only_primary_controls_and_routes_to_existing_actions(self):
        self.ui.refresh(1280,800)
        self.assertEqual(tuple(self.ui.primary), ('chat','reactions','characters','settings'))
        self.assertFalse(self.ui.buttons)
        self.assertFalse(self.ui.context_visible)
        self.assertEqual([c.kwargs['text'] for c in self.Button.call_args_list if c.kwargs['text'] != '접기'][-4:],
                         ['대화','반응','캐릭터','설정'])
        self.ui.conversation()
        self.ui.refresh(1280,800)
        self.assertIn('voice_demo',self.ui.buttons)
        self.assertIn('ai_settings',self.ui.buttons)
        self.ui.show('connections')
        self.ui.refresh(1280,800)
        self.assertIn('마이크·스피커 · 음성 대화에 사용 안 함',self.ui.connection_summary())
        self.assertIn('센서 · 사용 안 함',self.ui.connection_summary())
        self.ui.show('reactions')
        self.ui.refresh(1280,800)
        self.assertIn('favorite_play',self.ui.buttons)
        self.assertIn('favorite_select',self.ui.buttons)
        self.ui.run_reaction('emotion_demo')
        self.assertEqual(self.app.state.emotion,'happy')
        self.assertEqual(self.ui.current_sheet(), 'reactions')

    def test_side_navigation_keeps_request_and_reserves_right_hand_space(self):
        self.app.chat_status = 'thinking'
        self.app.chat_panel_open = True
        self.display.chat_dialog.close.side_effect = lambda: setattr(self.app, 'chat_panel_open', False)
        generation = self.app.generation
        for sheet in ('reactions', 'characters', 'settings', 'connections'):
            if sheet == 'settings':
                self.ui.open_settings()
            else:
                self.ui.show(sheet)
            for width, height in ((1280,800), (800,600), (640,480), (320,240)):
                self.assertTrue(self.ui.refresh(width, height))
                self.assertTrue(self.app.control_panel_open)
                self.assertEqual(self.ui.current_sheet(), sheet)
                x, _, w, _ = self.ui.geometry['scene']
                dx, dy, dw, dh = self.ui.drawer_box
                self.assertLessEqual(x+w, dx)
                self.assertLessEqual(dx+dw, width)
                self.assertLessEqual(dy+dh, height)
                self.assertIn('dismiss', self.ui.buttons)
        self.display.chat_dialog.close.assert_called_once()
        self.assertEqual(self.app.chat_status, 'thinking')
        self.assertEqual(self.app.generation, generation)
        self.display.pause_browser_display.assert_not_called()
        self.ui.dismiss()
        self.assertFalse(self.app.control_panel_open)
        self.assertFalse(self.ui.refresh(640,480))
        self.ui.open_settings()
        self.assertTrue(self.ui.refresh(640,480))
        self.assertEqual(self.ui.current_sheet(), 'settings')

    def test_reaction_play_and_settings_access_do_not_cancel_or_repeat(self):
        self.ui.refresh(800,600)
        self.ui.show('reactions')
        self.ui.refresh(800,600)
        with patch.object(self.app, 'cancel') as cancel, patch.object(self.app, 'play_favorite') as play:
            self.ui.run_reaction('favorite_play')
            self.ui.refresh(800,600)
            self.ui.refresh(800,600)
            play.assert_called_once()
            self.assertEqual(self.ui.current_sheet(),'reactions')
            self.ui.open_settings()
            self.ui.setting('emotion_demo')
            self.assertEqual(self.ui.current_sheet(),'settings')
            cancel.assert_not_called()

    def test_reference_names_source_without_claiming_loop_and_keeps_favorites(self):
        self.display.reference_target.return_value = True
        self.display.reference_presenting = True
        self.app.sleeping = True
        self.ui.refresh(1280, 800)
        title = self.ui.title.configure.call_args.kwargs['text']
        self.assertIn('원본 ASCII', title)
        self.assertIn('휴식 중', title)
        self.assertNotIn('루프', title)
        self.app.sleeping = False
        self.ui.show('reactions')
        self.ui.refresh(1280, 800)
        self.assertIn('settings', self.ui.buttons)
        self.assertIn('favorite_play', self.ui.buttons)
        self.assertIn('favorite_select', self.ui.buttons)
        self.assertNotIn('emotion_demo', self.ui.buttons)
        self.display.reference_target.return_value = False
        self.ui.refresh(1280, 800)
        self.assertIn('emotion_demo', self.ui.buttons)

    def test_voice_demo_and_text_request_statuses_are_distinct(self):
        self.app.state.mood=Mood.SPEAK
        self.assertEqual(dialogue_status(self.app),'음성 데모 · 말하기')
        self.app.chat_status='thinking'
        self.assertEqual(dialogue_status(self.app),'생각 중')
        self.app.chat_status='idle'
        self.app.config['voice']={'enabled':True}
        self.assertEqual(dialogue_status(self.app),'말하는 중')
        self.app.state.mood=Mood.IDLE
        self.assertEqual(dialogue_status(self.app),'준비')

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

    def test_native_2d_frame_receives_fitted_viewport_size(self):
        from PIL import Image
        with patch('tkinter.Tk'), patch('tkinter.Canvas'):
            display = TkDisplay(self.app)
        display.touch_ui = Mock(scene_size=layout(1280,800)['scene'][2:])
        display.touch_ui.refresh.return_value = True
        display.photo_factory = Mock()
        with patch.object(self.app, 'frame', return_value=Image.new('RGB',(320,240))) as frame:
            display.update()
        self.assertEqual(frame.call_args.kwargs, {'scene_only': True,
                         'output_size': (display.viewport.width, display.viewport.height)})

    def test_scene_only_omits_bitmap_menu_and_caption(self):
        self.app.set_theme('classic')  # Plain background; the attic default paints a scene here.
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

    def test_text_event_widget_protects_input_when_focus_has_already_changed(self):
        display = object.__new__(TkDisplay)
        display.root = Mock()
        display.root.focus_get.return_value.winfo_class.return_value = 'Canvas'
        shortcut = Mock()
        for widget_class in ('Entry', 'Text'):
            event = Mock()
            event.widget.winfo_class.return_value = widget_class
            self.assertIsNone(display.shortcut(shortcut, event))
        shortcut.assert_not_called()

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

    def test_only_three_product_characters_are_selectable_and_restore(self):
        self.ui.show('characters')
        self.ui.refresh(1280, 800)
        self.assertEqual(tuple(self.ui.buttons), ('chiikawa', 'hachiware', 'usagi', *THEME_LABELS, 'dismiss'))
        for character in ('chiikawa', 'hachiware', 'usagi'):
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
        self.ui.choose('usagi')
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
        self.ui.caption.configure.assert_called_once_with(wraplength=880)
        self.ui.refresh(640,480)
        for widget in widgets[:3]:
            widget.place_forget.reset_mock()
        self.ui.refresh(640,480)
        for widget in widgets[:3]:
            widget.place_forget.assert_not_called()
        for widget in widgets:
            widget.place.reset_mock()
        self.ui.refresh(960,720)
        for widget in widgets:
            widget.place.assert_called_once()

    def test_changed_values_and_rebuilt_buttons_are_applied(self):
        self.ui.show('characters')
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
        self.assertIn('미리 보고', self.ui.caption.configure.call_args.kwargs['text'])
        self.assertTrue(self.ui.context_visible)
        with patch('pocket_pi.hdmi_ui.time.monotonic', return_value=100) as clock:
            self.app.clean_until = 115
            self.ui.refresh(1280, 800)
            self.assertIn('15초', self.ui.caption.configure.call_args.kwargs['text'])
            self.ui.caption.configure.reset_mock()
            self.ui.refresh(1280, 800)
            self.ui.caption.configure.assert_not_called()
            clock.return_value = 101
            self.ui.refresh(1280, 800)
            self.assertIn('14초', self.ui.caption.configure.call_args.kwargs['text'])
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
