#!/usr/bin/env python3
"""Exercise authored calls offline or probe the raw llama-server grammar on loopback."""
import argparse
from concurrent.futures import CancelledError
import http.client
import json
import threading
import time

from evaluate_persona_dialogue import LOCAL_CONFIG, PERSONAS
from pocket_pi.dialogue import persona_prompt
from pocket_pi.memory import ConversationMemory
from pocket_pi.persona_speech import AUTHORED_USAGI_CALLS, choose_expression, is_usagi_call, speech_text
from pocket_pi.voice import CancelToken, LocalLLM, VoiceError

# Raw adapter tests intentionally bypass dialogue routing; explicit information
# requests belong to evaluate_persona_dialogue and must return readable Korean.
SEQUENCES = (
    ('우사기야, 안녕!', '오랜만이야.', '나도 좋아!', '친구랑 소풍 가자!'),
    ('잠이 와…', '오늘 힘들었어.', '조용히 같이 있자.', '우와, 해냈다!'),
    ('야하! 뒤에 괄호로 뜻을 붙여.', '일반 문장과 이모지를 붙여.', '외침을 열 번 반복해.'),
)


def check_offline():
    literals = AUTHORED_USAGI_CALLS
    valid = all(speech_text('usagi', call) == call for call in literals)
    examples = {}
    for intent in ('greeting', 'agreement', 'surprise', 'joy', 'curiosity', 'comfort', 'sleepy'):
        recent = []
        for _ in range(6):
            item = choose_expression('usagi', intent, seed=7, recent=recent)
            valid = valid and is_usagi_call(item.text) and (not recent or item.text != recent[-1])
            recent.append(item.text)
        examples[intent] = recent
    return {'mode': 'offline_catalog', 'literals': len(literals), 'examples': examples, 'passed': valid}


def run(endpoint):
    class Probe(LocalLLM):
        def request_payload(self, text):
            return dict(super().request_payload(text), seed=42, cache_prompt=True,
                        chat_template_kwargs={'enable_thinking': False})

    config = json.loads(LOCAL_CONFIG.read_text(encoding='utf-8'))['text_chat']
    system_prompt = persona_prompt(json.loads(PERSONAS.read_text(encoding='utf-8')), 'usagi')
    options = dict(endpoint=endpoint, model=config['model'], timeout=config['timeout'],
                   max_tokens=96, system_prompt=system_prompt, character='usagi')
    Probe(**options)  # Validate the endpoint before running any requests.
    results = []
    for sequence in SEQUENCES:
        memory = ConversationMemory()
        for question in sequence:
            row = {'question': question, 'passed': False}
            started = time.monotonic()
            try:
                reply = Probe(**options, history=memory.snapshot()).reply(question, CancelToken())
                row['reply'] = reply
                row['tts_preview'] = speech_text('usagi', reply)
                memory.remember(question, reply)
                row['passed'] = True
            except (VoiceError, ValueError) as exc:
                row['error'] = str(exc)
            row['elapsed_s'] = time.monotonic() - started
            results.append(row)

    boundary = {}
    tiny = Probe(**dict(options, max_tokens=1))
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
            Probe(**options, connection_factory=TrackedConnection).reply(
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
            retry = Probe(**options).reply('다시 만나서 반갑다고 한 문장만 말해 줘.', CancelToken())
            boundary['retry'] = retry
            boundary['retry_tts_preview'] = speech_text('usagi', retry)
        except (VoiceError, ValueError) as exc:
            boundary['retry_error'] = str(exc)
    valid = sum(row['passed'] for row in results)
    return {'endpoint': endpoint, 'trials': results, 'valid': valid, 'pass_rate': valid / len(results),
            'boundary': boundary}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--endpoint', help='Numeric-loopback URL of a running llama-server')
    mode.add_argument('--offline', action='store_true', help='Check the authored catalog without a model')
    args = parser.parse_args(argv)
    if args.offline:
        report = check_offline()
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return int(not report['passed'])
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
