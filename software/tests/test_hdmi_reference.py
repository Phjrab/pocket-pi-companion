import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from PIL import Image

from pocket_pi.app import App
from pocket_pi.display import TkDisplay
from pocket_pi.render import Renderer
from pocket_pi.settings import Settings


class ReferenceDisplayTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        settings = Settings(Path(temporary.name) / 'settings.json')
        settings.update(character='chiikawa', visual_mode='ascii')
        self.app = App(settings, {}, {}, Renderer())
        with patch('tkinter.Tk'), patch('tkinter.Canvas'):
            self.display = TkDisplay(self.app, three_d_assets='three-d', original_ascii_assets='original')
        self.addCleanup(self.display.close)
        self.display.touch_ui = Mock(active=True)
        self.display.touch_ui.current_sheet.return_value = None
        self.reference = Mock(ready=True, error=None, shutdown_complete=False)
        self.constructor = Mock(return_value=self.reference)
        module = SimpleNamespace(ReferenceView=self.constructor)
        modules = patch.dict('sys.modules', {'pocket_pi.reference_view': module})
        modules.start()
        self.addCleanup(modules.stop)
        self.size = (1232, 596)

    def update(self, large=True):
        return self.display.update_reference(self.size, large)

    def select(self, mode, character='chiikawa'):
        self.app.settings.update(visual_mode=mode, character=character)
        self.app.apply_settings()

    def test_starts_original_for_chiikawa_with_only_visual_state(self):
        self.app.chat_reply = 'private dialogue'
        self.assertTrue(self.update())
        self.assertTrue(self.display.reference_presenting)
        self.assertEqual(self.app.original_ascii_character, 'chiikawa')
        self.constructor.assert_called_once()
        self.assertEqual(self.constructor.call_args.args[:2], (self.display.canvas, 'original'))
        self.assertEqual(self.constructor.call_args.kwargs, {'character': 'chiikawa'})
        self.reference.start.assert_called_once()
        snapshot, width, height = self.reference.poll.call_args.args
        self.assertEqual(snapshot, {'character': 'chiikawa', 'presentation': 'companion', 'mood': 'idle',
                                    'sleeping': False, 'action': None, 'action_id': None, 'animation': True,
                                    'active': True, 'cleaning': False, 'theme': 'attic'})
        self.assertEqual((width, height), self.size)

    def test_original_mood_preserves_dialogue_priority_and_reply_has_a_lifetime(self):
        from pocket_pi.state import Mood
        state = self.app.state
        state.react('surprised', 10)
        self.assertEqual(self.display.reference_mood(), 'surprised')  # Authored emotion clip.
        state.mood = Mood.THINK
        self.assertEqual(self.display.reference_mood(), 'think')
        state.mood = Mood.IDLE
        self.app.chat_status = 'ready'
        state.message = self.app.chat_reply = '답변'
        state.react('happy', 14)
        self.assertEqual(self.display.reference_mood(), 'happy')  # A chosen reply emotion plays as authored.
        state.react('reply', 14)  # Replies without a chosen emotion fall back to the reply pose.
        self.assertEqual(self.display.reference_mood(), 'reply')
        state.message = '사용자 반응'
        self.assertEqual(self.display.reference_mood(), 'touch')
        state.tick(20)
        self.assertEqual(self.display.reference_mood(), 'idle')
        state.mood = Mood.TILT
        self.assertEqual(self.display.reference_mood(), 'surprise')
        self.app.sleeping = True
        self.assertEqual(self.display.reference_mood(), 'sleep')

    def test_retains_cached_ascii_after_reference_failure_without_relaunch_loop(self):
        self.reference.error = 'launch failed'
        self.assertFalse(self.update())
        self.assertFalse(self.update())
        self.reference.close.assert_called_once()
        self.constructor.assert_called_once()
        self.assertEqual(self.app.settings.values['visual_mode'], 'ascii')
        self.assertIsNone(self.app.original_ascii_character)
        self.assertIn('기본 표시', self.display.visual_notice)

    def test_waiting_and_modal_never_render_cached_character(self):
        self.display.touch_ui.refresh.return_value = True
        self.display.touch_ui.scene_size = self.size
        self.display.photo_factory = Mock()
        self.reference.ready = False
        self.display.photo = Mock()  # There may still be an image from 2D mode.
        with patch.object(self.app, 'frame') as frame:
            self.display.update()
            self.assertIsNone(self.app.original_ascii_character)
            self.assertIsNone(self.display.photo)
            self.display.canvas.itemconfigure.assert_any_call(self.display.image_id, image='')
            self.assertIn('준비', self.display.visual_notice)
            self.reference.ready = True
            self.display.update()
            self.assertEqual(self.app.original_ascii_character, 'chiikawa')
            self.display.ai_settings_dialog = Mock(closed=False)
            self.display.update()
            self.assertIn('잠시', self.display.visual_notice)
            self.assertIsNone(self.app.original_ascii_character)
            frame.assert_not_called()

    def test_frame_only_draws_fallback_after_failure_with_reason(self):
        self.display.touch_ui.refresh.return_value = True
        self.display.touch_ui.scene_size = self.size
        self.display.photo_factory = Mock()
        self.reference.error = 'Original ASCII Chromium exited'
        with patch.object(self.app, 'frame', return_value=Image.new('RGB', (320,240))) as frame:
            self.display.update()
            frame.assert_called_once()
            self.assertFalse(frame.call_args.kwargs.get('neutral_scene', False))
            self.assertIn('브라우저 창', self.display.visual_notice)
            self.assertIn('기본 표시', self.display.visual_notice)

    def test_omitted_original_path_reports_reason_before_using_fallback(self):
        self.display.original_ascii_assets = None
        self.assertFalse(self.update())
        self.assertTrue(self.display.reference_target())
        self.assertEqual(self.display.failed_reference_character, 'chiikawa')
        self.assertIn('자산 경로', self.display.visual_notice)
        self.constructor.assert_not_called()

    def test_handoff_keeps_neutral_until_replacement_can_start(self):
        self.display.touch_ui.refresh.return_value = True
        self.display.touch_ui.scene_size = self.size
        self.display.photo_factory = Mock()
        self.display.update()
        self.select('ascii', 'usagi')
        with patch.object(self.app, 'frame') as frame:
            self.display.update()
            self.assertIsNone(self.app.original_ascii_character)
            self.assertIn('준비', self.display.visual_notice)
            self.reference.close.assert_called_once()
            self.constructor.assert_called_once()
            frame.assert_not_called()

    def test_side_settings_keep_original_and_preserve_unsupported_saved_favorite(self):
        favorites = {'chiikawa': 'cached_motion', 'hachiware': 'hop', 'usagi': 'turn'}
        self.app.settings.update(ascii_favorites=favorites)
        self.assertTrue(self.update())
        self.display.dispatch_app_event('menu')
        self.assertEqual(self.app.original_ascii_character, 'chiikawa')
        with patch.object(self.app.renderer, 'supported_ascii_motions') as cache:
            self.assertEqual(self.app.available_motions(), ['blink', 'hop', 'turn'])
            self.app.event('favorite')
            cache.assert_not_called()
        self.assertTrue(self.update())
        self.assertEqual(self.reference.poll.call_args.args[0]['action'], 'blink')
        self.assertEqual(self.app.settings.values['ascii_favorites'], favorites)
        self.assertEqual(Settings(self.app.settings.path).values['ascii_favorites'], favorites)

    def test_chat_actions_and_compact_canvas_keep_reference_active(self):
        self.assertTrue(self.update())
        self.display.chat_dialog = Mock(closed=False, keyboard_visible=True)
        self.assertTrue(self.update())
        self.assertEqual(self.app.original_ascii_character, 'chiikawa')
        self.assertTrue(self.reference.poll.call_args.args[0]['active'])
        with patch.object(self.app, 'event') as event:
            self.display.reference_event('pointer_down', (100, 90))
            event.assert_called_once_with('pointer_down', (100, 90))
        self.display.chat_dialog.closed = True
        self.assertTrue(self.update(large=False))
        self.app.state.selected_motion = 'blink'
        self.app.state.emotion_start = 55.25
        self.assertTrue(self.update())
        self.assertEqual(self.reference.poll.call_args.args[0]['action'], 'blink')
        self.assertEqual(self.reference.poll.call_args.args[0]['action_id'], 55.25)
        self.app.state.selected_motion = None
        self.assertTrue(self.update())
        self.reference.close.assert_not_called()
        self.constructor.assert_called_once()

    def test_visible_reference_keeps_native_events_including_favorite(self):
        self.assertTrue(self.update())
        with patch.object(self.app, 'event') as event:
            self.display.reference_event('favorite')
            event.assert_called_once_with('favorite')
            event.reset_mock()
            self.display.reference_event('pointer_down', (100, 90))
            event.assert_called_once_with('pointer_down', (100, 90))

    def test_deferred_reference_chat_event_is_discarded_after_character_switch(self):
        self.assertTrue(self.update())
        with patch.object(self.display, 'text_request') as request:
            self.display.reference_event('chat')
            self.select('ascii', 'usagi')
            self.display.root.after_idle.call_args.args[0]()
            request.assert_not_called()

    def test_deferred_reference_chat_event_is_discarded_after_aba_switch(self):
        self.assertTrue(self.update())
        with patch.object(self.display, 'text_request') as request:
            self.display.reference_event('chat')
            self.select('ascii', 'usagi')
            self.select('ascii')
            self.display.root.after_idle.call_args.args[0]()
            request.assert_not_called()

    def test_replaced_host_callback_does_not_reach_current_character(self):
        self.assertTrue(self.update())
        obsolete = self.constructor.call_args.args[2]
        self.select('ascii', 'usagi')
        self.assertFalse(self.update())
        self.reference.shutdown_complete = True
        replacement = Mock(ready=True, error=None)
        self.constructor.return_value = replacement
        self.select('ascii')
        self.assertTrue(self.update())
        with patch.object(self.app, 'event') as event:
            obsolete('pointer_down', (100, 90))
            event.assert_not_called()
            self.constructor.call_args.args[2]('pointer_down', (100, 90))
            event.assert_called_once_with('pointer_down', (100, 90))

    def test_browser_pauses_before_native_dialog_construction(self):
        def verify_paused(*args, **kwargs):
            self.assertFalse(self.reference.poll.call_args.args[0]['active'])
            self.assertFalse(self.display.reference_presenting)
            return Mock(closed=False)

        self.app._text_chat_enabled = True
        self.assertTrue(self.update())
        with patch('pocket_pi.chat_ui.ChatDialog', return_value=Mock(closed=False)):
            self.display.open_chat()
        self.assertTrue(self.update())
        self.assertTrue(all(call.args[0]['active'] for call in self.reference.poll.call_args_list))
        self.display.chat_dialog.closed = True
        self.assertTrue(self.update())
        with patch('pocket_pi.chat_ui.AISettingsDialog', side_effect=verify_paused):
            self.display.open_ai_settings()
        self.display.ai_settings_dialog.closed = True
        self.assertTrue(self.update())
        def verify_simple_dialog(*args, **kwargs):
            verify_paused(*args, **kwargs)

        with patch('tkinter.simpledialog.askstring', side_effect=verify_simple_dialog):
            self.display.animation_request()

    def test_auxiliary_window_and_compact_menu_pause_view_while_side_settings_play(self):
        self.assertTrue(self.update())
        modal = Mock()
        modal.winfo_toplevel.return_value = modal
        self.display.toplevel_mapped(SimpleNamespace(widget=modal))
        self.assertFalse(self.reference.poll.call_args.args[0]['active'])
        self.assertFalse(self.update())
        self.display.toplevel_unmapped(SimpleNamespace(widget=modal))
        self.assertTrue(self.update())
        self.display.dispatch_app_event('menu')
        self.assertTrue(self.update())
        self.display.touch_ui.active = False
        self.assertFalse(self.update())

    def test_quick_action_dialog_replays_original_favorite_then_keeps_screen_clean(self):
        self.app.settings.update(ascii_favorites={'chiikawa': 'turn'})
        self.assertTrue(self.update())
        with patch('tkinter.simpledialog.askstring', return_value='즐겨찾기'):
            self.display.animation_request()
        self.assertTrue(self.update())
        self.assertEqual(self.reference.poll.call_args.args[0]['action'], 'turn')
        self.assertEqual(self.app.settings.values['ascii_favorites'], {'chiikawa': 'turn'})
        with patch('tkinter.simpledialog.askstring', return_value=' 화면   닦기 '):
            self.display.animation_request()
        self.assertGreater(self.app.clean_until, 0)

    def test_character_change_releases_reference_before_returning(self):
        self.assertTrue(self.update())
        previous = self.reference
        for character in ('hachiware', 'usagi', 'chiikawa'):
            with self.subTest(character=character):
                self.select('ascii', character)
                self.assertFalse(self.update())
                self.assertIsNone(self.app.original_ascii_character)
                previous.close.assert_called_once()
                previous.shutdown_complete = True
                new_view = Mock(ready=True, error=None, shutdown_complete=False)
                self.constructor.return_value = new_view
                self.assertTrue(self.update())
                self.assertEqual(self.constructor.call_args.kwargs, {'character': character})
                self.assertEqual(new_view.poll.call_args.args[0]['character'], character)
                self.assertEqual(self.app.original_ascii_character, character)
                previous = new_view
        self.assertEqual(self.constructor.call_count, 4)

    def test_character_specific_reference_failure_keeps_character_and_next_can_start(self):
        self.select('ascii', 'hachiware')
        self.reference.error = 'source unavailable'
        self.assertFalse(self.update())
        self.assertEqual(self.app.state.character, 'hachiware')
        self.assertEqual(self.app.settings.values['visual_mode'], 'ascii')
        self.assertIn('기본 표시', self.display.visual_notice)
        self.reference.shutdown_complete = True
        self.constructor.return_value = Mock(ready=True, error=None)
        self.select('ascii', 'usagi')
        self.assertTrue(self.update())
        self.assertEqual(self.app.original_ascii_character, 'usagi')
        self.assertEqual(self.display.visual_notice, '')

    def test_switch_waits_for_browser_exit_in_both_directions(self):
        three_d = Mock(ready=True, error=None, shutdown_complete=False)
        self.assertTrue(self.update())
        self.select('3d')
        with patch('pocket_pi.three_d.ThreeDView', return_value=three_d) as make_three_d:
            self.assertFalse(self.display.update_three_d(self.size, True))
            make_three_d.assert_not_called()
            self.reference.close.assert_called_once()
            self.reference.shutdown_complete = True
            self.assertTrue(self.display.update_three_d(self.size, True))
            make_three_d.assert_called_once()
        self.select('ascii')
        self.assertFalse(self.display.update_three_d(self.size, True))
        self.assertFalse(self.update())
        three_d.close.assert_called_once()
        self.constructor.assert_called_once()
        three_d.shutdown_complete = True
        self.assertTrue(self.update())
        self.assertEqual(self.constructor.call_count, 2)
