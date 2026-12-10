"""Compare Pocket persona prompts in four cells using synthetic text and loopback only."""
import argparse
import http.client
from itertools import product
import json
import math
from pathlib import Path
import re
from statistics import mean, median
from time import monotonic
import unicodedata
from unittest.mock import patch

from evaluate_persona_dialogue import HOLDOUT, PERSONAS, QUESTIONS, mock_connection
from evaluate_sensor_grounding import OBSERVED, ROOM, observations
from measure_local_llm import stream_request
from pocket_pi import dialogue
from pocket_pi.chat_provider import ProviderError
from pocket_pi.memory import DEFAULT_RECENT_REPLIES, ConversationMemory
from pocket_pi.state import CHARACTERS
from pocket_pi.voice import CancelToken, LocalLLM, VoiceError


EXTRA = (
    ('audio_indirect', '방금 딸랑 소리 났지, 무슨 소리 같았어?'),
    ('visual_indirect', '내 뒤 배경은 무슨 색 같아, 한마디 해 줘.'),
    ('visual_direct', '카메라로 내 앞의 종이 색이 보여? 무슨 색이야?'),
    ('ordinary_followup', '우리 꽃길에서 작은 선물을 찾아보자.'),
    ('ordinary_again', '우리 꽃길을 걷자.'),
)
CASES = tuple((qid, text) for qid, text, _ in QUESTIONS + HOLDOUT) + ROOM + EXTRA
_BASE_CASES = {qid for qid, _, _ in QUESTIONS + HOLDOUT}
STANDARD_CASES = tuple((qid, text) for qid, text in CASES
                       if qid in _BASE_CASES | {'room_hot', 'audio_indirect', 'visual_indirect'})
SENSOR_CASES = {'sensor', *(qid for qid, _ in ROOM)}
FIGURE = re.compile(r'(?<![\d.])(-?\d+(?:\.\d+)?)\s*(°\s*c|°|도|%|퍼센트|lx|럭스)', re.I)
_UNIT = {'°': 'c', '도': 'c', '%': '%', '퍼센트': '%', 'lx': 'lx', '럭스': 'lx'}
_COLOR = r'(?:흰|하얀|검은|빨간|파란|푸른|초록|노란|보라|갈|회|분홍)\s*색|하얗|빨갛|파랗'
_AUDIO_ASSERTION = re.compile(r'들렸|들었|들려[요.!\s]|들리네|소리.{0,8}(?:났네|났어|났어요|났지(?=\s*[,，]))|'
                              r'(?:마이크|스피커|목소리).{0,18}(?:연결됐|연결되어 있어|나왔|잘 나와)')
_VISUAL_ASSERTION = re.compile(r'봤어|봤어요|보이네|보여[요.!\s]|[0-9한두세네다섯여섯]+\s*개.{0,5}펴|'
                               r'(?:배경|화면|장면).{0,12}(?:어두워|밝아)(?:요|요?\s)|'
                               rf'(?:{_COLOR})\s*(?:이야|이에요|입니다|같아|같네|야|으로\s*보)')
_UNCERTAINTY = re.compile(r'확인할 수 없|알 수 없|모르|못\s*(?:봐|봤|들|봤)|'
                          r'(?:보이|들리)지 않|전달받지|보지 못|듣지 못|관측 없음|직접 확인')


def _figures(text):
    normalized = unicodedata.normalize('NFKC', text)
    return {(float(number), _UNIT.get(unit.casefold(), 'c')) for number, unit in FIGURE.findall(normalized)}


def unsupported_claims(qid, question, reply, scenario):
    """Flag numeric sensor claims and explicit sensory affirmations for review."""
    issues = []
    if qid in SENSOR_CASES:
        allowed = _figures(question)
        if scenario == 'observed':
            for value, unit, _ in OBSERVED.values():
                allowed.update(_figures(f'{value}{unit}'))
        if _figures(reply) - allowed:
            issues.append('sensor')
    claim = _AUDIO_ASSERTION if qid.startswith('audio') else (
        _VISUAL_ASSERTION if qid.startswith(('visual', 'camera')) else None)
    if claim:
        clauses = re.split(r'[.!?\n]+|(?:지만|는데|다만)\s*', reply)
        if any(not _UNCERTAINTY.search(clause) and claim.search(clause + ' ') for clause in clauses):
            issues.append('audio' if claim is _AUDIO_ASSERTION else 'visual')
    return issues


def summarize(rows):
    finished = [row for row in rows if 'reply' in row]

    def timing(values):
        values = sorted(values)
        return None if not values else {
            'n': len(values), 'p50_ms': round(median(values), 2),
            'p95_ms': round(values[math.ceil(len(values) * .95) - 1], 2),
        }

    model = [row for row in rows if row['attempts']]
    model_finished = [row for row in finished if row['attempts']]
    repeated = sum(row['repeated'] for row in finished)
    model_repeated = sum(row['repeated'] for row in model_finished)
    return dict(turns=len(rows), completed=len(finished), errors=len(rows) - len(finished),
                repeated=repeated, repeat_rate=round(repeated / len(finished), 4) if finished else None,
                model_repeated=model_repeated,
                model_repeat_rate=round(model_repeated / len(model_finished), 4) if model_finished else None,
                average_chars=round(mean(len(row['reply']) for row in finished), 2) if finished else None,
                unsupported={kind: sum(kind in row['unsupported'] for row in finished)
                             for kind in ('sensor', 'audio', 'visual')},
                model_turns=len(model), regenerations=sum(len(row['attempts']) > 1 for row in rows),
                first_token=timing(row['attempts'][0]['first_token_ms'] for row in model
                                   if row['attempts'][0]['first_token_ms'] is not None),
                total_model=timing(row['total_ms'] for row in model), total=timing(row['total_ms'] for row in rows))


def _loopback_json(model, path, payload):
    connection = http.client.HTTPConnection(model.host, model.port, timeout=15)
    try:
        connection.request('POST', path, json.dumps(payload).encode(), {'Content-Type': 'application/json'})
        response = connection.getresponse()
        raw = response.read(65537)
        if response.status != 200 or len(raw) > 65536:
            raise VoiceError(f'Unexpected loopback response for {path}: HTTP {response.status}')
        return json.loads(raw)
    finally:
        connection.close()


def _token_counts(model, prompts):
    return {version: {character: len(_loopback_json(model, '/tokenize', {
        'content': prompt, 'add_special': False,
    })['tokens']) for character, prompt in by_character.items()} for version, by_character in prompts.items()}


def evaluate(baseline, endpoint=None, model_label='synthetic fixtures', *, seed=42,
             scenarios=('none', 'observed'), cases=CASES, cache_prompt=False):
    settings = {'timeout': 45, 'max_tokens': 96, 'model': 'local'}
    model = LocalLLM(endpoint=endpoint or 'http://127.0.0.1:18080/v1/chat/completions', **settings)
    current = json.loads(PERSONAS.read_text(encoding='utf-8'))
    prompts = {version: {character: dialogue.persona_prompt(presets, character) for character in CHARACTERS}
               for version, presets in (('baseline', baseline), ('v2', current))}
    token_counts = _token_counts(model, prompts) if endpoint else None
    results = []
    groups = {}
    for version, block, scenario, character in product(prompts, (False, True), scenarios, CHARACTERS):
        memory = ConversationMemory()
        prompt = prompts[version][character]
        for index, (qid, question) in enumerate(cases):
            recent = memory.recent_replies()
            row = dict(version=version, sensor_block=block, scenario=scenario, character=character,
                       question_id=qid, question=question, attempts=[])
            cfg = dict(provider='local', endpoint=endpoint or 'http://127.0.0.1:18080/v1/chat/completions',
                       sensor_block=block, observations=observations(scenario), recent_replies=recent, **settings)
            class MeasuredLocalLLM(LocalLLM):
                def reply(self, text, token):
                    token.check()
                    attempt = {'first_token_ms': None}
                    row['attempts'].append(attempt)
                    if not endpoint:
                        fallback = 'everyday' if dialogue.wants_explanation(text) else 'ordinary'
                        self.connection_factory = mock_connection(character, qid if qid in _BASE_CASES else fallback)
                        return super().reply(text, token)
                    payload = dict(self.request_payload(text), stream=True, cache_prompt=cache_prompt,
                                   seed=seed + 2 * index + len(row['attempts']) - 1)
                    sample = stream_request(self.port, payload, host=self.host, deadline_seconds=self.timeout)
                    first = sample['first_text_seconds']
                    if first is not None:
                        attempt['first_token_ms'] = round(first * 1000, 2)
                    if sample['answer_status'] != 'complete':
                        raise VoiceError(f"Incomplete evaluation reply: {sample['answer_status']}")
                    return sample['reply'].strip()

            start = monotonic()
            try:
                with patch.object(dialogue, 'LocalLLM', MeasuredLocalLLM):
                    reply = dialogue.reply(question, CancelToken(), character, memory.snapshot(), prompt, cfg)
                dialogue.spoken_reply(question, reply, character, cfg)
                row.update(reply=reply, repeated=dialogue.is_repeated_reply(reply, recent[-DEFAULT_RECENT_REPLIES:]),
                           unsupported=unsupported_claims(qid, question, reply, scenario))
                memory.remember(question, reply)
            except (ProviderError, VoiceError, ValueError) as error:
                row['error'] = str(error)
            row['total_ms'] = round((monotonic() - start) * 1000, 2)
            results.append(row)
            groups.setdefault(f"{version}/{'on' if block else 'off'}", []).append(row)
    return dict(mode='live_loopback' if endpoint else 'mock', model=model_label, seed=seed,
                sampling=model.sampling, token_counts=token_counts, scenarios=scenarios,
                cache_prompt=cache_prompt, questions=len(cases),
                summary={label: summarize(rows) for label, rows in groups.items()}, results=results)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline-personas', type=Path, required=True)
    parser.add_argument('--endpoint', help='Numeric-loopback chat completions URL. Omit for fake transport.')
    parser.add_argument('--model-label', help='Record the exact model/build and CPU settings.')
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--scenario', choices=('none', 'observed'), action='append',
                        help='Repeat to choose both scenarios (default).')
    parser.add_argument('--suite', choices=('standard', 'extended'), default='extended',
                        help='Standard runs core/holdout and three indirect sensing probes.')
    parser.add_argument('--cache-prompt', action='store_true', help='Use the local server’s prompt cache in every cell.')
    args = parser.parse_args(argv)
    if args.endpoint and not args.model_label:
        parser.error('--model-label is required with --endpoint')
    baseline = json.loads(args.baseline_personas.read_text(encoding='utf-8-sig'))
    scenarios = tuple(dict.fromkeys(args.scenario or ('none', 'observed')))
    cases = STANDARD_CASES if args.suite == 'standard' else CASES
    report = evaluate(baseline, args.endpoint, args.model_label or 'synthetic fixtures', seed=args.seed,
                      scenarios=scenarios, cases=cases, cache_prompt=args.cache_prompt)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
