import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from pocket_pi.app import App
from pocket_pi.display import TkDisplay
from pocket_pi.render import Renderer
from pocket_pi.settings import Settings, validate


class VisualSwitchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.app = App(Settings(Path(self.tmp.name)/'settings'), {}, {}, Renderer())
        self.addCleanup(self.app.close)
        self.display = object.__new__(TkDisplay)
        self.display.app = self.app
        self.display.closed = False
        self.display.three_d = None
        self.display.three_d_assets = None
        self.display.visual_notice = ''
        self.app.display_actions['visual_mode'] = self.display.toggle_visual_mode

    def test_ascii_favorites_follow_loaded_cache_and_exclude_retired_animation(self):
        self.app.settings.update(visual_mode='ascii')
        self.app.renderer.supported_ascii_motions = Mock(return_value=['blink', 'cleaning', 'turn'])
        self.assertEqual(self.app.available_motions('chiikawa'), ['blink', 'turn'])
        self.app.renderer.supported_ascii_motions.assert_called_once_with('chiikawa')
        self.assertEqual(self.app.available_motions('chiikawa', visual_mode='2d'), [])
        self.app.prefer_original_ascii = True
        self.app.original_ascii_character = None  # A covered browser no longer presents its frame.
        self.assertEqual(self.app.available_motions('chiikawa'), ['blink', 'hop', 'turn'])

    def test_legacy_default_enum_and_persisted_switch(self):
        self.assertEqual(validate({'character':'hachiware'})['visual_mode'], '2d')
        for invalid in ('web', None, 3, True):
            with self.assertRaises(ValueError): validate({'visual_mode':invalid})
        self.assertEqual(self.app.menu_keys[0], 'visual_mode')
        self.app.selected = 0
        self.app.change()
        self.assertEqual(Settings(self.app.settings.path).values['visual_mode'], 'ascii')
        self.app.change()
        self.assertEqual(Settings(self.app.settings.path).values['visual_mode'], '3d')
        self.assertEqual(self.app.generation, 0)
        self.assertFalse(self.display.dragging)

    def test_missing_assets_falls_back_without_cancelling_chat(self):
        self.app.settings.update(visual_mode='3d')
        self.assertFalse(self.display.update_three_d((908,580), True))
        self.assertEqual(Settings(self.app.settings.path).values['visual_mode'], '2d')
        self.assertIn('3D', self.display.visual_notice)
        self.assertEqual(self.app.generation, 0)

    def test_runtime_failure_closes_view_and_persists_recovery(self):
        self.app.settings.update(visual_mode='3d')
        view = Mock(error='WebGL context lost', ready=False)
        self.display.three_d = view
        self.assertFalse(self.display.update_three_d((908,580), True))
        view.close.assert_called_once()
        self.assertIsNone(self.display.three_d)
        self.assertEqual(self.app.settings.values['visual_mode'], '2d')

    def test_visual_state_excludes_dialogue_and_private_data(self):
        self.app.settings.update(visual_mode='3d')
        view = Mock(error='', ready=True)
        self.display.three_d = view
        self.app.state.message = 'private dialogue'
        self.assertTrue(self.display.update_three_d((908,580), True))
        snapshot = view.poll.call_args.args[0]
        self.assertEqual(set(snapshot), {'character','mood','action','action_id','sleeping','animation','active','cleaning','theme'})
        self.assertNotIn('private dialogue', str(snapshot))
        self.app.clean_until = 1
        self.assertFalse(self.display.update_three_d((908,580), True))
        self.assertFalse(view.poll.call_args.args[0]['active'])
        self.app.clean_until = 0
        self.app.menu = True
        self.assertFalse(self.display.update_three_d((640,480), False))
        self.assertFalse(self.display.update_three_d((908,580), True))

    def test_switch_back_closes_once_and_preserves_conversation(self):
        self.app.settings.update(visual_mode='3d')
        view = Mock()
        self.display.three_d = view
        self.app.chat_reply = 'retained'
        self.display.toggle_visual_mode()
        self.display.stop_three_d()
        view.close.assert_called_once()
        self.assertEqual(self.app.chat_reply, 'retained')
        self.assertEqual(self.app.settings.values['visual_mode'], '2d')

    def test_late_browser_event_ignored_after_switch(self):
        self.app.event = Mock()
        self.display.three_d_event('pointer_down', (160,120))
        self.app.event.assert_not_called()
        self.app.settings.update(visual_mode='3d')
        self.display.three_d_event('pointer_down', (160,120))
        self.app.event.assert_called_once_with('pointer_down', (160,120))

    def test_old_shared_favorite_migrates_and_ascii_edits_are_independent(self):
        import json
        path = self.app.settings.path
        path.write_text(json.dumps({'visual_mode': 'ascii', 'favorites': {'chiikawa': 'idle'}}))
        settings = Settings(path)
        self.assertEqual(settings.values['ascii_favorites'], {'chiikawa': 'idle'})
        self.app.settings = settings
        self.assertEqual(self.app.favorite_key, 'ascii_favorites')
        settings.update(ascii_favorites={'chiikawa': 'blink'})
        reloaded = Settings(path)
        self.assertEqual(reloaded.values['favorites'], {'chiikawa': 'idle'})
        self.assertEqual(reloaded.values['ascii_favorites'], {'chiikawa': 'blink'})

    def test_mode_specific_favorites_keep_original_selection(self):
        self.app.settings.update(favorites={'usagi':'motion_dance'}, visual_mode='3d')
        self.app.selected = self.app.menu_keys.index('favorite_select')
        self.app.change()
        self.assertEqual(self.app.available_motions(), ['wave','hop'])
        self.assertEqual(self.app.settings.values['three_d_favorites'], {'usagi':'wave'})
        self.assertEqual(self.app.settings.values['favorites'], {'usagi':'motion_dance'})
        self.app.play_favorite(100)
        self.assertEqual(self.app.state.emotion, 'wave')
        self.display.toggle_visual_mode()
        self.assertEqual(self.app.favorite_key, 'favorites')
        self.assertEqual(Settings(self.app.settings.path).values['favorites']['usagi'], 'motion_dance')

    def test_only_explicit_3d_actions_are_sent_with_occurrence(self):
        self.app.settings.update(visual_mode='3d')
        view = Mock(error='', ready=True)
        self.display.three_d = view
        for emotion, selection, action in [('happy', None, None), ('wave', None, None),
                                          ('hop', None, None), ('motion_hop', None, None),
                                          ('wave', 'wave', 'wave'), ('hop', 'hop', 'hop'),
                                          ('excited', 'excited', None)]:
            with self.subTest(emotion=emotion, selected=selection):
                self.app.state.emotion = emotion
                self.app.state.selected_motion = selection
                self.app.state.emotion_start = 50.25
                self.display.update_three_d((908,580), True)
                snapshot = view.poll.call_args.args[0]
                self.assertEqual(snapshot['action'], action)
                self.assertEqual(snapshot['action_id'], 50.25 if action else None)

    def test_renderer_cleanup_error_does_not_skip_app_close(self):
        self.display.three_d = Mock()
        self.display.three_d.close.side_effect = OSError('cleanup failed')
        self.display.root = Mock()
        self.display.after_id = None
        self.display.close()
        self.assertTrue(self.app.closed)
        self.display.root.destroy.assert_called_once()
        self.assertIn('종료', self.display.visual_notice)

    def test_browser_shortcuts_use_native_app_actions(self):
        self.app.settings.update(visual_mode='3d')
        self.display.root=Mock()
        self.display.root.attributes.return_value=True
        self.display.three_d_event('fullscreen')
        self.display.root.attributes.assert_called_with('-fullscreen',False)
        self.app.chat_status = 'thinking'
        self.display.three_d_event('escape')
        self.assertEqual(self.app.chat_status,'cancelled')
        self.display.text_request=Mock()
        self.display.three_d_event('chat')
        self.display.text_request.assert_not_called()
        self.display.root.after_idle.call_args.args[0]()
        self.display.text_request.assert_called_once()
        self.display.animation_request=Mock()
        self.display.three_d_event('animation_request')
        self.display.animation_request.assert_not_called()
        self.display.root.after_idle.call_args.args[0]()
        self.display.animation_request.assert_called_once()
        self.display.close=Mock()
        self.display.three_d_event('quit_app');self.display.close.assert_called_once()

    def test_screen_clean_hides_3d_and_resumes_same_character_on_cancel_or_expiry(self):
        self.app.settings.update(character='hachiware', visual_mode='3d')
        self.app.apply_settings()
        view = Mock(error=None, ready=True)
        self.display.three_d = view
        for end in ('cancel', 'expiry'):
            with self.subTest(end=end), patch('pocket_pi.app.time.monotonic', return_value=100) as clock:
                self.app.event('clean')
                self.assertEqual(self.app.clean_until, 115)
                self.assertEqual(self.app.state.emotion, 'neutral')
                self.assertFalse(self.display.update_three_d((908, 580), True))
                self.assertTrue(view.poll.call_args.args[0]['cleaning'])
                self.assertEqual(self.app.settings.values['visual_mode'], '3d')
                if end == 'cancel':
                    self.app.event('cancel')
                else:
                    clock.return_value = 115
                    self.app.tick()
                self.assertTrue(self.display.update_three_d((908, 580), True))
                self.assertFalse(view.poll.call_args.args[0]['cleaning'])
                self.assertEqual(view.poll.call_args.args[0]['character'], 'hachiware')


if __name__ == '__main__':
    unittest.main()
