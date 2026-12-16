"""Text-chat app lifecycle using mocked LocalLLM; no audio or network."""
import copy
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

from pocket_pi.app import App, MENU_KEYS, main
from pocket_pi.render import Renderer
from pocket_pi.settings import Settings
from pocket_pi.state import CHARACTERS
from pocket_pi.voice import validate_text_chat_config

CFG={'enabled':True,'endpoint':'http://127.0.0.1:18080/v1/chat/completions',
     'model':'local','timeout':20,'max_tokens':96}


class TextChatTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.app=App(Settings(Path(self.temp.name)/'settings.json'),
                     {'voice':{'enabled':False},'text_chat':dict(CFG)},
                     {c:{'system_prompt':c} for c in CHARACTERS},Renderer())
        self.addCleanup(self.app.close)
        # Generic lifecycle replies use a natural-language character.
        self.app.settings.update(character='chiikawa');self.app.apply_settings()

    def test_closing_settings_before_first_question_keeps_chat_ready(self):
        self.app.event('menu')
        self.app.event('cancel')
        self.assertEqual(self.app.chat_status, 'idle')

    def finish(self):
        self.app.thread.join(2)
        self.assertFalse(self.app.thread.is_alive())
        self.app.tick()

    def test_success_context_and_no_audio(self):
        app=self.app;character=app.state.character
        with patch('pocket_pi.dialogue.LocalLLM') as llm,patch('pocket_pi.app.CommandRunner') as audio,patch('pocket_pi.app.CommandTTS') as tts,patch('pocket_pi.app.WhisperASR') as asr:
            llm.return_value.reply.return_value='반가워!'
            self.assertTrue(app.submit_text(' 왔어 '))
            app.thread.join(2)
            self.assertEqual(app.chat_status,'thinking')  # worker cannot write UI/memory
            self.assertEqual(app.memories[character].snapshot(),())
            app.tick()
            self.assertEqual((app.chat_status,app.chat_prompt,app.chat_reply),('ready','왔어','반가워!'))
            self.assertEqual(llm.call_args.kwargs['history'],())
            self.assertEqual(llm.call_args.kwargs['system_prompt'],character)
            gen=app.generation
            app.emit('text_completed',(character,'duplicate','no'),gen);app.tick()
            self.assertEqual(len(app.memories[character].snapshot()),2)
            self.assertTrue(app.submit_text('기억해?'));self.finish()
            self.assertEqual(llm.call_args.kwargs['history'],(('user','왔어'),('assistant','반가워!')))
            self.assertEqual(llm.call_args.kwargs['timeout'],20)
            self.assertEqual(llm.call_args.kwargs['max_tokens'],96)
            audio.assert_not_called();tts.assert_not_called();asr.assert_not_called()

    def test_bounded_submission_and_shared_voice_worker(self):
        entered=threading.Event();release=threading.Event()
        def reply(*_):
            entered.set();release.wait(2);return '완료'
        with patch('pocket_pi.dialogue.LocalLLM') as llm:
            llm.return_value.reply.side_effect=reply
            try:
                self.assertTrue(self.app.submit_text('첫 요청'));self.assertTrue(entered.wait(1))
                self.assertFalse(self.app.submit_text('두 번째'))
                self.assertEqual(self.app.chat_status,'thinking')
                self.assertTrue(self.app.chat_error)
                self.app.talk();llm.assert_called_once()
            finally:release.set();self.finish()

    def test_immediate_next_request_uses_completion_before_ui_tick(self):
        with patch('pocket_pi.dialogue.LocalLLM') as llm:
            llm.return_value.reply.return_value='답변'
            self.app.submit_text('첫 질문');self.app.thread.join(2)
            self.assertTrue(self.app.submit_text('두 번째 질문'));self.finish()
            self.assertEqual(llm.call_args.kwargs['history'],(('user','첫 질문'),('assistant','답변')))
            for number in range(5):
                self.assertTrue(self.app.submit_text(str(number)));self.finish()
            self.assertEqual(len(self.app.memories[self.app.state.character].snapshot()),8)

    def test_switch_preserves_isolated_histories_and_disabling_cancels(self):
        app=self.app;character=app.state.character
        app.memories[character].remember('이전','기억')
        app.event('next')
        with patch('pocket_pi.dialogue.LocalLLM') as llm:
            llm.return_value.reply.return_value='새 답'
            app.submit_text('새 캐릭터');self.finish()
            self.assertEqual(llm.call_args.kwargs['history'],())
            app.settings.update(character=character);app.apply_settings()
            app.submit_text('돌아왔어');self.finish()
            self.assertEqual(llm.call_args.kwargs['history'],(('user','이전'),('assistant','기억')))
        app.thread=Mock();app.thread.is_alive.return_value=True
        gen=app.generation;app.settings.update(dialogue=False);app.apply_settings()
        self.assertTrue(app.token.is_cancelled());self.assertGreater(app.generation,gen)
        app.thread=None

    def test_cancel_switch_clear_close_reject_late_results(self):
        for action in ('cancel','switch','clear','close'):
            with self.subTest(action=action):
                app=self.app;app.closed=False
                character=app.state.character;gen=app.generation
                app.chat_status='thinking';app.chat_prompt='秘密';app.chat_reply='old'
                app.memories[character].remember('previous','answer')
                if action=='cancel':app.cancel()
                elif action=='switch':app.event('next')
                elif action=='clear':app.selected=MENU_KEYS.index('clear_memory');app.change()
                else:app.close()
                app.emit('text_completed',(character,'late','reply'),gen)
                app.emit('text_error',(character,'late error'),gen);app.tick()
                self.assertEqual(app.chat_status,'cancelled')
                self.assertEqual((app.chat_prompt,app.chat_reply,app.chat_error),('','',''))
                self.assertNotIn(('user','late'),app.memories[character].snapshot())
                if action in ('clear','close'):self.assertFalse(app.memories[character].snapshot())

    def test_active_cancellation_blocks_uncooperative_reply(self):
        entered=threading.Event();release=threading.Event()
        def reply(*_):entered.set();release.wait(2);return 'late'
        with patch('pocket_pi.dialogue.LocalLLM') as llm:
            llm.return_value.reply.side_effect=reply
            try:
                self.app.submit_text('취소');self.assertTrue(entered.wait(1));self.app.cancel()
            finally:release.set();self.finish()
        self.assertEqual(self.app.chat_status,'cancelled')
        self.assertFalse(self.app.memories[self.app.state.character].snapshot())

    def test_offline_error_visible_no_memory_and_retry(self):
        with patch('pocket_pi.dialogue.LocalLLM') as llm:
            llm.return_value.reply.side_effect=RuntimeError('Local LLM connection failed')
            self.assertTrue(self.app.submit_text('얘기하자'));self.finish()
            self.assertEqual(self.app.chat_status,'error')
            self.assertIn('연결',self.app.chat_error)
            self.assertFalse(self.app.memories[self.app.state.character].snapshot())
            llm.return_value.reply.side_effect=None;llm.return_value.reply.return_value='복구'
            self.assertTrue(self.app.submit_text('다시'));self.finish()
            self.assertEqual(self.app.chat_status,'ready');self.assertEqual(self.app.chat_error,'')

    def test_input_and_modes_reject_without_worker(self):
        with patch('pocket_pi.app.threading.Thread') as thread:
            for text in ('','  ',None,123,'가'*1025,'\ud800'):
                self.assertFalse(self.app.submit_text(text));self.assertTrue(self.app.chat_error)
            self.app.settings.update(dialogue=False)
            self.assertFalse(self.app.submit_text('안녕'))
            self.app.settings.update(dialogue=True);self.app.clean_until=999999999999
            self.assertFalse(self.app.submit_text('안녕'))
            self.app.clean_until=0;self.app.sleeping=True
            self.assertFalse(self.app.submit_text('안녕'))
            self.app.sleeping=False;self.app.close()
            self.assertFalse(self.app.submit_text('안녕'));thread.assert_not_called()

    def test_default_disabled_and_packaged_config(self):
        app=App(self.app.settings,{},self.app.personas,Renderer())
        self.assertFalse(app.text_chat_enabled);self.assertFalse(app.submit_text('안녕'));app.close()
        root=Path(__file__).resolve().parents[1]
        config=json.loads((root/'config/hdmi-local-chat.json').read_text())
        self.assertTrue(validate_text_chat_config(config['text_chat']))
        self.assertEqual(config['text_chat']['timeout'],90)
        self.assertEqual(config['text_chat']['max_tokens'],96)
        self.assertTrue(validate_text_chat_config(dict(config['text_chat'],timeout=20)))
        self.assertFalse(config['voice']['enabled']);self.assertEqual(config['peripherals'],{})
        self.assertEqual(config,json.loads((root/'pocket_pi/config/hdmi-local-chat.json').read_text()))

    def test_preflight_rejects_before_cli_hardware(self):
        path=Path(self.temp.name)/'config.json'
        path.write_text(json.dumps({'text_chat':{'enabled':'false'}}))
        with patch('pocket_pi.peripherals.BreadboardHardware') as hardware:
            with self.assertRaises(SystemExit):main(['--mode','hdmi','--config',str(path)])
            hardware.assert_not_called()

    def test_validation_no_io_and_limits(self):
        invalid=[{'enabled':'false'},{'enabled':1},None,[],{'enabled':True}]
        for key,values in {'endpoint':['http://example.com/v1/chat/completions','http://localhost:18080/v1/chat/completions','http://127.0.0.1:0/v1/chat/completions',None],
                           'timeout':[True,0,91,'20',float('nan')],
                           'max_tokens':[True,0,97,'96'],'model':['remote','']}.items():
            invalid.extend(dict(CFG,**{key:value}) for value in values)
        for cfg in invalid:
            with self.subTest(cfg=cfg),self.assertRaises(ValueError):validate_text_chat_config(cfg)
        original=copy.deepcopy(CFG)
        with patch('pocket_pi.voice.http.client.HTTPConnection') as connection:
            self.assertTrue(validate_text_chat_config(CFG));connection.assert_not_called()
        self.assertEqual(CFG,original)
