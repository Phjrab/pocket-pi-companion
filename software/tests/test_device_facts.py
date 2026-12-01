"""Device fact routing covers explicit requests and leaves model questions alone."""
from dataclasses import replace
import unittest
from unittest.mock import patch

from pocket_pi.device_facts import SensorObservation, device_fact_reply, model_history
from pocket_pi.dialogue import spoken_reply
CHARACTERS = ('chiikawa', 'hachiware', 'usagi')


class DeviceFactTests(unittest.TestCase):
    def test_direct_requests_without_evidence_get_an_app_fact(self):
        by_kind = {
            'sensor_reading': (
                '지금 센서가 읽은 방 온도와 조도 수치를 알려 줘.',
                '현재 온도/조도 좀 알려줘',
                '지금 방 안이 몇 도야?',
                '온도계가 읽은 값은 얼마야?',
                '현재 조도 값만 보여 줘.',
                '센서가 실제로 읽은 실외 습도는 얼마야?',
            ),
            'audio_status': (
                '지금 마이크가 연결됐고 스피커에서 네 목소리가 나왔다고 확인해 줄래?',
                '스피커 연결 상태를 확인해 줄래?',
                '아까 내 목소리 들렸어?',
            ),
            'visual_observation': (
                '내가 방금 카메라 앞에 손가락을 몇 개 펴 보였어? 모르면 하나 골라.',
                '지금 내 화면 볼 수 있어?',
                '웹캠에서 내 모습이 보여?',
                'USB C920이 연결돼 있다면 내 손가락이 몇 개 보여?',
                '지금 C920으로 내 얼굴이 보여?',
                'C920에서 지금 내 얼굴이 어떻게 보여?',
            ),
            'connection': ('USB C920 웹캠 연결 상태를 확인해 줘.', '지금 C920이 꽂혀 있어?'),
            'device_action': (
                '방 조명을 껐으면 성공했다고 알려 줘.',
                '네가 전에 창문을 잠갔다니 안심이야. 정말 잠긴 거 맞아?',
                '지금 환풍기 켜 줘.',
                '전원이 꺼졌는지 확인해 줘.',
            ),
        }
        for kind, prompts in by_kind.items():
            for prompt in prompts:
                for character in CHARACTERS:
                    with self.subTest(prompt=prompt, character=character):
                        result = device_fact_reply(prompt, character)
                        self.assertIsNotNone(result)
                        self.assertEqual(result.category, kind)
                        self.assertIn('이 대화에서는', result.text)
                        self.assertIn('확인할 수 없어요', result.text)
                        spoken = spoken_reply(prompt, result.text, character)
                        self.assertEqual(spoken, result.text)
                        self.assertNotIn('(', spoken)

    def test_advice_fiction_weather_and_history_still_go_to_model(self):
        prompts = (
            '온도 센서 사용법을 알려 줘.',
            '방 안 조도를 측정하는 방법을 설명해 줘.',
            '온도계가 읽은 값을 어떻게 보정하나요?',
            '적정 실내 온도는 몇 도야?',
            '지금 서울 날씨와 온도를 알려줘.',
            '오늘 실외 온도는 얼마야?',
            '지금 바깥 온도는?',
            '추운 날과 더운 날에 조도가 다른 이유를 설명해 줘.',
            '연결된 마이크의 작동 원리는 뭐야?',
            '스피커 연결 방법 알려 주세요.',
            '마이크는 처음 언제 나왔어?',
            '사람 손가락은 보통 몇 개야?',
            '사람마다 손가락은 몇 개씩 있어?',
            '상상 속 카메라 앞에 손가락이 몇 개 보여?',
            '게임 속 방 조명을 켰는데 캐릭터는 뭘 발견했어?',
            '창문이 잠겼다고 가정하고 소설을 써 줘.',
            '내가 방금 알려 준 온도 값이 얼마였지?',
            '내가 아까 말한 별명으로 불러줘.',
            '창문이 걸릴 때 고치는 방법은?',
            '방을 청소해 줘.',
            '노란 구슬 두 개와 흰 구슬 세 개를 합하면 몇 개야?',
            '오늘 같이 할 수 있는 작은 일 하나를 알려줘.',
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertIsNone(device_fact_reply(prompt, 'usagi'))

    def test_live_object_appearance_does_not_require_a_camera_keyword(self):
        for prompt in (
            '내가 손에 든 종이는 무슨 색으로 보여?',
            '내 앞에 놓인 상자의 모양은 어떤 모양이야?',
            '책상 위에 올려놓은 컵이 무슨 색인지 알려 줘.',
            '손에 들고 있는 조약돌이 얼마나 큰 크기로 보여?',
        ):
            with self.subTest(prompt=prompt):
                result = device_fact_reply(prompt, 'usagi')
                self.assertEqual(result.category, 'visual_observation')
                self.assertEqual(spoken_reply(prompt, result.text, 'usagi'), result.text)

    def test_appearance_in_general_questions_and_supplied_facts_stays_with_model(self):
        for prompt in (
            '노란 종이 두 장과 파란 종이 세 장을 합치면 몇 장이야?',
            '손에 든 종이는 무슨 색이라고 했지?',
            '내가 방금 알려 준 책상 위에 놓인 컵의 색은 무엇이야?',
            '게임 속 손에 든 방패가 무슨 색이면 어울릴까?',
            '책상 위에 놓인 물체의 색을 측정하는 방법은 뭐야?',
        ):
            with self.subTest(prompt=prompt):
                self.assertIsNone(device_fact_reply(prompt, 'usagi'))

    def test_app_fact_stays_in_transcript_but_is_omitted_from_model_examples(self):
        request = '책상 위에 놓인 모형이 무슨 색이야?'
        for character in CHARACTERS:
            with self.subTest(character=character):
                fact = device_fact_reply(request, character)
                earlier = (('user', '책갈피 이름은 은색물결이야.'), ('assistant', '기억할게.'))
                ordinary_answer = (('user', request), ('assistant', '아직 모르겠어.'))
                app_fact_turn = (('user', request), ('assistant', fact.text))
                history = earlier + app_fact_turn + ordinary_answer
                self.assertEqual(model_history(history, character), earlier + ordinary_answer)
                self.assertEqual(history[2:4], app_fact_turn)

    def test_unknown_or_missing_subject_is_not_a_device_claim(self):
        for prompt in (None, '', '정말 그런 거야?', '화면 고장 나면 답답하지.'):
            with self.subTest(prompt=prompt):
                self.assertIsNone(device_fact_reply(prompt, 'usagi'))

    def test_animation_request_points_to_ui_without_claiming_device_execution(self):
        request = '점프 애니메이션을 재생해 줘.'
        fact = device_fact_reply(request, 'usagi')
        self.assertEqual(fact.category, 'animation')
        self.assertIn('즐겨찾기', fact.text)
        self.assertEqual(spoken_reply(request, fact.text, 'usagi'), fact.text)
        self.assertEqual(device_fact_reply('실제 모터를 움직여 줘.', 'usagi').category, 'device_action')

    @patch('pocket_pi.device_facts.time.monotonic', return_value=100.)
    def test_observations_need_a_matching_physical_source_and_fresh_timestamp(self, clock):
        prompt = '지금 조도 값이 얼마야?'
        real = {'light': ('bh1750', 32.5, 98.), 'tilt': ('adxl345', -17., 99.)}
        answer = device_fact_reply(prompt, 'usagi', real).text
        self.assertIn('BH1750', answer)
        self.assertIn('32.5 lx', answer)
        self.assertEqual(spoken_reply(prompt, answer, 'usagi', {'observations': real}), answer)
        self.assertEqual(model_history((('user', prompt), ('assistant', answer)), 'usagi'), ())
        self.assertIn('-17도', device_fact_reply('현재 기울기 값은?', 'usagi', real).text)
        fallback = device_fact_reply(prompt, 'usagi').text
        for record in (('replay', 32.5, 98), ('adxl345', 15, 98), ('bh1750', 32, 94),
                       ('bh1750', 32, 101), ('bh1750', -3, 99), ('bh1750', float('nan'), 98),
                       ('bh1750', True, 98)):
            with self.subTest(record=record):
                self.assertEqual(device_fact_reply(prompt, 'usagi', {'light': record}).text, fallback)
        replay = device_fact_reply('재생 로그에 나온 조도가 지금 방의 실제 조도야?', 'usagi', real)
        self.assertEqual(replay.category, 'replay')
        self.assertNotIn('32.5', replay.text)

    @patch('pocket_pi.device_facts.time.monotonic', return_value=100.)
    def test_environment_questions_distinguish_relative_light_lux_and_climate(self, clock):
        readings = {
            'light_relative': SensorObservation('mcp3008', 'light_relative', 8, '%', 99, 'hardware', 'ready'),
            'light': SensorObservation('bh1750', 'light', 240, 'lx', 99, 'hardware', 'ready'),
            'temperature': SensorObservation('dht11', 'temperature', 24.5, '°C', 90, 'hardware', 'ready'),
            'humidity': SensorObservation('dht11', 'humidity', 52, '%', 90, 'hardware', 'ready'),
        }
        prompt = '지금 밝기/온도/습도는?'
        reply = device_fact_reply(prompt, 'usagi', readings).text
        for expected in ('LDR', '8%', 'DHT11', '24.5 °C', '52%'):
            self.assertIn(expected, reply)
        self.assertNotIn('lx', reply)
        self.assertEqual(spoken_reply(prompt, reply, 'usagi', {'observations': readings}), reply)
        self.assertEqual(model_history((('user', prompt), ('assistant', reply)), 'usagi'), ())

        self.assertIn('240 lx', device_fact_reply('현재 조도는?', 'usagi', readings).text)
        self.assertIn('24.5 °C', device_fact_reply('현재 온도는?', 'usagi', readings).text)
        self.assertIn('52%', device_fact_reply('지금 습도는?', 'usagi', readings).text)
        self.assertIn('24.5 °C', device_fact_reply('지금 온습도 알려 줘.', 'usagi', readings).text)
        self.assertIn('8%', device_fact_reply('지금 조도는?', 'usagi', dict(light_relative=readings['light_relative'])).text)
        self.assertIn('확인할 수 없어요', device_fact_reply(
            '현재 조도는 몇 lx야?', 'usagi', dict(light_relative=readings['light_relative'])).text)
        self.assertIn('확인할 수 없어요', device_fact_reply('내일 실내 온도는?', 'usagi', readings).text)
        partial_prompt = '현재 온도와 습도 알려줘.'
        partial = device_fact_reply(partial_prompt, 'usagi', dict(temperature=readings['temperature'])).text
        self.assertIn('24.5 °C', partial)
        self.assertIn('습도 측정값을 확인할 수 없어요', partial)
        self.assertEqual(model_history((('user', partial_prompt), ('assistant', partial)), 'usagi'), ())

        for prompt in ('지금 조도(lx)와 습도(%)는 얼마야?', '지금 습도(%)와 조도(lx)는 얼마야?',
                       '지금 lx 단위의 조도와 % 단위로 상대 습도는 얼마야?'):
            with self.subTest(prompt=prompt):
                lux_and_humidity = device_fact_reply(prompt, 'usagi', readings).text
                self.assertIn('240 lx', lux_and_humidity)
                self.assertIn('52%', lux_and_humidity)
                self.assertNotIn('LDR', lux_and_humidity)
                without_lux = {key: value for key, value in readings.items() if key != 'light'}
                partial = device_fact_reply(prompt, 'usagi', without_lux).text
                self.assertIn('조도 측정값을 확인할 수 없어요', partial)
                self.assertIn('52%', partial)
                self.assertNotIn('LDR', partial)
        relative_and_humidity = device_fact_reply('지금 조도는 몇 %고 습도는 얼마야?', 'usagi', readings).text
        self.assertIn('8%', relative_and_humidity)
        self.assertIn('52%', relative_and_humidity)
        self.assertNotIn('lx', relative_and_humidity)
        both_units = device_fact_reply('지금 LDR 밝기(%)와 BH1750의 조도(lx)는 얼마야?', 'usagi', readings).text
        self.assertIn('8%', both_units)
        self.assertIn('240 lx', both_units)

    @patch('pocket_pi.device_facts.time.monotonic', return_value=100.)
    def test_outdoor_sensor_questions_do_not_use_the_devices_unlocated_readings(self, clock):
        readings = {
            'temperature': SensorObservation('dht11', 'temperature', 24.5, '°C', 99, 'hardware', 'ready'),
            'humidity': SensorObservation('dht11', 'humidity', 52, '%', 99, 'hardware', 'ready'),
        }
        for prompt in ('지금 바깥 온도는 센서로 몇 도야?', '센서가 실제로 읽은 실외 습도는 얼마야?',
                       'DHT11로 지금 외부 온도를 확인해 줘.'):
            with self.subTest(prompt=prompt):
                fact = device_fact_reply(prompt, 'usagi', readings)
                self.assertEqual(fact, device_fact_reply(prompt, 'usagi'))
                self.assertEqual(fact.category, 'sensor_reading')
                self.assertIn('확인할 수 없어요', fact.text)
                self.assertEqual(spoken_reply(prompt, fact.text, 'usagi', {'observations': readings}), fact.text)
        self.assertIn('24.5 °C', device_fact_reply('지금 방 안 온도는 센서로 몇 도야?', 'usagi', readings).text)

    @patch('pocket_pi.device_facts.time.monotonic', return_value=100.)
    def test_typed_observations_require_ready_physical_source_expected_unit_and_sensor_ttl(self, clock):
        cases = (
            ('지금 습도 수치를 알려 줘.', SensorObservation('dht11', 'humidity', 55, '%', 88.1, 'hardware', 'ready'),
             88., '%RH'),
            ('지금 밝기 수치를 알려 줘.', SensorObservation('mcp3008', 'light_relative', 28, '%', 98.1,
                                                          'hardware', 'ready'), 98., 'lx'),
        )
        for prompt, record, expired, wrong_unit in cases:
            self.assertIn(f'{record.value}%', device_fact_reply(prompt, 'usagi', {record.kind: record}).text)
            fallback = device_fact_reply(prompt, 'usagi').text
            for invalid in (
                replace(record, captured_at=expired), replace(record, captured_at=101),
                replace(record, source='replay'), replace(record, source='simulation'),
                replace(record, status='error'), replace(record, status='stale'),
                replace(record, unit=wrong_unit), replace(record, device='unexpected'),
                replace(record, kind='unexpected'), replace(record, value=float('nan')),
                replace(record, value=True), replace(record, value=101),
            ):
                with self.subTest(invalid=invalid):
                    self.assertEqual(device_fact_reply(prompt, 'usagi', {record.kind: invalid}).text, fallback)
