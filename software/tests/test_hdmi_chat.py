import queue
import subprocess
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from pocket_pi.chat_ui import ChatDialog, AISettingsDialog, SessionKeyboard, keyboard_command, dialog_geometry
from pocket_pi.chat_provider import DEFAULT_OPENAI_MODEL
from pocket_pi.display import TkDisplay
from pocket_pi.memory import ConversationMemory


class ChatUITests(unittest.TestCase):
    def setUp(self):
        self.app=SimpleNamespace(state=SimpleNamespace(character='usagi'),
            config={}, settings=SimpleNamespace(values={'dialogue': True}), thread=None,
            menu=False, clean_until=0, sleeping=False,
            memories={c:ConversationMemory() for c in ('usagi','hachiware')}, chat_status='idle',
            chat_prompt='',chat_reply='',chat_error='',submit_text=Mock(return_value=True),event=Mock(),cancel=Mock())
        self.display=Mock(app=self.app,touch_ui=None,chat_drafts={},closed=False,session_keyboard=None)
        self.display.root.winfo_screenwidth.return_value=1280
        self.display.root.winfo_screenheight.return_value=800
        for name in ('Toplevel','Frame','Label','Text','Scrollbar','Button'):
            p=patch('pocket_pi.chat_ui.tk.'+name)
            setattr(self,name,p.start());self.addCleanup(p.stop)
        def text_widget(*args, **kwargs):
            widget = Mock()
            widget.yview.return_value = (0, 1)
            widget.tag_ranges.return_value = ()
            return widget
        self.Text.side_effect = text_widget
        self.Frame.side_effect = lambda *args, **kwargs: Mock()
        self.Button.side_effect = lambda *args, **kwargs: Mock()
        self.display.root.tk.getboolean.side_effect = bool
        self.dialog=ChatDialog(self.display)
        self.addCleanup(self.dialog.close)

    def test_send_is_async_acceptance_and_return_is_consumed(self):
        self.dialog.input.get.return_value='  안녕  '
        self.assertEqual(self.dialog.send(),'break')
        self.app.submit_text.assert_called_once_with('안녕')
        self.dialog.input.delete.assert_called_once()
        self.app.submit_text.return_value=False
        self.dialog.input.delete.reset_mock()
        self.dialog.send()
        self.dialog.input.delete.assert_not_called()

    def voice_dialog(self):
        self.dialog.close()
        self.app.config['voice'] = {'enabled': True}
        self.dialog = ChatDialog(self.display)
        self.addCleanup(self.dialog.close)
        return self.dialog

    def test_mic_starts_one_voice_turn_keeps_panel_open_and_preserves_draft(self):
        dialog = self.voice_dialog()
        self.app.event.side_effect = lambda _: setattr(self.app, 'thread', Mock())
        dialog.input.get.return_value = '작성 중인 메시지'
        dialog.input.delete.reset_mock()
        dialog.start_voice()
        dialog.start_voice()  # Worker is active before it posts listening.
        dialog.send()
        self.app.event.assert_called_once_with('listen')
        self.app.submit_text.assert_not_called()
        dialog.input.delete.assert_not_called()
        dialog.mic_button.configure.assert_called_with(state='disabled')
        dialog.cancel_button.configure.assert_called_with(state='normal')
        self.assertTrue(self.app.chat_panel_open)
        for status in ('listening', 'transcribing', 'thinking', 'speaking'):
            self.app.chat_status = status
            dialog.poll()
            dialog.start_voice()
        self.app.event.assert_called_once_with('listen')
        self.app.chat_status = 'ready'
        dialog.poll()
        dialog.mic_button.configure.assert_called_with(state='disabled')
        self.app.thread = None
        dialog.poll()
        dialog.mic_button.configure.assert_called_with(state='normal')

    def test_mic_requires_real_voice_and_app_available(self):
        self.assertIsNone(self.dialog.mic_button)
        self.dialog.start_voice()
        self.app.event.assert_not_called()
        dialog = self.voice_dialog()
        for name in ('menu', 'clean_until', 'sleeping'):
            setattr(self.app, name, True)
            dialog.poll()
            dialog.start_voice()
            dialog.mic_button.configure.assert_called_with(state='disabled')
            setattr(self.app, name, False)
        self.app.settings.values['dialogue'] = False
        dialog.poll()
        dialog.start_voice()
        self.app.event.assert_not_called()

    def test_mic_actions_fit_two_rows_in_a_narrow_panel(self):
        dialog = self.voice_dialog()
        dialog.layout_actions(156)
        dialog.actions.configure.assert_called_with(height=88)
        dialog.mic_button.grid.assert_called_with(row=0, column=1, sticky='nsew', padx=1)
        dialog.send_button.grid.assert_called_with(row=1, column=1, sticky='nsew', padx=1)
        dialog.layout_actions(262)
        dialog.actions.configure.assert_called_with(height=44)
        dialog.send_button.grid.assert_called_with(row=0, column=3, sticky='nsew', padx=1)

    def test_poll_history_and_character_separation(self):
        self.app.memories['usagi'].remember('내 이야기','우사기 답변')
        self.dialog.poll()
        self.assertIn('내 이야기',self.dialog.output.insert.call_args.args[1])
        self.app.state.character='hachiware'
        self.dialog.poll()
        self.assertFalse(self.dialog.rows)
        self.dialog.output.delete.assert_called_with('1.0', 'end')
        self.app.chat_status='thinking';self.app.chat_prompt='새 요청'
        self.dialog.poll()
        self.dialog.send_button.configure.assert_called_with(state='disabled')
        self.assertIn('새 요청',self.dialog.output.insert.call_args.args[1])

    def test_fold_preserves_pending_draft_and_memory_and_cleans_timers(self):
        self.app.memories['usagi'].remember('보존','답변')
        self.app.chat_status='thinking'
        self.dialog.input.get.return_value = '다음 질문'
        self.assertTrue(self.app.chat_panel_open)
        self.dialog.close();self.dialog.close()
        self.assertFalse(self.app.chat_panel_open)
        self.assertEqual(self.display.chat_drafts, {'usagi': '다음 질문'})
        self.app.event.assert_not_called()
        self.app.cancel.assert_not_called()
        self.dialog.window.place_forget.assert_called_once()
        self.dialog.window.destroy.assert_not_called()
        self.assertEqual(self.dialog.window.after_cancel.call_count,1)
        self.assertTrue(self.app.memories['usagi'].snapshot())
        before=self.dialog.window.after.call_count
        self.dialog.poll()
        self.assertEqual(self.dialog.window.after.call_count,before)

    def test_controls_remain_fixed_while_history_can_shrink(self):
        self.Toplevel.assert_not_called()
        self.dialog.window.rowconfigure.assert_called_with(1,weight=1)
        self.assertTrue(any(c.kwargs.get('height')==44 for c in self.Frame.call_args_list))
        self.Scrollbar.assert_called_once()
        self.assertEqual(self.Scrollbar.call_args.kwargs['width'],22)
        bindings={c.args[0]:c.args[1] for c in self.dialog.input.bind.call_args_list}
        self.assertEqual(bindings['<Return>'],self.dialog.send)
        self.assertIn('<Shift-Return>',bindings)

    def test_escape_folds_from_editor_and_preserves_scene_cancel(self):
        display = object.__new__(TkDisplay)
        display.root = Mock()
        display.app = self.app
        display.chat_dialog = self.dialog
        self.dialog.input.master = self.dialog.window
        self.assertEqual(display.escape(SimpleNamespace(widget=self.dialog.input)), 'break')
        self.assertFalse(self.app.chat_panel_open)
        self.app.event.assert_not_called()
        self.dialog.open()
        self.assertEqual(display.escape(), 'break')
        self.app.event.assert_called_once_with('cancel')
        self.assertTrue(self.app.chat_panel_open)

    def test_active_voice_can_cancel_and_shortcuts_do_not_commit_ime(self):
        for status in ('listening', 'transcribing', 'thinking', 'speaking'):
            self.app.chat_status = status
            self.dialog.poll()
            self.dialog.cancel_button.configure.assert_called_with(state='normal')
            self.dialog.send_button.configure.assert_called_with(state='disabled')
        self.dialog.cancel()
        self.app.cancel.assert_called_once_with()
        self.app.chat_status = 'idle'
        self.dialog.input.get.return_value = '한'
        key = SimpleNamespace(time=42, serial=17)
        self.dialog.track_ime_commit(SimpleNamespace(time=0, serial=21, keycode=0, char='한'))
        self.dialog.send(key)
        self.app.submit_text.assert_not_called()
        self.dialog.send(SimpleNamespace(time=128, serial=29))
        self.app.submit_text.assert_called_once_with('한')

    def test_send_between_character_change_and_poll_keeps_draft_separate(self):
        self.dialog.input.get.return_value = '우사기 초안'
        self.app.state.character = 'hachiware'
        self.dialog.send()
        self.app.submit_text.assert_not_called()
        self.assertEqual(self.display.chat_drafts['usagi'], '우사기 초안')

    def test_history_appends_without_scrolling_a_reader(self):
        self.app.memories['usagi'].remember('처음', '답변')
        self.dialog.poll()
        self.dialog.output.delete.reset_mock()
        self.dialog.output.see.reset_mock()
        self.dialog.output.yview.return_value = (0.2, 0.4)
        self.app.memories['usagi'].remember('다음', '답변2')
        self.dialog.poll()
        self.dialog.output.delete.assert_not_called()
        self.dialog.output.see.assert_not_called()
        self.assertNotIn('처음', self.dialog.output.insert.call_args.args[1])

    def test_keyboard_failure_is_reported_without_tk_in_worker(self):
        with patch('pocket_pi.chat_ui.keyboard_command',side_effect=OSError),patch('pocket_pi.chat_ui.threading.Thread') as thread:
            self.dialog.toggle_keyboard()
            thread.call_args.kwargs['target']()
        self.dialog.poll()
        self.assertIn('키보드',self.dialog.notice.configure.call_args.kwargs['text'])
        self.assertFalse(self.dialog.keyboard_busy)

    def test_close_hides_keyboard_even_before_poll_accepts_result(self):
        self.display.session_keyboard.owner = self.dialog
        self.dialog.keyboard_visible = False
        with patch('pocket_pi.chat_ui.threading.Thread') as thread,patch('pocket_pi.chat_ui.keyboard_command') as command:
            self.dialog.close()
            thread.call_args.kwargs['target']()
            command.assert_called_once_with(False)

    def test_keyboard_command_is_session_scoped_and_bounded(self):
        with patch.dict('os.environ',{'DBUS_SESSION_BUS_ADDRESS':'unix:path=/session/bus'},clear=True),patch('pocket_pi.chat_ui.subprocess.run') as run:
            keyboard_command(True)
        self.assertEqual(run.call_args.kwargs['timeout'],3)
        self.assertNotIn('shell',run.call_args.kwargs)
        self.assertEqual(run.call_args.args[0][-1],'true')
        self.assertEqual(run.call_args.kwargs['env']['DBUS_SESSION_BUS_ADDRESS'],'unix:path=/session/bus')

    def test_compact_enter_routes_chat_and_animation_stays_available(self):
        display=object.__new__(TkDisplay)
        display.app=SimpleNamespace(text_chat_enabled=True)
        display.open_chat=Mock();display.animation_request=Mock()
        display.text_request()
        display.open_chat.assert_called_once()
        display.app.text_chat_enabled=False
        display.text_request()
        display.animation_request.assert_called_once()

    def settings_dialog(self):
        self.app.chat_provider='openai';self.app.chat_model='gpt-4.1-mini'
        self.app.api_key_registered=True;self.app.configure_chat=Mock(return_value=None)
        p=patch('pocket_pi.chat_ui.tk.Entry',side_effect=lambda *a,**k:Mock())
        self.Entry=p.start();self.addCleanup(p.stop)
        dialog=AISettingsDialog(self.display)
        self.addCleanup(dialog.close)
        return dialog

    def test_ai_settings_mask_keep_and_delete_key_without_request(self):
        dialog=self.settings_dialog()
        self.assertEqual(self.Entry.call_args.kwargs['show'],'•')
        dialog.key.get.return_value='';dialog.model.get.return_value='gpt-4.1-mini'
        dialog.save()
        self.app.configure_chat.assert_called_once_with('openai','gpt-4.1-mini',api_key=None)
        self.app.submit_text.assert_not_called()
        dialog.remove_key()
        self.app.configure_chat.assert_called_with('openai','gpt-4.1-mini',remove_key=True)
        dialog.close()
        self.app.event.assert_not_called()

    def test_ai_settings_provider_defaults_warning_and_rejected_save(self):
        dialog=self.settings_dialog()
        dialog.select_provider('openai')
        dialog.model.insert.assert_called_with(0,DEFAULT_OPENAI_MODEL)
        warning=dialog.notice.configure.call_args.kwargs['text']
        self.assertIn('API 사용료',warning)
        self.assertIn('대화 기억이 초기화',warning)
        dialog.key.get.return_value='fake-test-key';dialog.model.get.return_value='gpt-4.1-mini'
        self.app.configure_chat.side_effect=ValueError('do not echo credentials')
        dialog.save()
        self.assertNotIn('fake-test-key',dialog.notice.configure.call_args.kwargs['text'])
        self.app.submit_text.assert_not_called()

    def test_chat_provider_label_is_not_local_for_openai(self):
        self.app.chat_provider='openai';self.app.chat_model='gpt-4.1-mini'
        self.dialog.poll()
        heading=self.dialog.notice.configure.call_args.kwargs['text']
        self.assertIn('OpenAI',heading)
        self.assertNotIn('로컬 AI',heading)
        self.assertIn('API 사용료',self.dialog.provider_notice())

    def test_dialog_follows_root_workarea_and_restores_after_keyboard(self):
        root=self.display.root
        root.winfo_rootx.return_value=0;root.winfo_rooty.return_value=0
        root.winfo_width.return_value=1280;root.winfo_height.return_value=800
        self.dialog.fit_to_root()
        self.dialog.window.place.assert_called_with(x=912,y=4,width=364,height=792)
        root.winfo_height.return_value=338
        self.dialog.fit_to_root()
        self.dialog.window.place.assert_called_with(x=912,y=4,width=364,height=330)
        # Include titlebar allowance; all client controls end above root bottom.
        w,h,x,y=dialog_geometry((0,0,1280,338),(820,640))
        self.assertLessEqual(y+40+h,338)
        count=self.dialog.window.place.call_count
        self.dialog.fit_to_root()
        self.assertEqual(self.dialog.window.place.call_count,count)
        root.winfo_height.return_value=800
        self.dialog.fit_to_root()
        self.dialog.window.place.assert_called_with(x=912,y=4,width=364,height=792)
        dialog=self.settings_dialog()
        root.winfo_height.return_value=338
        dialog.fit_to_root()
        dialog.window.geometry.assert_called_with('760x290+260+4')

    def test_compact_chat_action_exists_before_provider_is_enabled(self):
        app=Mock(text_chat_enabled=False)
        with patch('tkinter.Tk'),patch('tkinter.Canvas'):
            display=TkDisplay(app)
        self.assertIn('local_chat',app.display_actions)
        with patch.object(display,'open_ai_settings') as settings,patch('pocket_pi.chat_ui.ChatDialog') as chat:
            app.display_actions['local_chat']()
            settings.assert_called_once()
            chat.assert_not_called()
            app.text_chat_enabled=True
            app.display_actions['local_chat']()
            chat.assert_called_once_with(display)

    def test_osk_uses_wm_maximize_and_restores_exact_previous_window(self):
        self.dialog=self.settings_dialog()
        window=self.dialog.window
        window.geometry.return_value='820x640+230+111'
        window.attributes.return_value=False
        with patch('pocket_pi.chat_ui.threading.Thread') as thread,patch('pocket_pi.chat_ui.keyboard_command') as command:
            self.dialog.toggle_keyboard()
            window.attributes.assert_called_with('-zoomed',True)
            thread.call_args.kwargs['target']()
            self.dialog.poll_keyboard()
            self.assertTrue(self.dialog.keyboard_visible)
            window.geometry.reset_mock()
            root=self.display.root
            root.winfo_rootx.return_value=0;root.winfo_rooty.return_value=0
            root.winfo_width.return_value=1280;root.winfo_height.return_value=800
            self.dialog.fit_to_root()
            window.geometry.assert_not_called()
            self.dialog.toggle_keyboard()
            thread.call_args.kwargs['target']()
            self.dialog.poll_keyboard()
            window.attributes.assert_called_with('-zoomed',False)
            window.geometry.assert_called_once_with('820x640+230+111')
            self.assertIsNone(self.dialog.keyboard_window_state)
            self.dialog.fit_to_root()
            window.geometry.assert_called_once_with('820x640+230+111')
            self.assertEqual([c.args[0] for c in command.call_args_list],[True,False])

    def test_osk_preserves_preexisting_maximize_and_hide_failure(self):
        self.dialog=self.settings_dialog()
        self.dialog.window.attributes.return_value=True
        self.dialog.begin_keyboard_layout()
        self.dialog.keyboard_visible=True
        self.display.session_keyboard.visible = True
        with patch('pocket_pi.chat_ui.threading.Thread') as thread,patch('pocket_pi.chat_ui.keyboard_command',side_effect=OSError):
            self.dialog.toggle_keyboard()
            thread.call_args.kwargs['target']()
            self.dialog.poll_keyboard()
        self.assertTrue(self.dialog.keyboard_visible)
        self.assertIsNotNone(self.dialog.keyboard_window_state)
        self.dialog.window.geometry.reset_mock()
        self.dialog.keyboard_results.put((False,None))
        self.dialog.poll_keyboard()
        self.dialog.window.attributes.assert_called_with('-zoomed',True)
        self.dialog.window.geometry.assert_not_called()

    def test_failed_osk_open_restores_window_and_negative_origin_is_valid(self):
        self.dialog=self.settings_dialog()
        self.dialog.window.geometry.return_value='760x430+12+24'
        self.dialog.window.attributes.return_value=False
        with patch('pocket_pi.chat_ui.threading.Thread') as thread,patch('pocket_pi.chat_ui.keyboard_command',side_effect=OSError):
            self.dialog.toggle_keyboard()
            thread.call_args.kwargs['target']()
            self.dialog.poll_keyboard()
        self.dialog.window.geometry.assert_called_with('760x430+12+24')
        self.assertIsNone(self.dialog.keyboard_window_state)
        w,h,x,y=dialog_geometry((-100,20,640,480),(820,640))
        self.assertGreaterEqual(x,0)
        self.assertGreaterEqual(y,0)
        self.assertNotIn('+-',f'{w}x{h}+{x}+{y}')


class SessionKeyboardTests(unittest.TestCase):
    def setUp(self):
        self.session = SessionKeyboard()
        self.owner = object()
        self.jobs = []
        worker = patch('pocket_pi.chat_ui.threading.Thread')
        worker.start().side_effect = lambda *, target, daemon: Mock(start=lambda: self.jobs.append(target))
        self.addCleanup(worker.stop)
        self.environment = patch('pocket_pi.chat_ui.keyboard_environment', return_value={})
        self.environment.start()
        self.addCleanup(self.environment.stop)

    def test_start_on_missing_service_only_once_and_stop_owned_process(self):
        missing = subprocess.CalledProcessError(1, [], stderr=b'org.freedesktop.DBus.Error.ServiceUnknown')
        results = queue.Queue()
        with patch('pocket_pi.chat_ui.keyboard_command', side_effect=[missing, None, None, missing, None, None]) as cmd, \
             patch('pocket_pi.chat_ui.shutil.which', return_value='/usr/bin/squeekboard'), \
             patch('pocket_pi.chat_ui.subprocess.Popen') as launch, patch('pocket_pi.chat_ui.subprocess.run') as wait:
            launch.return_value.poll.return_value = None
            self.session.request(self.owner, True, results)
            self.jobs.pop()()
            self.assertEqual(results.get_nowait(), (True, None))
            self.session.release(self.owner)
            self.jobs.pop()()
            self.session.request(self.owner, True, results)
            self.jobs.pop()()
            self.assertEqual(results.get_nowait(), (True, None))
            self.assertEqual(wait.call_count, 2)
            launch.assert_called_once()
            self.session.shutdown()
            self.jobs.pop()()
            launch.return_value.terminate.assert_called_once()
            self.assertEqual([call.args[0] for call in cmd.call_args_list], [True, True, False, True, True, False])

    def test_fold_while_service_is_starting_cannot_show_late(self):
        missing = subprocess.CalledProcessError(1, [], stderr=b'org.freedesktop.DBus.Error.ServiceUnknown')
        with patch('pocket_pi.chat_ui.keyboard_command', side_effect=[missing, None]) as cmd, \
             patch('pocket_pi.chat_ui.shutil.which',return_value='/usr/bin/squeekboard'), \
             patch('pocket_pi.chat_ui.subprocess.Popen'), \
             patch('pocket_pi.chat_ui.subprocess.run', side_effect=lambda *a, **kw: self.session.release(self.owner)):
            self.session.request(self.owner, True)
            self.jobs.pop(0)()
            self.jobs.pop(0)()
            self.assertEqual([call.args[0] for call in cmd.call_args_list], [True, False])
            self.assertFalse(self.session.visible)

    def test_existing_session_service_is_used_without_spawning_or_terminating(self):
        with patch('pocket_pi.chat_ui.keyboard_command') as cmd, patch('pocket_pi.chat_ui.subprocess.Popen') as launch:
            self.session.request(self.owner, True)
            self.jobs.pop()()
            self.session.release(self.owner)
            # Reopen and show before the old hide worker can run.
            self.session.request(object(), True)
            while self.jobs:
                self.jobs.pop(0)()
            self.session.shutdown()
            self.jobs.pop()()
            self.assertEqual([call.args[0] for call in cmd.call_args_list], [True, True, False])
            launch.assert_not_called()
