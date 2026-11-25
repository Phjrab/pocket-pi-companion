"""Product worker routing with synthetic requests and no real provider or audio device."""
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

from pocket_pi.app import App
from pocket_pi.device_facts import device_fact_reply
from pocket_pi.persona_speech import USAGI_REPLY_GRAMMAR
from pocket_pi.render import Renderer
from pocket_pi.settings import Settings
from test_voice import make_wav


ROOT = Path(__file__).resolve().parents[1]
SEEN_QUESTION = '책상 위에 놓인 물건은 무슨 색으로 보여?'
ORDINARY = '두 장과 세 장을 더하면 몇 장이야?'
USAGI_REPLY = '야하! (모두 다섯 장이야.)'


class DialogueWiringTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        settings = Settings(Path(temporary.name) / 'settings.json')
        settings.update(character='usagi')
        personas = json.loads((ROOT / 'config/personas.json').read_text(encoding='utf-8'))
        config = json.loads((ROOT / 'config/hdmi-local-chat.json').read_text(encoding='utf-8'))
        config['voice'] = {'enabled': True, 'whisper_executable': 'stub', 'whisper_model': 'stub',
                           'tts_command': ['stub', '{text_file}', '{output_wav}', '{voice}'],
                           'tts_voice': 'stub'}
        store = Mock()
        store.selection.return_value = ('local', 'local')
        store.key.return_value = 'fixture-key-used-only-by-the-mock'
        self.app = App(settings, config, personas, Renderer(), chat_store=store)
        self.addCleanup(self.app.close)
        self.memory = self.app.memories['usagi']
        self.memory.remember('책갈피 무늬는 은색물결이야.', '기억했어.')
        self.initial_history = self.memory.snapshot()
        self.fact = device_fact_reply(SEEN_QUESTION, 'usagi').text

    def finish(self):
        self.app.thread.join(2)
        self.assertFalse(self.app.thread.is_alive())
        self.app.tick()

    @staticmethod
    def mock_model_response(http, answer):
        response = Mock(status=200)
        response.read.return_value = json.dumps({
            'choices': [{'finish_reason': 'stop', 'message': {'content': answer}}],
        }).encode()
        http.return_value.getresponse.return_value = response

    def assert_model_request(self, http, text, history, character):
        payload = json.loads(http.return_value.request.call_args.args[2])
        self.assertEqual(payload['messages'], [
            {'role': 'system', 'content': self.app.personas[character]['system_prompt']},
            *({'role': role, 'content': content} for role, content in history),
            {'role': 'user', 'content': text},
        ])
        if character == 'usagi':
            self.assertEqual(payload['grammar'], USAGI_REPLY_GRAMMAR)
        else:
            self.assertNotIn('grammar', payload)
        return payload

    def test_local_text_uses_app_facts_and_projects_only_model_history(self):
        with patch('pocket_pi.voice.http.client.HTTPConnection') as http:
            self.mock_model_response(http, USAGI_REPLY)
            self.assertTrue(self.app.submit_text(SEEN_QUESTION))
            self.finish()
            http.assert_not_called()
            self.assertEqual(self.app.chat_reply, self.fact)
            self.assertEqual(self.memory.snapshot(), self.initial_history + (
                ('user', SEEN_QUESTION), ('assistant', self.fact),
            ))
            self.assertTrue(self.app.submit_text(ORDINARY))
            self.finish()
            http.assert_called_once()
            payload = self.assert_model_request(http, ORDINARY, self.initial_history, 'usagi')
            self.assertEqual(payload['max_tokens'], 96)
            self.assertEqual(self.app.chat_reply, USAGI_REPLY)
            self.assertIn(('assistant', self.fact), self.memory.snapshot())

    def test_other_local_characters_keep_plain_requests(self):
        for character in ('chiikawa', 'hachiware'):
            with self.subTest(character=character), patch('pocket_pi.voice.http.client.HTTPConnection') as http:
                self.app.settings.update(character=character)
                self.app.apply_settings()
                self.mock_model_response(http, '다섯 장이야.')
                self.assertTrue(self.app.submit_text(ORDINARY))
                self.finish()
                self.assert_model_request(http, ORDINARY, (), character)
                self.assertEqual(self.app.chat_reply, '다섯 장이야.')

    def test_online_uses_selected_provider_and_unprojected_history(self):
        self.app.chat_provider = 'openai'
        self.app.chat_model = 'gpt-6.1-terra'
        self.memory.remember(SEEN_QUESTION, self.fact)
        before = self.memory.snapshot()
        with patch('pocket_pi.app.OpenAIResponses') as cloud,                 patch('pocket_pi.app.LocalLLM') as local,                 patch('pocket_pi.app.device_fact_reply') as fact:
            cloud.return_value.reply.return_value = USAGI_REPLY
            self.assertTrue(self.app.submit_text(SEEN_QUESTION))
            self.finish()
            cloud.assert_called_once_with(
                api_key='fixture-key-used-only-by-the-mock', model='gpt-6.1-terra', timeout=20,
                max_tokens=512, system_prompt=self.app.personas['usagi']['system_prompt'], history=before,
            )
            cloud.return_value.reply.assert_called_once_with(SEEN_QUESTION, self.app.token)
            self.assertEqual(self.app.chat_reply, USAGI_REPLY)
            local.assert_not_called()
            fact.assert_not_called()

    def test_local_voice_keeps_app_fact_and_model_meaning_out_of_tts(self):
        spoken = []
        original_emit = self.app.emit

        def emit(event, value, generation):
            if event == 'audio_on':
                value.set()
            original_emit(event, value, generation)

        def synthesize(text, path, token):
            token.check()
            spoken.append(text)
            make_wav(path)

        with patch.object(self.app, 'emit', side_effect=emit),                 patch('pocket_pi.app.CommandRunner.run'),                 patch('pocket_pi.app.WhisperASR.transcribe', side_effect=(SEEN_QUESTION, ORDINARY)),                 patch('pocket_pi.app.CommandTTS.synthesize', side_effect=synthesize),                 patch('pocket_pi.voice.http.client.HTTPConnection') as http:
            self.mock_model_response(http, USAGI_REPLY)
            self.app.talk()
            self.finish()
            http.assert_not_called()
            self.assertEqual(self.app.state.message, self.fact)
            self.assertEqual(self.memory.snapshot()[-1], ('assistant', self.fact))
            self.app.talk()
            self.finish()
            http.assert_called_once()
            self.assert_model_request(http, ORDINARY, self.initial_history, 'usagi')
            self.assertEqual(self.app.state.message, USAGI_REPLY)
            self.assertEqual(self.memory.snapshot()[-1], ('assistant', USAGI_REPLY))
            self.assertEqual(spoken, ['우라?', '야하!'])

    def test_cancellation_discards_text_fact_and_blocks_late_asr_from_routing(self):
        entered = threading.Event()
        release = threading.Event()

        def delayed_fact(text, character):
            entered.set()
            release.wait(2)
            return device_fact_reply(text, character)

        with patch('pocket_pi.app.device_fact_reply', side_effect=delayed_fact),                 patch('pocket_pi.app.LocalLLM') as local:
            self.assertTrue(self.app.submit_text(SEEN_QUESTION))
            try:
                self.assertTrue(entered.wait(1))
                self.app.cancel()
            finally:
                release.set()
                self.finish()
            self.assertEqual(self.app.chat_status, 'cancelled')
            self.assertEqual(self.app.chat_reply, '')
            self.assertEqual(self.memory.snapshot(), self.initial_history)
            local.assert_not_called()

        entered.clear()
        release.clear()

        def delayed_asr(*args):
            entered.set()
            release.wait(2)
            return SEEN_QUESTION

        with patch('pocket_pi.app.CommandRunner.run'),                 patch('pocket_pi.app.WhisperASR.transcribe', side_effect=delayed_asr),                 patch('pocket_pi.app.device_fact_reply') as fact,                 patch('pocket_pi.app.LocalLLM') as local,                 patch('pocket_pi.app.CommandTTS.synthesize') as tts:
            self.app.talk()
            try:
                self.assertTrue(entered.wait(1))
                self.app.cancel()
            finally:
                release.set()
                self.finish()
            self.assertEqual(self.memory.snapshot(), self.initial_history)
            fact.assert_not_called()
            local.assert_not_called()
            tts.assert_not_called()
