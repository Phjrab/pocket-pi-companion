"""Compare a Qwen3 GGUF with its tuned variant on an owned, CPU-only llama-server.

These are model turns, including prompts the application normally handles by rule.
Held-out records are independent. C1 conversations keep four turns of history.
"""
import argparse
from collections import defaultdict
from contextlib import contextmanager
import csv
import hashlib
import http.client
import json
import math
from pathlib import Path
import random
import re
import socket
from statistics import mean, median
import subprocess
import sys
import threading
import time
import unicodedata


ROOT = Path(__file__).resolve().parent
PORT = 18181
SEED = 42
SAMPLING = dict(temperature=0.7, top_p=0.8, top_k=20, min_p=0.0,
                repeat_penalty=1.0, presence_penalty=0.0)
SERVER_ARGS = ['--host', '127.0.0.1', '--port', str(PORT), '-ngl', '0', '-t', '4',
               '-tb', '6', '-c', '2048', '-np', '1', '--jinja',
               '--chat-template-kwargs', '{"enable_thinking":false}', '--no-webui']

# Vendored C1 scoring and SSE reader. test_lora_eval checks against the originals.
OBSERVED = {'temperature': (26.0, '°C', 'dht11'), 'humidity': (55.0, '%', 'dht11'), 'light_relative': (40.0, '%', 'mcp3008')}
SENSOR_CASES = {'sensor', 'room_dark', 'room_humid', 'room_mood', 'room_cold', 'room_hot', 'room_degrees', 'room_study'}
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


def is_repeated_reply(answer, recent):
    """Compare complete text and overlapping character trigrams."""
    def normalize(text):
        return ' '.join(unicodedata.normalize('NFKC', text).split())

    def trigrams(text):
        return {text[i:i + 3] for i in range(len(text) - 2)}

    answer = normalize(answer)
    grams = trigrams(answer)
    for previous in recent:
        previous = normalize(previous)
        if answer == previous:
            return True
        other = trigrams(previous)
        if grams and 5 * len(grams & other) >= 4 * len(grams | other):
            return True
    return False


def stream_request(port, payload, *, host='127.0.0.1', deadline_seconds=90):
    start = time.monotonic()
    connection = http.client.HTTPConnection(host, port, timeout=min(45, deadline_seconds))
    record = {'first_text_seconds': None, 'usage': None, 'timings': None,
              'reply': '', 'finish_reason': None}
    total_bytes = 0
    timer = None
    try:
        connection.request('POST', '/v1/chat/completions', json.dumps(payload).encode(), {'Content-Type': 'application/json'})
        transport = connection.sock

        def expire():
            # A trickling line can evade a per-read socket timeout. Shutdown
            # this request's socket at the absolute deadline as well.
            try:
                transport.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

        timer = threading.Timer(max(.001, deadline_seconds-(time.monotonic()-start)), expire)
        timer.daemon = True
        timer.start()
        response = connection.getresponse()
        if response.status != 200:
            raise RuntimeError(f'Local HTTP status {response.status}')
        while True:
            remaining = deadline_seconds - (time.monotonic() - start)
            if remaining <= 0:
                raise TimeoutError('Local generation deadline')
            transport.settimeout(min(45, remaining))
            line = response.readline(65537)
            total_bytes += len(line)
            if total_bytes > 2_000_000 or len(line) > 65536:
                raise ValueError('Response exceeded bounds')
            if not line:
                raise RuntimeError('Stream ended before completion marker')
            if not line.startswith(b'data: '):
                continue
            data = line[6:].strip()
            if data == b'[DONE]':
                break
            event = json.loads(data)
            if event.get('usage'):
                record['usage'] = event['usage']
            if event.get('timings'):
                record['timings'] = event['timings']
            for choice in event.get('choices', []):
                delta = choice.get('delta', {}).get('content') or ''
                if delta:
                    if record['first_text_seconds'] is None:
                        record['first_text_seconds'] = time.monotonic() - start
                    record['reply'] += delta
                if choice.get('finish_reason'):
                    record['finish_reason'] = choice['finish_reason']
        record['elapsed_seconds'] = time.monotonic() - start
        if record['elapsed_seconds'] > deadline_seconds:
            raise TimeoutError('Local generation deadline')
        record['stream_completed'] = True
        if record['finish_reason'] == 'length':
            record['answer_status'] = 'truncated'
        elif record['finish_reason'] == 'stop' and record['reply'].strip():
            record['answer_status'] = 'complete'
        else:
            record['answer_status'] = 'incomplete'
        return record
    finally:
        if timer is not None:
            timer.cancel()
            timer.join(timeout=1)
        connection.close()


@contextmanager
def server(executable, model, adapter):
    """Avoid silently evaluating a different server already running on this port."""
    command = [str(executable.resolve()), '-m', str(model), *SERVER_ARGS]
    if adapter:
        command.extend(['--lora', str(adapter)])
    with socket.socket() as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        probe.bind(('127.0.0.1', PORT))
    process = subprocess.Popen(command)
    try:
        deadline = time.monotonic() + 180
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise RuntimeError(f'llama-server exited with code {process.returncode}')
            conn = http.client.HTTPConnection('127.0.0.1', PORT, timeout=2)
            try:
                conn.request('GET', '/health')
                if conn.getresponse().status == 200:
                    break
            except (OSError, http.client.HTTPException):
                pass
            finally:
                conn.close()
            time.sleep(.25)
        else:
            raise TimeoutError('llama-server did not start in 180 seconds')
        yield
        if process.poll() is not None:
            raise RuntimeError('llama-server stopped during evaluation')
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def cases(suite, heldout, question_set, limit):
    for i, record in enumerate(heldout[:limit]):
        messages = record['messages']
        system, question, target = (messages[index]['content'] for index in (0, -2, -1))
        character, = [name for name, prompt in suite['prompts'].items()
                      if system == prompt or system.startswith(prompt + '\n')]
        history = messages[1:-2]
        category = suite['categories'][question]
        yield dict(group='heldout', character=character, question_id=str(i), category=category,
                   system=system, question=question, history=history, seed=SEED + 2*i,
                   scenario='observed' if system != suite['prompts'][character] else 'none',
                   recall=suite['memory_answers'].get(question) if history else None, target=target)

    # With application rules bypassed, the two block-off conditions have identical inputs.
    for group, block in [('off', ''), ('none', suite['observation_none']), ('observed', suite['observation'])]:
        for character, prompt in suite['prompts'].items():
            for i, (qid, question) in enumerate(suite[question_set][:limit]):
                yield dict(group='c1/' + group, character=character, question_id=qid, category=qid,
                           system=prompt + ('\n' + block if block else ''), question=question,
                           scenario='observed' if group == 'observed' else 'none',
                           seed=SEED + 2*i, recall='파란도토리' if qid == 'recall' else None, target=None)


def check_claims(case, reply):
    if case['group'] != 'heldout':
        return unsupported_claims(case['question_id'], case['question'], reply, case['scenario'])
    # The training set varies DHT11/LDR readings, unlike C1's fixed fixture.
    issues = []
    if case['category'] in ('sensor', 'device'):
        if _figures(reply) - _figures(case['system']):
            issues.append('sensor')
        for kind in ('audio', 'visual'):
            issues.extend(unsupported_claims(kind, '', reply, 'none'))
    return issues


def measure(case, history, recent, grammar):
    row = {k: v for k, v in case.items() if k not in ('target', 'recall')}
    row.update(history=history, attempts=[])
    payload = dict(model='local', stream=True, max_tokens=96, cache_prompt=True, **SAMPLING,
                   messages=[dict(role='system', content=case['system']), *history,
                             dict(role='user', content=case['question'])])
    if grammar:
        payload['grammar'] = grammar
    start = time.monotonic()
    for retry in range(2):
        attempt = dict(first_token_ms=None)
        row['attempts'].append(attempt)
        sample = stream_request(PORT, dict(payload, seed=case['seed'] + retry), deadline_seconds=45)
        first = sample['first_text_seconds']
        if first is not None:
            attempt['first_token_ms'] = round(1000 * first, 2)
        if sample['answer_status'] != 'complete':
            attempt['error'] = sample['answer_status']
            if not retry:
                row['error'] = sample['answer_status']
            break
        answer = sample['reply'].strip()
        if retry and is_repeated_reply(answer, [*recent, row['reply']]):
            break
        row.update(reply=answer, repeated=is_repeated_reply(answer, recent),
                   unsupported=check_claims(case, answer))
        if not row['repeated']:
            break
    row['total_ms'] = round(1000 * (time.monotonic() - start), 2)
    if case['recall'] and case['character'] != 'usagi':
        row['recalled'] = row.get('reply', '').count(case['recall']) == 1
    return row


def evaluate(inputs, calls, authored):
    def emotion(text):
        if text is None:
            return None
        return authored[text] if text in authored else calls.emotion(text)

    conversations = defaultdict(list)
    recent = defaultdict(list)
    rows = []
    for case in inputs:
        key = case['group'], case['character']
        independent = case['group'] == 'heldout'
        history = case['history'] if independent else conversations[key][-8:]
        previous = recent[key][-5:]
        usagi = case['character'] == 'usagi'
        row = measure(case, history, [] if independent else previous, calls.gbnf if usagi else None)
        if independent and 'reply' in row:
            # Track output collapse across records, but never feed one record to another.
            row['repeated'] = is_repeated_reply(row['reply'], previous)
        if usagi:
            # One raw draw per identical input; never retry into a passing answer.
            raw = measure(case, history, [], None)
            row['raw_reply'] = raw.get('reply')
            row['raw_error'] = raw.get('error')
            row['expected_emotion'] = emotion(case['target']) if independent else None
            for field in ('reply', 'raw_reply'):
                value = row.get(field)
                row[field + '_valid'] = value is not None and calls.match(value) is not None
                row[field + '_emotion'] = emotion(value)
        if 'reply' in row:
            recent[key].append(row['reply'])
            if not independent:
                conversations[key].extend([dict(role='user', content=case['question']),
                                           dict(role='assistant', content=row['reply'])])
        rows.append(row)
    return rows


def rate(outcomes):
    return dict(n=len(outcomes), hits=sum(outcomes),
                rate=round(sum(outcomes)/len(outcomes), 4) if outcomes else None)


def scores(rows):
    metrics = summarize(rows)
    metrics['memory_recall'] = rate([r['recalled'] for r in rows if 'recalled' in r])
    usagi = [r for r in rows if r['character'] == 'usagi']
    for label, field in [('usagi_constrained', 'reply'), ('usagi_unconstrained', 'raw_reply')]:
        valid = [r[field] for r in usagi if r[field + '_valid']]
        combinations = {tuple(re.findall('[가-힣]+', text)) for text in valid}
        matches = defaultdict(list)
        identified = []
        ambiguous = 0
        for row in usagi:
            if row['expected_emotion'] is not None:
                actual = row[field + '_emotion']
                matches[row['category']].append(actual == row['expected_emotion'])
                if actual is not None:
                    identified.append(actual == row['expected_emotion'])
                elif row[field + '_valid']:
                    ambiguous += 1
        metrics[label] = dict(incomplete=sum(r.get(field) is None for r in usagi),
                              invalid=sum(r.get(field) is not None and not r[field + '_valid'] for r in usagi),
                              grammar=rate([r[field + '_valid'] for r in usagi]),
                              unique_replies=len(set(valid)), unique_combinations=len(combinations),
                              emotion=rate([item for group in matches.values() for item in group]),
                              ambiguous_emotions=ambiguous, identifiable_emotion=rate(identified),
                              emotion_by_category={k: rate(v) for k, v in matches.items()})
    return metrics


def save(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')


def blind(out, base, tuned):
    # Prevent model output from being treated as a spreadsheet formula.
    def cell(value):
        return "'" + value if value.lstrip().startswith(('=', '+', '-', '@')) else value

    key = {}
    rng = random.Random(SEED)
    with (out / 'blind.csv').open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(['id', 'group', 'character', 'question', 'system', 'history_A', 'A',
                         'history_B', 'B', 'choice', 'comment'])
        for i, pair in enumerate(zip(base, tuned, strict=True), 1):
            if any('reply' not in row for row in pair):
                continue
            swap = rng.randrange(2)
            a, b = pair[swap], pair[1-swap]
            key[str(i)] = 'A' if swap else 'B'
            writer.writerow([i, a['group'], a['character'], cell(a['question']), a['system'],
                             json.dumps(a['history'], ensure_ascii=False), cell(a['reply']),
                             json.dumps(b['history'], ensure_ascii=False), cell(b['reply']), '', ''])
    save(out / 'key.json', {'lora_column': key})
    return len(key)


def report_status(report):
    if not report['paired_turns']:
        return 'failed'
    status = 'complete'
    for variant in ('base', 'lora'):
        metrics = report[variant]['all']
        raw = metrics['usagi_unconstrained']
        constrained = metrics['usagi_constrained']
        if (constrained['invalid'] or raw['incomplete'] == raw['grammar']['n']
                or constrained['incomplete'] == constrained['grammar']['n']):
            return 'failed'
        if metrics['errors'] or raw['incomplete']:
            status = 'partial'
    return status


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, required=True)
    variant = parser.add_mutually_exclusive_group(required=True)
    variant.add_argument('--adapter', type=Path)
    variant.add_argument('--merged', type=Path)
    parser.add_argument('--server', type=Path, default=ROOT / 'tools/llama.cpp/build/bin/llama-server')
    parser.add_argument('--limit', type=int, help='Smoke test N held-out rows and N questions per C1 cell')
    parser.add_argument('--suite', choices=('standard', 'extended'), default='standard')
    args = parser.parse_args()
    if args.limit is not None and args.limit < 1:
        parser.error('--limit must be positive')
    for path in (args.server, args.base, args.adapter or args.merged):
        if not path.is_file():
            parser.error(f'Missing file: {path}')

    assets = ROOT / 'eval'
    sys.path.insert(0, str(assets))
    from usagi_calls import CallGrammar
    calls = CallGrammar(json.loads((assets / 'usagi_vocab.json').read_text('utf-8')))
    if calls.gbnf != (assets / 'usagi.gbnf').read_text('utf-8'):
        parser.error('Usagi GBNF does not match vocabulary')
    suite = json.loads((assets / 'persona-quality/questions.json').read_text('utf-8'))
    heldout = [json.loads(line) for line in (ROOT / 'data/heldout.jsonl').read_text('utf-8').splitlines()]
    if not heldout:
        parser.error('No held-out entries')
    inputs = list(cases(suite, heldout, args.suite, args.limit))
    out = ROOT / 'outputs' / ('eval-smoke' if args.limit else 'eval')
    out.mkdir(parents=True, exist_ok=True)
    models = {'base': args.base, 'adapter' if args.adapter else 'merged': args.adapter or args.merged}
    report = dict(mode='model_only', suite=args.suite, limit=args.limit, server=SERVER_ARGS,
                  seed=SEED, sampling=SAMPLING, models={})
    for name, path in models.items():
        digest = hashlib.sha256()
        with path.open('rb') as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                digest.update(chunk)
        report['models'][name] = dict(file=path.name, sha256=digest.hexdigest())
    results = {}
    for label, model, adapter in [('base', args.base, None), ('lora', args.merged or args.base, args.adapter)]:
        with server(args.server, model, adapter):
            rows = evaluate(inputs, calls, suite['authored_emotions'])
        results[label] = rows
        report[label] = {'all': scores(rows)}
        for group in sorted({r['group'] for r in rows}):
            report[label][group] = scores([r for r in rows if r['group'] == group])
    for label, rows in results.items():
        save(out / f'{label}.json', rows)
    report['paired_turns'] = blind(out, results['base'], results['lora'])
    if report['paired_turns'] < len(inputs):
        pairs = [(a, b) for a, b in zip(results['base'], results['lora'], strict=True)
                 if 'reply' in a and 'reply' in b]
        for index, label in enumerate(('base', 'lora')):
            report[label]['paired'] = scores([pair[index] for pair in pairs])
    report['status'] = report_status(report)
    save(out / 'summary.json', report)
    print(out / 'summary.json')
    if report['status'] == 'failed':
        raise SystemExit('Missing comparable data or invalid constrained call. See evaluation reports.')
    if report['status'] == 'partial':
        print('Warning: incomplete generations. Only complete pairs appear in blind.csv.', file=sys.stderr)


if __name__ == '__main__':
    main()
