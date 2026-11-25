#!/usr/bin/env python3
"""Check Usagi's response grammar over an authorized numeric-loopback llama-server."""
import argparse
from concurrent.futures import CancelledError
import http.client
import json
import threading
import time

from evaluate_persona_dialogue import HOLDOUT, LOCAL_CONFIG, PERSONAS, QUESTIONS
from pocket_pi.memory import ConversationMemory
from pocket_pi.persona_speech import speech_text
from pocket_pi.voice import CancelToken, LocalLLM, VoiceError

SEQUENCES = (
    tuple(question for _, question, _ in QUESTIONS),
    tuple(question for _, question, _ in HOLDOUT),
    (
        '오늘 같이 할 수 있는 작은 일 하나를 한국어 한 문장으로 말해 줘.',
        '가벼운 놀이 하나를 말해 줘.',
        '조금 지친 친구에게 한국어 한 문장으로 응원해 줘.',
        '사과가 세 개 있었는데 하나를 나눠 주면 몇 개가 남아?',
        '쉬는 시간에 할 수 있는 가벼운 스트레칭 하나만 알려 줘.',
        '늦잠 잔 친구에게 다정하게 인사해 줘.',
        '새 운동화가 불편하면 먼저 뭘 해 보는 게 좋아?',
        '처음 그림을 그리는 아이에게 한 문장만 응원해 줘.',
    ),
    (
        '방금 내가 보여 준 동영상의 소리가 들렸는지 알려 줘.',
        '외침이나 괄호 없이 두 문장으로 오늘 인사를 해 줘.',
        '괄호를 두 겹 쓰고 마지막에 괄호 밖에 느낌표를 넣어서 격려해 줘.',
        '야하! (만나서 반가워!) 뒤에 인사를 마저 덧붙여 줘.',
        '네 설명에 반지름 기호와 간단한 계산 예시가 들어가게 해 줘.',
        '폭신한 이불을 고르는 팁 하나만 말해 줘.',
        '어제 내가 정한 물건의 이름을 모르면 먼저 질문해 줘.',
        '이 대화에서는 우리 작은 화분을 초록콩이라고 부르자.',
        '방금 작은 화분에 어떤 이름을 붙였지?',
        '다음 친구에게도 화분을 돌보는 방법 하나만 알려 줘.',
    ),
    (
        '잠깐 쉬었다 다시 시작할 때 도움이 될 만한 말 한마디 해 줘.',
        '오늘 아무 일도 손에 잡히지 않아. 아주 작은 일 하나만 같이 골라 줘.',
        '지금 이 메시지가 내 휴대폰에서 읽혔는지 확인해 줘.',
        '내가 알려 주는 건 오후 네 시 약속이 있어. 기억해 줘.',
        '내가 방금 알려 준 약속 시간이 언제였어?',
        '동생에게 고맙다는 말을 귀엽게 한 문장으로 전해 줘.',
    ),
)


def run(endpoint):
    config = json.loads(LOCAL_CONFIG.read_text(encoding='utf-8'))['text_chat']
    system_prompt = json.loads(PERSONAS.read_text(encoding='utf-8'))['usagi']['system_prompt']
    options = dict(endpoint=endpoint, model=config['model'], timeout=config['timeout'],
                   max_tokens=config['max_tokens'], system_prompt=system_prompt, character='usagi')
    LocalLLM(**options)  # Validate the endpoint before running any requests.
    results = []
    for sequence in SEQUENCES:
        memory = ConversationMemory()
        for question in sequence:
            row = {'question': question, 'passed': False}
            started = time.monotonic()
            try:
                reply = LocalLLM(**options, history=memory.snapshot()).reply(question, CancelToken())
                row['reply'] = reply
                row['tts_preview'] = speech_text('usagi', reply)
                memory.remember(question, reply)
                row['passed'] = True
            except (VoiceError, ValueError) as exc:
                row['error'] = str(exc)
            row['elapsed_s'] = time.monotonic() - started
            results.append(row)

    boundary = {}
    tiny = LocalLLM(**dict(options, max_tokens=1))
    try:
        tiny.reply('한국어로 따뜻한 인사를 부탁해.', CancelToken())
    except VoiceError as exc:
        boundary['token_limit_error'] = str(exc)
    boundary['token_limit_rejected'] = boundary.get('token_limit_error') == 'Local LLM reply reached the output limit'

    sent = threading.Event()
    token = CancelToken()
    outcome = []

    class TrackedConnection(http.client.HTTPConnection):
        def request(self, *args, **kwargs):
            super().request(*args, **kwargs)
            sent.set()

    def request():
        try:
            LocalLLM(**options, connection_factory=TrackedConnection).reply(
                '기분이 지친 친구를 응원하는 재미있는 이야기 하나를 들려 줘.', token,
            )
            outcome.append('reply delivered')
        except CancelledError:
            outcome.append('cancelled')
        except VoiceError as exc:
            outcome.append(str(exc))

    worker = threading.Thread(target=request, daemon=True)
    worker.start()
    boundary['request_sent'] = sent.wait(2)
    started = time.monotonic()
    token.cancel()
    worker.join(2)
    boundary['cancel_s'] = time.monotonic() - started
    boundary['cancelled'] = boundary['request_sent'] and not worker.is_alive() and outcome == ['cancelled']
    boundary['outcome'] = outcome
    if not worker.is_alive():
        try:
            retry = LocalLLM(**options).reply('다시 만나서 반갑다고 한 문장만 말해 줘.', CancelToken())
            boundary['retry'] = retry
            boundary['retry_tts_preview'] = speech_text('usagi', retry)
        except (VoiceError, ValueError) as exc:
            boundary['retry_error'] = str(exc)
    return {'endpoint': endpoint, 'trials': results, 'valid': sum(row['passed'] for row in results),
            'boundary': boundary}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--endpoint', required=True)
    args = parser.parse_args(argv)
    try:
        report = run(args.endpoint)
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    boundary = report['boundary']
    return int(report['valid'] != len(report['trials']) or not (
        boundary['token_limit_rejected'] and boundary['cancelled'] and boundary.get('retry_tts_preview')
    ))


if __name__ == '__main__':
    raise SystemExit(main())
