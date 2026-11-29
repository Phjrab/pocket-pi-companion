"""Three-character integration regression tests; only fake providers/audio/store."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from pocket_pi.app import App
from pocket_pi.persona_speech import choose_expression
from pocket_pi.render import Renderer
from pocket_pi.settings import Settings
from pocket_pi.voice import CancelToken

ROOT = Path(__file__).resolve().parents[1]
CHARACTERS = ('chiikawa', 'hachiware', 'usagi')
CFG = {'enabled': True, 'endpoint': 'http://127.0.0.1:18080/v1/chat/completions',
       'timeout': 20, 'max_tokens': 96}


class PersonaValidationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.personas = json.loads((ROOT/'config/personas.json').read_text())
        self.store = Mock()
        self.store.selection.return_value = ('local', 'local')
        self.store.key.return_value = 'sk-fixture-never-a-real-key'
        settings = Settings(Path(self.temp.name)/'settings.json')
        settings.update(character='usagi')
        self.app = App(settings,
                       {'text_chat': CFG, 'voice': {'enabled': True,
                        'whisper_executable': 'stub', 'whisper_model': 'stub',
                        'tts_command': ['stub','{text_file}','{output_wav}','{voice}'],
                        'tts_voice': 'stub'}}, self.personas, Renderer(), chat_store=self.store)
        self.addCleanup(self.app.close)

    def finish(self):
        self.app.thread.join(2)
        self.assertFalse(self.app.thread.is_alive())
        self.app.tick()

    def test_all_three_personas_and_memories_in_both_text_providers(self):
        app = self.app
        for provider in ('local', 'openai'):
            with self.subTest(provider=provider), patch('pocket_pi.dialogue.LocalLLM') as local, \
                    patch('pocket_pi.dialogue.OpenAIResponses') as cloud, \
                    patch('pocket_pi.app.CommandTTS') as tts:
                for memory in app.memories.values(): memory.clear()
                app.chat_provider = provider
                app.chat_model = 'local' if provider == 'local' else 'gpt-6.1-terra'
                selected = local if provider == 'local' else cloud
                expected = {}
                for cycle in range(2):
                    for character in CHARACTERS:
                        app.settings.update(character=character); app.apply_settings()
                        before = expected.get(character, ())
                        question = character + (' 친구랑 같이 걷자', ' 작은 나무를 심자')[cycle]
                        reply = '야하!' if character == 'usagi' else character+' 답변'
                        selected.return_value.reply.return_value = reply
                        self.assertTrue(app.submit_text(question))
                        self.finish()
                        self.assertEqual(selected.call_args.kwargs['history'], before)
                        self.assertEqual(selected.call_args.kwargs['system_prompt'],
                                         self.personas[character]['system_prompt'])
                        self.assertEqual(app.chat_reply, reply)
                        expected[character] = before + (('user',question),('assistant',reply))
                        self.assertEqual(app.memories[character].snapshot(), expected[character])
                tts.assert_not_called()
                (cloud if provider == 'local' else local).assert_not_called()

    def test_usagi_malformed_text_never_reaches_display_or_memory(self):
        app = self.app
        for provider in ('local', 'openai'):
            for reply in ('평범한 답변', '야하! (뜻) 후문', '야하! ((뜻))', '야하! （뜻）',
                          '야하! ()', '야하! (뜻', '좋아! (뜻)', None):
                with self.subTest(provider=provider, reply=reply), \
                        patch('pocket_pi.dialogue.LocalLLM') as local, \
                        patch('pocket_pi.dialogue.OpenAIResponses') as cloud:
                    app.chat_provider = provider
                    selected = local if provider == 'local' else cloud
                    selected.return_value.reply.return_value = reply
                    self.assertTrue(app.submit_text('같이 걷자')); self.finish()
                    self.assertEqual(app.chat_status, 'error')
                    self.assertEqual(app.chat_reply, '')
                    self.assertFalse(app.memories['usagi'].snapshot())

    def test_incomplete_model_reply_never_reaches_memory_display_or_playback(self):
        app = self.app
        partial = '푸르르르!'
        app.memories['usagi'].remember('이전 질문', '야하! (이전 답변)')
        history = app.memories['usagi'].snapshot()
        for completion in ({}, {'finish_reason': None}, {'finish_reason': 'length'},
                           {'finish_reason': 'tool_calls'}, {'finish_reason': 'content_filter'}):
            with self.subTest(completion=completion), \
                    patch('pocket_pi.voice.http.client.HTTPConnection') as http, \
                    patch('pocket_pi.app.CommandRunner.run') as command, \
                    patch('pocket_pi.app.WhisperASR.transcribe', return_value='산책길을 상상하며 같이 놀자'), \
                    patch('pocket_pi.app.CommandTTS') as tts:
                response = Mock(status=200)
                response.read.return_value = json.dumps({
                    'choices': [dict(completion, message={'content': partial})],
                }).encode()
                http.return_value.getresponse.return_value = response
                self.assertTrue(app.submit_text('텍스트 질문'))
                self.finish()
                self.assertEqual(app.chat_status, 'error')
                self.assertEqual(app.chat_reply, '')
                self.assertNotIn(partial, app.state.message)
                self.assertEqual(app.memories['usagi'].snapshot(), history)
                app.talk()
                self.finish()
                self.assertEqual(app.state.mood.value, 'error')
                self.assertNotIn(partial, app.state.message)
                self.assertEqual(app.memories['usagi'].snapshot(), history)
                tts.assert_not_called()
                self.assertEqual([call.args[0][0] for call in command.call_args_list], ['arecord'])

    def test_cancelled_voice_reply_does_not_start_tts(self):
        token = CancelToken()
        def late_reply(*_):
            token.cancel()
            return '야하!'
        with patch('pocket_pi.app.CommandRunner.run'), \
                patch('pocket_pi.app.WhisperASR.transcribe', return_value='산책길을 상상하며 같이 놀자'), \
                patch('pocket_pi.dialogue.LocalLLM') as llm, \
                patch('pocket_pi.app.CommandTTS') as tts:
            llm.return_value.reply.side_effect = late_reply
            self.app.voice_turn(self.app.generation, token, 'usagi')
            tts.assert_not_called()
            self.app.tick()
            self.assertFalse(self.app.memories['usagi'].snapshot())

    def test_builtin_silent_stage_reaction_stays_out_of_audio_and_conversation(self):
        reaction = choose_expression('usagi', 'sleepy', allow_silent=True, seed=0)
        self.assertEqual(reaction.text, '')
        with patch('pocket_pi.app.choose_expression', return_value=reaction) as choose, \
                patch('pocket_pi.app.CommandTTS') as tts:
            self.assertTrue(self.app.react('dark', 100))
            self.assertFalse(self.app.react('dark', 100.1))
            self.assertEqual(choose.call_count, 1)
            self.assertTrue(choose.call_args.kwargs['allow_silent'])
            self.assertEqual(self.app.state.emotion, reaction.emotion)
            self.assertEqual(self.app.state.message, '')
            self.assertEqual(self.app.memories['usagi'].snapshot(), ())
            tts.assert_not_called()

    def test_late_events_cannot_cross_any_character_or_generation(self):
        app = self.app
        for character in CHARACTERS:
            app.settings.update(character=character); app.apply_settings()
            generation = app.generation
            app.cancel()
            app.chat_status = 'thinking'
            app.emit('text_completed', (character, 'late', 'late'), generation)
            app.emit('text_error', (character, 'late error'), generation)
            app.emit('completed_turn', (character, 'late voice', 'late'), generation)
            for other in CHARACTERS:
                if other != character:
                    app.emit('text_completed', (other, 'wrong', 'wrong'), app.generation)
                    app.emit('completed_turn', (other, 'wrong', 'wrong'), app.generation)
            app.tick()
            self.assertEqual(app.chat_status, 'thinking')
            self.assertEqual(app.chat_reply, '')
            self.assertTrue(all(not m.snapshot() for m in app.memories.values()))

    def test_all_three_voice_display_memory_and_tts_routing(self):
        from test_voice import make_wav
        app = self.app
        for character in CHARACTERS:
            app.settings.update(character=character); app.apply_settings()
            reply = '야하, 우라!' if character == 'usagi' else '같이 걸어 보자 (천천히 가도 돼).'
            spoken = '야하, 우라!' if character == 'usagi' else reply
            original_emit = app.emit
            def emit(event, value, gen):
                if event == 'audio_on': value.set()  # fake main-loop acknowledgement
                original_emit(event, value, gen)
            def synthesize(text, path, token):
                self.assertEqual(text, spoken)
                make_wav(path)
            def command(argv, token, *, on_started=None, **kwargs):
                if argv[0] == 'aplay' and on_started is not None:
                    on_started()
            with self.subTest(character=character), patch.object(app, 'emit', side_effect=emit), \
                    patch('pocket_pi.app.CommandRunner.run', side_effect=command), \
                    patch('pocket_pi.app.WhisperASR.transcribe', return_value='우리 같이 걸으며 놀자.'), \
                    patch('pocket_pi.dialogue.LocalLLM') as llm, \
                    patch('pocket_pi.app.CommandTTS.synthesize', side_effect=synthesize):
                llm.return_value.reply.return_value = reply
                app.voice_turn(app.generation, CancelToken(), character)
                app.tick()
                self.assertEqual(app.state.message, reply)
                self.assertEqual(app.memories[character].snapshot(),
                                 (('user','우리 같이 걸으며 놀자.'),('assistant',reply)))
                self.assertEqual(llm.call_args.kwargs['system_prompt'], self.personas[character]['system_prompt'])

    def test_every_prompt_rejects_unprovided_sensor_action_and_memory_claims(self):
        for character in CHARACTERS:
            prompt = self.personas[character]['system_prompt']
            with self.subTest(character=character):
                for required in ('conversation text only', 'cannot see, hear, inspect or control',
                                 'no trusted device data or action log', 'cannot check',
                                 'only what the user actually shared earlier'):
                    self.assertIn(required, prompt)
        usagi = self.personas['usagi']['system_prompt']
        self.assertIn('우나?', usagi)
        self.assertIn('Never add parentheses', usagi)
