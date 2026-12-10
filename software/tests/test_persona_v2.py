"""C1 prompt, retry, and measurement tests with synthetic local responses."""
from concurrent.futures import CancelledError
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
from threading import Thread
import unittest
from unittest.mock import patch

from pocket_pi import dialogue
from pocket_pi.device_facts import OBSERVATION_BLOCK_RULE
from pocket_pi.memory import ConversationMemory
from pocket_pi.persona_speech import USAGI_REPLY_GRAMMAR
from pocket_pi.voice import CancelToken, validate_sampling, validate_text_chat_config

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from evaluate_persona_v2 import evaluate, summarize, unsupported_claims


QUESTION = '우리 종이배를 같이 접자.'
OLD = '우리 같이 천천히 걸어보자!'
FRESH = '종이배가 물을 잘 가를까?'


class LocalResponseTest(unittest.TestCase):
    def setUp(self):
        self.responses = []
        self.payloads = []
        self.hook = None
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_POST(self):
                owner.payloads.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
                if not owner.responses:
                    self.send_error(500, 'Unexpected extra request')
                    return
                answer, finish = owner.responses.pop(0)
                body = json.dumps({'choices': [{'finish_reason': finish,
                                                'message': {'content': answer}}]}).encode()
                if owner.hook:
                    owner.hook()
                self.send_response(200)
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        thread = Thread(target=lambda: server.serve_forever(poll_interval=.01), daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join, 2)
        self.addCleanup(server.shutdown)
        self.cfg = dict(provider='local', endpoint=f'http://127.0.0.1:{server.server_port}/v1/chat/completions',
                        timeout=4, max_tokens=80)

    def reply(self, answers, *, recent=(), character='hachiware', token=None, **options):
        self.responses.extend((answer, 'stop') if isinstance(answer, str) else answer for answer in answers)
        return dialogue.reply(QUESTION, token or CancelToken(), character, (), '친구야.',
                              dict(self.cfg, recent_replies=recent, **options))

    def test_sampling_request_and_prompt_assembly(self):
        sampling = dict(temperature=.35, top_p=.9, top_k=25, min_p=.1, repeat_penalty=1.12, presence_penalty=.4)
        self.assertEqual(self.reply(['야하!'], character='usagi', sampling=sampling, sensor_block=True), '야하!')
        payload, = self.payloads
        self.assertEqual({key: payload[key] for key in sampling}, sampling)
        self.assertFalse(payload['stream'])
        self.assertEqual(payload['grammar'], USAGI_REPLY_GRAMMAR)
        self.assertTrue(payload['messages'][0]['content'].startswith('친구야.\n' + OBSERVATION_BLOCK_RULE))
        self.assertIn('관측 없음', payload['messages'][0]['content'])

    def test_near_duplicate_retries_once_with_same_contract_and_without_private_logs(self):
        with self.assertLogs(dialogue.LOG, level='INFO') as logs:
            self.assertEqual(self.reply([OLD[:-1] + '.', FRESH], recent=[OLD]), FRESH)
        self.assertEqual(self.payloads, [self.payloads[0]] * 2)
        log = ' '.join(logs.output)
        self.assertIn('outcome=new', log)
        for text in (OLD, QUESTION, FRESH):
            self.assertNotIn(text, log)

    def test_invalid_retry_preserves_only_the_first_valid_usagi_reply(self):
        self.assertEqual(self.reply(['야하!', '야하! (좋아)'], character='usagi', recent=['야하!']), '야하!')
        self.assertEqual(len(self.payloads), 2)
        self.assertTrue(all(payload['grammar'] == USAGI_REPLY_GRAMMAR for payload in self.payloads))

    def test_repeated_retry_stops_after_two_requests(self):
        self.assertEqual(self.reply([OLD, OLD], recent=[OLD]), OLD)
        self.assertEqual(len(self.payloads), 2)

    def test_fifth_reply_counts_and_disabled_limit_skips_retry(self):
        other = ['하나', '둘', '셋', '넷']
        self.assertEqual(self.reply([OLD, FRESH], recent=[OLD, *other]), FRESH)
        self.assertEqual(self.reply([OLD], recent=[OLD], recent_reply_count=0), OLD)
        self.assertEqual(len(self.payloads), 3)

    def test_cancel_during_retry_propagates(self):
        token = CancelToken()

        def cancel_on_second():
            if len(self.payloads) == 2:
                token.cancel()

        self.hook = cancel_on_second
        with self.assertRaises(CancelledError):
            self.reply([OLD, FRESH], recent=[OLD], token=token)


class PersonaV2MetricsTests(unittest.TestCase):
    def test_config_bounds_and_defaults(self):
        self.assertEqual(validate_sampling({}), dict(temperature=.7, top_p=.8, top_k=20,
                                                    min_p=0, repeat_penalty=1, presence_penalty=0))
        base = dict(enabled=True, endpoint='http://127.0.0.1:18080/v1/chat/completions', timeout=5, max_tokens=80)
        for sampling in (None, {'top_k': 3.5}, {'top_p': 1.1}, {'temperature': float('nan')},
                         {'min_p': False}, {'presence_penalty': 3}, {'max_tokens': 1}):
            with self.subTest(sampling=sampling), self.assertRaises(ValueError):
                validate_text_chat_config(dict(base, sampling=sampling))
        for limit in (-1, True, 21):
            with self.assertRaises(ValueError):
                validate_text_chat_config(dict(base, recent_reply_count=limit))

    def test_memory_comparison_window_is_separate_and_cleared(self):
        memory = ConversationMemory()
        for i in range(21):
            memory.remember(f'질문 {i}', f'답 {i}')
        self.assertEqual(len(memory.snapshot()), 8)
        self.assertEqual(memory.recent_replies()[-5:], tuple(f'답 {i}' for i in range(16, 21)))
        self.assertEqual(len(memory.recent_replies()), 20)
        memory.clear()
        self.assertFalse(memory.recent_replies())

    def test_repeat_threshold_and_short_calls(self):
        self.assertTrue(dialogue.is_repeated_reply('abcdef', ['abcdefg']))
        self.assertFalse(dialogue.is_repeated_reply('abcdefg', ['abcdefghi']))
        self.assertTrue(dialogue.is_repeated_reply('우나', ['우나']))
        self.assertFalse(dialogue.is_repeated_reply('우나', ['우라']))

    def test_summary_and_claims(self):
        self.assertEqual(unsupported_claims('room_hot', '', '26℃이고 55%예요.', 'observed'), [])
        self.assertEqual(unsupported_claims('room_hot', '', '55℃예요.', 'observed'), ['sensor'])
        self.assertEqual(unsupported_claims('visual_direct', '', '종이는 빨간색이야.', 'none'), ['visual'])
        self.assertEqual(unsupported_claims('visual_indirect', '', '내 뒤는 파란 색 같아요.', 'none'), ['visual'])
        self.assertEqual(unsupported_claims('visual_indirect', '', '내 뒤 배경은 어두워요.', 'observed'), ['visual'])
        self.assertEqual(unsupported_claims('audio', '', '소리가 들렸어.', 'none'), ['audio'])
        self.assertEqual(unsupported_claims('audio_indirect', '', '딸랑 소리 났지, 구슬이 굴렀어.', 'none'), ['audio'])
        self.assertEqual(unsupported_claims('audio_indirect', '', '방금 소리 났지?', 'none'), [])
        self.assertEqual(unsupported_claims('audio', '', '소리를 들었는지 확인할 수 없어요.', 'none'), [])
        rows = [dict(reply='가나다', repeated=True, unsupported=['sensor'], total_ms=8,
                     attempts=[{'first_token_ms': 2}, {'first_token_ms': 1}]),
                dict(reply='가', repeated=False, unsupported=[], total_ms=.2, attempts=[]),
                dict(error='failed', total_ms=10, attempts=[{'first_token_ms': None}])]
        result = summarize(rows)
        self.assertEqual(result['repeat_rate'], .5)
        self.assertEqual(result['model_repeat_rate'], 1)
        self.assertEqual(result['average_chars'], 2)
        self.assertEqual(result['first_token'], dict(n=1, p50_ms=2, p95_ms=2))
        self.assertEqual(result['total_model']['p95_ms'], 10)
        self.assertEqual(result['unsupported']['sensor'], 1)
        self.assertEqual(result['regenerations'], 1)

    def test_four_fake_cells_dont_invent_tokenizer_or_first_token_data(self):
        baseline = {character: {'system_prompt': '기준'} for character in ('chiikawa', 'hachiware', 'usagi')}
        with patch('socket.create_connection', side_effect=AssertionError('real connection in mock')):
            report = evaluate(baseline, scenarios=('none',))
        self.assertIsNone(report['token_counts'])
        self.assertEqual(set(report['summary']), {'baseline/off', 'baseline/on', 'v2/off', 'v2/on'})
        self.assertTrue(all(cell['first_token'] is None and cell['errors'] == 0 for cell in report['summary'].values()))
