"""Device fact routing covers explicit requests and leaves model questions alone."""
import unittest

from pocket_pi.device_facts import device_fact_reply
from pocket_pi.persona_speech import speech_text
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
            ),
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
                        spoken = speech_text(character, result.text)
                        self.assertEqual(spoken, '우라?' if character == 'usagi' else result.text)

    def test_advice_fiction_weather_and_history_still_go_to_model(self):
        prompts = (
            '온도 센서 사용법을 알려 줘.',
            '방 안 조도를 측정하는 방법을 설명해 줘.',
            '온도계가 읽은 값을 어떻게 보정하나요?',
            '적정 실내 온도는 몇 도야?',
            '지금 서울 날씨와 온도를 알려줘.',
            '오늘 실외 온도는 얼마야?',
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

    def test_unknown_or_missing_subject_is_not_a_device_claim(self):
        for prompt in (None, '', '정말 그런 거야?', '화면 고장 나면 답답하지.'):
            with self.subTest(prompt=prompt):
                self.assertIsNone(device_fact_reply(prompt, 'usagi'))
