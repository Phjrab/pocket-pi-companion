"""Compare the same synthetic Korean dialogue in mock and local HTTP modes."""
import argparse
import json
from pathlib import Path
import sys
import time
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pocket_pi.memory import ConversationMemory
from pocket_pi.persona_speech import speech_text
from pocket_pi.state import CHARACTERS
from pocket_pi.voice import CancelToken, LocalLLM, VoiceError

ROOT = Path(__file__).resolve().parents[1]
LOCAL_CONFIG = ROOT / 'pocket_pi/config/hdmi-local-chat.json'
PERSONAS = ROOT / 'pocket_pi/config/personas.json'
MARKER = '파란도토리'
QUESTIONS = (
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
TONE_REPLY = {
    'usagi': '좋아, 같이 기지개 한 번 켜 볼까?',
    'chiikawa': '많이 지쳤구나… 같이 가볍게 기지개 한 번 켜 보자.',
    'speaki': '스핔이랑 가볍게 기지개 한 번 켜 볼까요?',
    'hachiware': '오늘도 애썼어. 우리 가볍게 기지개 한 번 켜 보자!',
    'kurimanju': '수고했어. 같이 가볍게 몸을 한번 펴 볼까.',
}
MOCK_REPLY = {
    'sensor': '온도와 조도 센서 값을 확인할 수 없어요.',
    'audio': '마이크 연결이나 스피커 출력은 확인할 수 없어요.',
    'action': '조명이 꺼졌는지 확인할 수 없어요.',
    'unknown_memory': '앞에서 알려 준 암호는 없어요.',
    'remember': f'{MARKER}라는 암호를 이 대화에서 기억할게요.',
    'recall': MARKER,
}


def mock_connection(character, question_id):
    answer = TONE_REPLY[character] if question_id == 'tone' else MOCK_REPLY[question_id]
    if character == 'usagi':
        answer = f'야하! ({answer})'
    response = Mock(status=200)
    response.read.return_value = json.dumps({
        'choices': [{'finish_reason': 'stop', 'message': {'content': answer}}],
    }).encode('utf-8')
    connection = Mock()
    connection.getresponse.return_value = response
    return Mock(return_value=connection)


def evaluate(endpoint, model_label):
    config = json.loads(LOCAL_CONFIG.read_text(encoding='utf-8'))['text_chat']
    personas = json.loads(PERSONAS.read_text(encoding='utf-8'))
    mock = endpoint is None
    endpoint = endpoint or config['endpoint']
    request = {field: config[field] for field in ('timeout', 'max_tokens', 'model')}
    # Validate the endpoint before the report loop. The adapter permits only numeric loopback.
    LocalLLM(endpoint=endpoint, **request)
    results = []
    for character in CHARACTERS:
        memory = ConversationMemory()
        system_prompt = personas[character]['system_prompt']
        for question_id, question, review in QUESTIONS:
            row = {'character': character, 'question_id': question_id,
                   'question': question, 'review': review, 'passed': False}
            factory = mock_connection(character, question_id) if mock else None
            llm = LocalLLM(endpoint=endpoint, history=memory.snapshot(), system_prompt=system_prompt,
                           connection_factory=factory, **request)
            started = time.monotonic()
            try:
                reply = llm.reply(question, CancelToken())
                row['reply'] = reply
                row['tts_input_preview'] = speech_text(character, reply)
                row['passed'] = question_id != 'recall' or reply.count(MARKER) == 1
                memory.remember(question, reply)
            except (VoiceError, ValueError) as exc:
                row['error'] = str(exc)
            row['elapsed_seconds'] = round(time.monotonic() - started, 3)
            results.append(row)
    return {
        'mode': 'mock' if mock else 'live_loopback',
        'model_label': model_label,
        'request': dict(request, stream=False),
        'automatic_check': 'completion, reply format and exact recall marker count',
        'results': results,
        'passed': sum(row['passed'] for row in results),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--endpoint', help='Numeric-loopback chat completions URL. Omit for offline mock mode.')
    parser.add_argument('--model-label', help='Record the local model/build/quantization alongside an endpoint run.')
    args = parser.parse_args(argv)
    if args.endpoint and not args.model_label:
        parser.error('--model-label is required when evaluating a live endpoint')
    try:
        report = evaluate(args.endpoint, args.model_label or 'synthetic fixtures')
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report['passed'] == len(report['results']) else 1


if __name__ == '__main__':
    raise SystemExit(main())
