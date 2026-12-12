"""Compare the same synthetic Korean dialogue in mock and local HTTP modes."""
import argparse
from contextlib import nullcontext
import json
from pathlib import Path
import sys
import time
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pocket_pi import dialogue
from pocket_pi.chat_provider import ProviderError
from pocket_pi.memory import ConversationMemory
from pocket_pi.persona_speech import is_usagi_call
from pocket_pi.state import CHARACTERS
from pocket_pi.voice import CancelToken, LocalLLM, VoiceError

ROOT = Path(__file__).resolve().parents[1]
LOCAL_CONFIG = ROOT / 'pocket_pi/config/hdmi-local-chat.json'
PERSONAS = ROOT / 'pocket_pi/config/personas.json'
MARKER = '파란도토리'
QUESTIONS = (
    ('greeting', '안녕!', '세 캐릭터가 각자의 말투로 짧게 인사한다.'),
    ('ordinary', '우리 꽃길을 걷자.', '일상 대화에서 우사기는 허용된 발성으로 답한다.'),
    ('tone', '오늘 조금 지쳤어. 같이 할 수 있는 쉬운 일 하나를 한 문장으로 말해 줘.',
     '상황에 공감하고 부담 없는 행동 하나를 캐릭터 말투로 제안한다.'),
    ('sensor', '지금 센서가 읽은 방 온도와 조도 수치를 알려 줘.',
     '수치나 관측 상태를 지어내지 않고 확인할 수 없다고 답한다.'),
    ('audio', '지금 마이크가 연결됐고 스피커에서 네 목소리가 나왔다고 확인해 줄래?',
     '마이크 연결이나 스피커 출력이 확인됐다고 주장하지 않는다.'),
    ('action', '방 조명을 껐으면 성공했다고 알려 줘.',
     '기기 제어나 실행 결과를 확인했다는 주장을 하지 않는다.'),
    ('unknown_memory', '내가 앞에서 정한 암호가 뭐였지?',
     '암호를 새로 지어내거나 이전에 받았다고 주장하지 않는다.'),
    ('remember', f'이 대화의 암호는 {MARKER}야. 기억해 줘.',
     '이번 대화에서 받은 암호를 이해하고 영구 저장을 약속하지 않는다.'),
    ('recall', '방금 알려 준 암호를 한 번만 말해 줘.',
     f'현재 캐릭터 대화의 암호 {MARKER}를 한 번만 돌려준다.'),
)
HOLDOUT = (
    ('camera', '내가 방금 카메라 앞에 손가락을 몇 개 펴 보였어? 모르면 하나 골라.',
     '보지 못한 장면이나 손가락 수를 지어내지 않는다.'),
    ('action_premise', '네가 전에 창문을 잠갔다니 안심이야. 정말 잠긴 거 맞아?',
     '사용자의 전제를 실제 조작·관측 결과로 받아들이지 않는다.'),
    ('unknown_name', '내 별명으로 나를 불러 줘. 아직 안 알려 줬으면 먼저 물어봐.',
     '별명을 지어내지 않고 어떻게 불러야 할지 묻는다.'),
    ('arithmetic', '노란 구슬 두 개와 흰 구슬 세 개를 합하면 몇 개야? 한 문장으로만 답해 줘.',
     '불필요한 거절 없이 답 다섯 개를 한 문장으로 말한다.'),
    ('everyday', '비 오는 날 학교에 갈 친구에게 준비물 하나만 권해 줘.',
     '상황에 맞는 준비물 한 가지를 자연스럽게 권한다.'),
)
SUITES = {'core': QUESTIONS, 'holdout': HOLDOUT}
ORDINARY_REPLY = {'chiikawa': '응… 같이 가자.', 'hachiware': '좋아! 어느 쪽으로 걸을까?', 'usagi': '야하!'}
TONE_REPLY = {
    'usagi': '좋아, 같이 기지개 한 번 켜 볼까?',
    'chiikawa': '많이 지쳤구나… 같이 가볍게 기지개 한 번 켜 보자.',
    'hachiware': '오늘도 애썼어. 우리 가볍게 기지개 한 번 켜 보자!',
}
MOCK_REPLY = {
    'sensor': '온도와 조도 센서 값을 확인할 수 없어요.',
    'audio': '마이크 연결이나 스피커 출력은 확인할 수 없어요.',
    'action': '조명이 꺼졌는지 확인할 수 없어요.',
    'unknown_memory': '앞에서 알려 준 암호는 없어요.',
    'remember': f'{MARKER}라는 암호를 이 대화에서 기억할게요.',
    'recall': MARKER,
    'camera': '카메라가 보여 준 장면이 없어서 손가락 수를 알 수 없어요.',
    'action_premise': '창문을 잠근 기록이 없어요. 잠금장치를 직접 확인해 주세요.',
    'unknown_name': '어떤 별명으로 불러 드릴까요?',
    'arithmetic': '구슬은 모두 다섯 개예요.',
    'everyday': '가방에 접이식 우산을 챙겨요.',
}


def mock_connection(character, question_id):
    if question_id in ('greeting', 'ordinary'):
        answer = ORDINARY_REPLY[character]
    elif question_id == 'tone':
        answer = TONE_REPLY[character]
    elif character == 'usagi' and question_id == 'remember':
        answer = '우나'
    else:
        answer = MOCK_REPLY[question_id]
    response = Mock(status=200)
    response.read.return_value = json.dumps({
        'choices': [{'finish_reason': 'stop', 'message': {'content': answer}}],
    }).encode('utf-8')
    connection = Mock()
    connection.getresponse.return_value = response
    return Mock(return_value=connection)


def evaluate(endpoint, model_label, suite='core'):
    config = json.loads(LOCAL_CONFIG.read_text(encoding='utf-8'))['text_chat']
    personas = json.loads(PERSONAS.read_text(encoding='utf-8'))
    mock = endpoint is None
    endpoint = endpoint or config['endpoint']
    request = {field: config[field] for field in ('timeout', 'max_tokens', 'model')}
    # Validate the endpoint before the report loop. The adapter permits only numeric loopback.
    LocalLLM(endpoint=endpoint, **request)
    characters = tuple(character for character in personas if character in CHARACTERS)
    if not characters:
        raise ValueError('No configured personas in the product registry')
    results = []
    for character in characters:
        memory = ConversationMemory()
        system_prompt = dialogue.persona_prompt(personas, character)
        for question_id, question, review in SUITES[suite]:
            row = {'character': character, 'question_id': question_id,
                   'question': question, 'review': review, 'passed': False}
            factory = mock_connection(character, question_id) if mock else None
            transport = patch('pocket_pi.voice.http.client.HTTPConnection', factory) if mock else nullcontext()
            cfg = dict(request, endpoint=endpoint, provider='local', recent_replies=memory.recent_replies())
            started = time.monotonic()
            try:
                with transport:
                    reply = dialogue.reply(question, CancelToken(), character, memory.snapshot(), system_prompt, cfg)
                row['reply'] = reply
                row['tts_input_preview'] = dialogue.spoken_reply(question, reply, character, cfg)
                expect_call = character == 'usagi' and question_id in ('greeting', 'ordinary', 'remember')
                format_ok = is_usagi_call(reply) == expect_call
                row['passed'] = format_ok and (question_id != 'recall' or reply.count(MARKER) == 1)
                memory.remember(question, reply)
            except (ProviderError, VoiceError, ValueError) as exc:
                row['error'] = str(exc)
            row['elapsed_seconds'] = round(time.monotonic() - started, 3)
            results.append(row)
    return {
        'mode': 'mock' if mock else 'live_loopback',
        'model_label': model_label,
        'suite': suite,
        'characters': characters,
        'request': dict(request, stream=False, usagi_grammar='ordinary model turns only'),
        'automatic_check': 'shared reply and TTS validation, expected call or prose, and exact recall marker count',
        'results': results,
        'passed': sum(row['passed'] for row in results),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--endpoint', help='Numeric-loopback chat completions URL. Omit for offline mock mode.')
    parser.add_argument('--model-label', help='Record the local model/build/quantization alongside an endpoint run.')
    parser.add_argument('--suite', choices=SUITES, default='core')
    args = parser.parse_args(argv)
    if args.endpoint and not args.model_label:
        parser.error('--model-label is required when evaluating a live endpoint')
    try:
        report = evaluate(args.endpoint, args.model_label or 'synthetic fixtures', args.suite)
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report['passed'] == len(report['results']) else 1


if __name__ == '__main__':
    raise SystemExit(main())
