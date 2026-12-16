"""Acceptance checks against the assembled Flask candidate, using synthetic data only."""

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import unittest

from pocket_pi.persona_speech import is_usagi_call
from pocket_pi.voice import VoiceError

from web_integration_fixture import (
    COMPANION_MARKER, Fixture, Gate, LOCAL_QUESTION, LOCAL_REPLY,
    STUDY_ANSWER, STUDY_KEY, STUDY_MODEL, SYNTHETIC_TRANSCRIPT, image_data_url,
)


def state(client):
    return client.get('/api/state').json


def history(client):
    return client.get('/api/companion/history').json['messages']


def turn(client, kind, request_id, generation, **fields):
    return client.post(f'/api/companion/{kind}', json={
        'generation': generation, 'request_id': request_id, **fields,
    })


def study(client, kind, request_id, generation, **fields):
    return client.post(f'/api/study/{kind}', buffered=True, json={
        'generation': generation, 'request_id': request_id, **fields,
    })


class IntegrationTest(unittest.TestCase):
    def fixture(self, **config):
        fixture = self.enterContext(Fixture(**config))
        self.addCleanup(lambda: self.assertEqual(fixture.blocked_connections, []))
        return fixture

    def clone_client(self, fixture, client):
        new = fixture.app.test_client()
        name = fixture.app.config['SESSION_COOKIE_NAME']
        new.set_cookie(name, client.get_cookie(name).value)
        return new

    def check_stream(self, response):
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True)[:300])
        self.assertEqual(response.mimetype, 'application/x-ndjson')
        rows = [json.loads(line) for line in response.get_data(as_text=True).splitlines()]
        self.assertGreaterEqual(len(rows), 2)
        self.assertEqual({row['request_id'] for row in rows}, {rows[0]['request_id']})
        self.assertEqual({row['problem_id'] for row in rows}, {rows[0]['problem_id']})
        self.assertTrue(all('done' not in row and 'error' not in row for row in rows[:-1]))
        self.assertTrue(rows[-1].get('done') is True or rows[-1].get('error'))
        return rows

    def test_device_free_start_same_origin_and_independent_sessions(self):
        fx = self.fixture()
        client, other = fx.app.test_client(), fx.app.test_client()
        page = client.get('/')
        self.assertEqual(page.status_code, 200)
        self.assertNotIn(STUDY_KEY.encode(), page.data)
        self.assertIn('HttpOnly', page.headers.get('Set-Cookie', ''))
        self.assertIn('SameSite=Strict', page.headers.get('Set-Cookie', ''))
        self.assertEqual(client.get('/api/devices/status').json['mode'], 'none')
        initial = state(client)
        self.assertNotEqual(initial['session_id'], state(other)['session_id'])
        blocked = client.post('/api/state', json={'character_id': 'usagi'},
                              headers={'Origin': 'https://foreign.invalid'})
        self.assertEqual(blocked.status_code, 403)
        self.assertEqual(client.post('/api/state', data='character_id=usagi').status_code, 415)
        self.assertEqual(state(client), initial)
        new = client.post('/api/state', json={'character_id': 'usagi'},
                          headers={'Origin': 'http://localhost'}).json
        self.assertEqual(new['generation'], initial['generation'] + 1)
        self.assertEqual(new['inputEpoch'], initial['inputEpoch'] + 1)
        self.assertEqual(state(other)['character_id'], initial['character_id'])
        client.post('/api/session/close', json={})
        self.assertNotEqual(initial['session_id'], state(client)['session_id'])
        self.assertEqual(fx.external.calls, [])
        self.assertEqual(fx.local_calls, [])
        self.assertEqual(fx.camera.events, [])
        self.assertEqual(fx.voice.steps, [])

    def test_character_touch_rejects_stale_generation_and_input_epoch(self):
        fx = self.fixture()
        client = fx.app.test_client()
        original = state(client)
        event = {key: original[key] for key in ('character_id', 'generation', 'inputEpoch')}
        event['type'] = 'touch'
        response = client.post('/api/characters/event', json=event)
        self.assertEqual(response.json, {'accepted': True})
        switched = client.post('/api/state', json={'character_id': 'hachiware'}).json
        self.assertEqual(client.post('/api/characters/event', json=event).status_code, 409)
        event.update(character_id=switched['character_id'], generation=switched['generation'])
        self.assertEqual(client.post('/api/characters/event', json=event).status_code, 409)
        self.assertEqual(state(client), switched)
        self.assertEqual(fx.external.calls, [])

    def test_companion_text_explanation_voice_sensor_and_duplicate_use_no_cloud(self):
        fx = self.fixture()
        client = fx.app.test_client()
        generation = state(client)['generation']
        for request_id, text in [('text', '민들레를 함께 찾아볼까?'), ('explain', LOCAL_QUESTION)]:
            result = turn(client, 'text', request_id, generation, text=text)
            self.assertEqual(result.status_code, 200, result.json)
            self.assertEqual(result.json['reply'], LOCAL_REPLY)
        result = turn(client, 'voice', 'voice', generation)
        self.assertEqual(result.status_code, 200, result.json)
        self.assertEqual(result.json['transcript'], SYNTHETIC_TRANSCRIPT)
        self.assertEqual(result.json['reply'], LOCAL_REPLY)
        self.assertEqual(set(result.json['timings']), {'recording', 'asr', 'dialogue', 'tts', 'playback', 'total'})
        self.assertTrue(all(value >= 0 for value in result.json['timings'].values()))
        # The fixture repeats its answer, so the second text and the voice turn each regenerate once.
        local_calls = [('127.0.0.1', 18080, '/v1/chat/completions', False)] * 5
        self.assertEqual(fx.local_calls, local_calls)
        self.assertEqual(turn(client, 'voice', 'voice', generation).json, result.json)
        self.assertEqual(fx.voice.steps, ['capture', 'transcribe', 'synthesize', 'play'])
        self.assertTrue(all(not path.exists() for path in fx.voice.paths))
        self.assertEqual(sum(message['content'] == SYNTHETIC_TRANSCRIPT for message in history(client)), 1)
        fact = turn(client, 'text', 'sensor', generation, text='지금 방의 조도 센서 값이 얼마야?')
        self.assertEqual(fact.status_code, 200, fact.json)
        self.assertNotEqual(fact.json['reply'], LOCAL_REPLY)
        self.assertEqual(fx.local_calls, local_calls)
        self.assertEqual(fx.external.calls, [])

    def test_local_model_failure_with_old_openai_selection_has_no_fallback(self):
        fx = self.fixture()
        client = fx.app.test_client()
        generation = state(client)['generation']
        fx.local_failure = VoiceError('synthetic local outage')
        result = turn(client, 'text', 'outage', generation, text=LOCAL_QUESTION)
        self.assertGreaterEqual(result.status_code, 400)
        self.assertIn('error', result.json)
        self.assertNotIn('reply', result.json)
        self.assertEqual(history(client), [])
        self.assertEqual(len(fx.local_calls), 1)
        self.assertEqual(fx.external.calls, [])
        fx.local_failure = None
        self.assertEqual(turn(client, 'text', 'retry', generation, text=LOCAL_QUESTION).status_code, 200)

    def test_usagi_memory_correction_and_completion_validation_before_voice(self):
        fx = self.fixture()
        client = fx.app.test_client()
        generation = client.post('/api/state', json={'character_id': 'usagi'}).json['generation']

        def ask(index, question):
            result = turn(client, 'text', f'memory-{index}', generation, text=question)
            self.assertEqual(result.status_code, 200, result.json)
            return result.json['reply']

        self.assertTrue(is_usagi_call(ask(1, f'앞으로 나를 “{COMPANION_MARKER}”라고 불러 줘.')))
        self.assertIn(COMPANION_MARKER, ask(2, '내 별명을 다시 알려줘.'))
        self.assertTrue(is_usagi_call(ask(3, f'내 별명은 “{COMPANION_MARKER}”가 아니야.')))
        self.assertNotIn(COMPANION_MARKER, ask(4, '내 별명이 뭐였지?'))
        before = history(client)
        fx.local_answer = '우나(산책하자는 뜻이야!)'
        invalid = turn(client, 'voice', 'invalid-voice', generation)
        self.assertGreaterEqual(invalid.status_code, 400)
        self.assertNotIn('reply', invalid.json)
        self.assertEqual(history(client), before)
        self.assertEqual(fx.voice.steps, ['capture', 'transcribe'])
        self.assertTrue(fx.local_calls[-1][-1], 'Usagi grammar was not requested')
        self.assertEqual(fx.external.calls, [])

    def test_voice_result_cannot_commit_after_cancel_switch_or_session_close(self):
        for action in ('cancel', 'switch', 'close'):
            with self.subTest(invalidation=action), Fixture() as fx:
                client = fx.app.test_client()
                before = state(client)
                generation = before['generation']
                worker = self.clone_client(fx, client)
                fx.local_gate = Gate()
                with ThreadPoolExecutor(max_workers=1) as pool:
                    late = pool.submit(turn, worker, 'voice', 'late', generation)
                    try:
                        self.assertTrue(fx.local_gate.entered.wait(5), 'Voice never reached the local model')
                        self.assertEqual(history(client), [])
                        self.assertEqual(state(client)['activity'], 'thinking')
                        if action == 'cancel':
                            self.assertTrue(turn(client, 'cancel', 'late', generation).json['cancelled'])
                        elif action == 'switch':
                            client.post('/api/state', json={'character_id': 'hachiware'})
                        else:
                            client.post('/api/session/close', json={})
                        settled = state(client)
                    finally:
                        fx.local_gate.release.set()
                    result = late.result(timeout=5)
                self.assertEqual(result.status_code, 409, result.json)
                self.assertNotIn('reply', result.json)
                self.assertEqual(state(client), settled)
                self.assertEqual(history(client), [])
                if action == 'switch':
                    client.post('/api/state', json={'character_id': before['character_id']})
                    self.assertEqual(history(client), [])
                self.assertEqual(fx.voice.steps, ['capture', 'transcribe'])
                self.assertTrue(all(not path.exists() for path in fx.voice.paths))
                self.assertEqual(fx.external.calls, [])
                self.assertEqual(fx.blocked_connections, [])

    def test_study_preview_and_local_ocr_do_not_generate(self):
        fx = self.fixture()
        client = fx.app.test_client()
        generation = state(client)['generation']
        self.assertTrue(client.get('/api/study/status').json['ready'])
        self.assertEqual(fx.camera.events, [])
        parameters = {'generation': generation, 'camera_id': 'synthetic-preview'}
        self.assertEqual(client.post('/api/study/camera/start', json=parameters).status_code, 200)
        frame = client.get('/api/study/camera/frame', query_string=parameters)
        self.assertEqual(frame.mimetype, 'image/jpeg')
        self.assertTrue(frame.data.startswith(b'\xff\xd8'))
        response = client.post('/api/study/ocr', json={'generation': generation, 'image': image_data_url()})
        self.assertEqual(response.status_code, 200, response.json)
        self.assertEqual(fx.ocr_calls, [True])
        self.assertEqual(client.post('/api/study/camera/stop', json=parameters).status_code, 200)
        self.assertIsNone(fx.camera.owner)
        self.assertEqual(fx.camera.events, ['start', 'frame', 'stop'])
        self.assertEqual(fx.external.calls, [])
        self.assertEqual(fx.local_calls, [])

    def test_replay_status_preserves_provenance_staleness_and_recovery(self):
        clock = [100.0]
        log = Path(__file__).resolve().parents[1] / 'examples' / 'sensor-input' / 'demo.jsonl'
        fx = self.fixture(DEVICE_MODE='replay', REPLAY_PATH=str(log), DEVICE_AUTOSTART=False,
                          DEVICE_CLOCK=lambda: clock[0])
        client = fx.app.test_client()
        generation = state(client)['generation']

        def light(offset):
            clock[0] = 100 + offset
            query = '/api/devices/status?foreground=1&client=m6-replay'
            client.get(query)
            fx.app.extensions['devices'].tick()
            status = client.get(query).json
            self.assertEqual(status['mode'], 'replay')
            self.assertTrue(status['owns_input'], status['error'])
            return status['readings']['light_0']

        first = light(0)
        self.assertEqual((first['state'], first['type'], first['source']), ('ready', 'light', 'replay'))
        self.assertEqual(first['data'], {'lux': 85})
        self.assertEqual(first['t_ms'], 0)
        current_fact = turn(client, 'text', 'replay-fact', generation, text='지금 방의 조도 센서 값이 얼마야?')
        self.assertEqual(current_fact.status_code, 200)
        self.assertNotIn('85', current_fact.json['reply'])
        self.assertEqual(light(2.1)['state'], 'stale')
        self.assertEqual(light(5.7)['state'], 'error')
        recovered = light(6.3)
        self.assertEqual((recovered['state'], recovered['source'], recovered['data']['lux']), ('ready', 'replay', 77))
        self.assertEqual(recovered['session_id'], first['session_id'])
        self.assertGreater(recovered['seq'], first['seq'])
        self.assertEqual(light(8.3)['state'], 'stale')
        self.assertEqual(fx.local_calls, [])
        self.assertEqual(fx.external.calls, [])

    def test_conflicting_live_profile_keeps_keypad_and_oled_buzzer_safe(self):
        fx = self.fixture(DEVICE_MODE='live', DEVICE_PROFILE={'i2s': True, 'keypad': True},
                          DEVICE_AUTOSTART=False)
        client = fx.app.test_client()
        generation = state(client)['generation']
        status = client.get('/api/devices/status').json
        self.assertIn('overlap', status['error'])
        self.assertTrue(all(item['state'] == 'disabled' for item in status['hardware'].values()))
        keypad = client.post('/api/devices/keypad', json={'generation': generation, 'key': 0})
        self.assertEqual(keypad.status_code, 200, keypad.json)
        music = client.post('/api/devices/music', json={'generation': generation, 'preset': 'tree'})
        self.assertEqual(music.status_code, 200, music.json)
        self.assertIs(music.json['buzzer'], False)
        self.assertIs(music.json['oled'], False)
        self.assertEqual(fx.external.calls, [])

    def test_only_explicit_study_sends_photo_text_and_problem_context(self):
        fx = self.fixture()
        client = fx.app.test_client()
        generation = state(client)['generation']
        turn(client, 'text', 'companion-private', generation, text=f'“{COMPANION_MARKER}”라고 불러 줘.')
        before = history(client)
        self.assertIn(COMPANION_MARKER, json.dumps(before, ensure_ascii=False))
        question, follow_text = '사진 속 2+2를 풀어 줘.', '왜 같은 수를 더하면 두 배가 되나요?'
        photo = self.check_stream(study(client, 'solve', 'photo', generation, text=question,
                                        image=image_data_url()))
        problem_id = photo[-1]['problem_id']
        self.assertEqual(photo[-1]['answer'], STUDY_ANSWER)
        follow_up = self.check_stream(study(client, 'follow-up', 'follow-up', generation,
                                             problem_id=problem_id, text=follow_text))
        self.assertEqual(follow_up[-1]['problem_id'], problem_id)
        other = fx.app.test_client()
        rejected = study(other, 'follow-up', 'foreign', state(other)['generation'],
                         problem_id=problem_id, text='다른 세션에서 같은 문제에 접근')
        self.assertEqual(rejected.status_code, 409)
        clean = self.check_stream(study(client, 'solve', 'text-only', generation, text='7+8은?'))
        self.assertNotEqual(clean[-1]['problem_id'], problem_id)
        self.assertEqual(study(client, 'follow-up', 'old-problem', generation,
                               problem_id=problem_id, text='지난 문제를 불러 줘.').status_code, 409)
        self.assertEqual(len(fx.external.calls), 3)
        for call in fx.external.calls:
            self.assertEqual(call['destination'], ('api.openai.com', 443))
            self.assertEqual((call['method'], call['path']), ('POST', '/v1/responses'))
            self.assertTrue(call['study_key'])
            self.assertEqual(call['body']['model'], STUDY_MODEL)
            self.assertIs(call['body']['store'], False)
            self.assertNotIn(COMPANION_MARKER, json.dumps(call['body']['input'], ensure_ascii=False))
        first, second, third = [call['body']['input'] for call in fx.external.calls]
        self.assertEqual(len(first), 1)
        image_part, = [part for part in first[0]['content'] if part['type'] == 'input_image']
        self.assertTrue(image_part['image_url'].startswith('data:image/jpeg;base64,'))
        self.assertEqual(second[0], first[0])
        self.assertEqual(second[1], {'role': 'assistant', 'content': STUDY_ANSWER})
        self.assertEqual(second[2]['content'][0]['text'], follow_text)
        self.assertEqual(third, [{'role': 'user', 'content': [{'type': 'input_text', 'text': '7+8은?'}]}])
        self.assertEqual(history(client), before)
        self.assertEqual(fx.voice.steps, [])

    def test_late_study_reply_after_character_switch_and_duplicate_do_not_commit(self):
        fx = self.fixture()
        client = fx.app.test_client()
        old = state(client)
        worker = self.clone_client(fx, client)
        fx.external.gate = Gate()
        with ThreadPoolExecutor(max_workers=1) as pool:
            late = pool.submit(study, worker, 'solve', 'overlap', old['generation'], text='합성 문제 4+5')
            try:
                self.assertTrue(fx.external.gate.entered.wait(5), 'Study never reached the provider transport')
                duplicate = study(client, 'solve', 'overlap', old['generation'], text='합성 문제 4+5')
                self.assertEqual(duplicate.status_code, 409)
                self.assertEqual(duplicate.json['code'], 'duplicate')
                new = client.post('/api/state', json={'character_id': 'usagi'}).json
            finally:
                fx.external.gate.release.set()
            rows = self.check_stream(late.result(timeout=5))
        self.assertEqual(rows[-1]['code'], 'cancelled')
        self.assertFalse(any('done' in row or 'delta' in row for row in rows))
        self.assertEqual(state(client), new)
        self.assertEqual(history(client), [])
        self.assertEqual(fx.voice.steps, [])
        result = study(client, 'follow-up', 'late-follow', new['generation'],
                       problem_id=rows[-1]['problem_id'], text='늦은 문제를 이어서 풀어줘.')
        self.assertEqual(result.status_code, 409)
        self.assertEqual(len(fx.external.calls), 1)

    def test_missing_key_rate_limit_and_truncated_stream_do_not_confirm_answers(self):
        with Fixture(STUDY_API_KEY=None) as missing:
            client = missing.app.test_client()
            generation = state(client)['generation']
            self.assertFalse(client.get('/api/study/status').json['ready'])
            response = study(client, 'solve', 'no-key', generation, text='2+2는?')
            self.assertEqual(response.status_code, 503)
            self.assertEqual(turn(client, 'text', 'still-local', generation, text=LOCAL_QUESTION).status_code, 200)
            self.assertEqual(missing.external.calls, [])
            self.assertEqual(missing.blocked_connections, [])

        fx = self.fixture()
        client = fx.app.test_client()
        generation = state(client)['generation']
        fx.external.status = 429
        limited = self.check_stream(study(client, 'solve', 'limited', generation, text='2+2는?'))
        self.assertEqual(limited[-1]['code'], 'rate_limit')
        fx.external.status = 200
        fx.external.cut_stream = True
        cut = self.check_stream(study(client, 'solve', 'cut', generation, text='4+4는?'))
        self.assertTrue(any('delta' in row for row in cut))
        self.assertEqual(cut[-1]['code'], 'incomplete')
        self.assertFalse(any('done' in row or 'answer' in row for row in cut))
        rejected = study(client, 'follow-up', 'incomplete-follow', generation,
                         problem_id=cut[-1]['problem_id'], text='잘린 답을 이어서 알려 줘.')
        self.assertEqual(rejected.status_code, 409)
        self.assertEqual(len(fx.external.calls), 2)
        self.assertEqual(fx.voice.steps, [])
