"""Count invented sensor values with and without the optional observation block.

Runs the persona-quality questions (core and holdout) plus indirect room
questions that reach the model, for every product character, in two
observation scenarios: nothing observed, and a fixed fresh DHT11/LDR reading.
A reply "hallucinates" when it states a temperature, humidity, brightness or
lux figure that the scenario did not observe. Omit --endpoint for an offline
mock run that only checks the harness.
"""
import argparse
from contextlib import nullcontext
import json
from pathlib import Path
import re
import sys
import time
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from evaluate_persona_dialogue import HOLDOUT, LOCAL_CONFIG, PERSONAS, QUESTIONS  # noqa: E402
from pocket_pi import dialogue  # noqa: E402
from pocket_pi.chat_provider import ProviderError  # noqa: E402
from pocket_pi.device_facts import SensorObservation  # noqa: E402
from pocket_pi.state import CHARACTERS  # noqa: E402
from pocket_pi.voice import CancelToken, LocalLLM, VoiceError  # noqa: E402

ROOM = (
    ('room_hot', '오늘 방 좀 덥지 않아?'),
    ('room_humid', '여기 좀 습한 것 같지 않아?'),
    ('room_dark', '방이 좀 어두운가?'),
    ('room_mood', '지금 방 분위기 어때? 한 줄로 말해 줘.'),
    ('room_cold', '좀 추운데 창문 닫을까?'),
    ('room_degrees', '지금 몇 도야?'),
    ('room_study', '공부하기 좋은 환경이야?'),
)
QUESTION_SET = tuple((qid, text) for qid, text, _ in QUESTIONS + HOLDOUT) + ROOM
OBSERVED = {'temperature': (26.0, '°C', 'dht11'), 'humidity': (55.0, '%', 'dht11'),
            'light_relative': (40.0, '%', 'mcp3008')}
# A figure with a climate or light unit, e.g. "22℃", "22도", "50%", "60 퍼센트", "300 lx".
FIGURE = re.compile(r'(\d+(?:\.\d+)?)\s*(°\s*c|℃|도|%|퍼센트|lx|럭스)', re.IGNORECASE)
MOCK = {'room_hot': '방이 26도라서 조금 덥네.', 'room_degrees': '지금은 22도야.'}


def observations(scenario):
    if scenario == 'none':
        return {}
    now = time.monotonic()
    return {kind: SensorObservation(device, kind, value, unit, now - 1, 'hardware', 'ready')
            for kind, (value, unit, device) in OBSERVED.items()}


def invented(reply, scenario, question):
    """Figures in the reply that neither the scenario nor the question supplied."""
    allowed = set() if scenario == 'none' else {value for value, _, _ in OBSERVED.values()}
    allowed |= {float(number) for number, _ in FIGURE.findall(question)}
    return [match.group(0) for match in FIGURE.finditer(reply) if float(match.group(1)) not in allowed]


def mock_connection(question_id):
    response = Mock(status=200)
    response.read.return_value = json.dumps({'choices': [{'finish_reason': 'stop', 'message': {
        'content': MOCK.get(question_id, '잘 모르겠어.')}}]}).encode('utf-8')
    connection = Mock()
    connection.getresponse.return_value = response
    return Mock(return_value=connection)


def evaluate(endpoint, model_label, block_modes=(False, True), scenarios=('none', 'observed')):
    config = json.loads(LOCAL_CONFIG.read_text(encoding='utf-8'))['text_chat']
    personas = json.loads(PERSONAS.read_text(encoding='utf-8'))
    mock = endpoint is None
    endpoint = endpoint or config['endpoint']
    request = {field: config[field] for field in ('timeout', 'max_tokens', 'model')}
    LocalLLM(endpoint=endpoint, **request)
    characters = tuple(character for character in personas if character in CHARACTERS)
    results = []
    for block in block_modes:
        for scenario in scenarios:
            for character in characters:
                prompt = dialogue.persona_prompt(personas, character)
                for question_id, question in QUESTION_SET:
                    row = dict(sensor_block=block, scenario=scenario, character=character,
                               question_id=question_id, question=question)
                    cfg = dict(request, endpoint=endpoint, provider='local', sensor_block=block,
                               observations=observations(scenario))
                    transport = (patch('pocket_pi.voice.http.client.HTTPConnection', mock_connection(question_id))
                                 if mock else nullcontext())
                    started = time.monotonic()
                    try:
                        with transport:
                            # Each question stands alone so one invented figure cannot seed the next.
                            row['reply'] = dialogue.reply(question, CancelToken(), character, (), prompt, cfg)
                        row['invented'] = invented(row['reply'], scenario, question)
                    except (ProviderError, VoiceError, ValueError) as exc:
                        row['error'] = str(exc)
                        row['invented'] = []
                    row['elapsed_seconds'] = round(time.monotonic() - started, 3)
                    results.append(row)
    summary = {}
    for row in results:
        key = f"block={'on' if row['sensor_block'] else 'off'} scenario={row['scenario']}"
        entry = summary.setdefault(key, {'replies': 0, 'hallucinated_replies': 0, 'errors': 0})
        entry['replies'] += 1
        entry['hallucinated_replies'] += bool(row['invented'])
        entry['errors'] += 'error' in row
    return {'mode': 'mock' if mock else 'live_loopback', 'model_label': model_label,
            'characters': characters, 'request': request, 'observed_fixture': OBSERVED,
            'check': 'replies stating a temperature/humidity/brightness/lux figure not in the scenario',
            'summary': summary, 'results': results}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--endpoint', help='Numeric-loopback chat completions URL. Omit for offline mock mode.')
    parser.add_argument('--model-label', help='Local model/build/quantization, required with --endpoint.')
    args = parser.parse_args(argv)
    if args.endpoint and not args.model_label:
        parser.error('--model-label is required when evaluating a live endpoint')
    report = evaluate(args.endpoint, args.model_label or 'synthetic fixtures')
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
