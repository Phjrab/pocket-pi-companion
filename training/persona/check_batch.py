"""Rebuild the review queue from complete, validated batches only."""
from collections import Counter, defaultdict
import json

from dataset import WORK, atomic_write, encode, jsonl, problem, read_rows, settings
from prepare_batches import plan
from pocket_pi.persona_speech import AUTHORED_USAGI_CALLS, is_usagi_call


def diversity(rows):
    calls = [answer for row in rows for answer in row['candidates'] if is_usagi_call(answer)]
    authored = sum(call in AUTHORED_USAGI_CALLS for call in calls)
    return dict(valid=len(calls), unique=len(set(calls)), authored=authored,
                new=len(calls) - authored, only_authored=bool(calls) and authored == len(calls))


def validate(rows, expected, prior, cfg):
    if len(rows) != len(expected):
        raise ValueError('항목 수 불일치')
    accepted, errors = [], []
    local = []
    for row, item in zip(rows, expected):
        if not isinstance(row, dict) or set(row) != {'id', 'candidates'} or row['id'] != item['id']:
            raise ValueError(f"항목 또는 순서 불일치 {item['id']}")
        answers = row['candidates']
        if not isinstance(answers, list) or len(answers) != cfg['k']:
            raise ValueError(f"후보 수 불일치 {item['id']}")
        combinations = set()
        for index, answer in enumerate(answers, 1):
            reason = problem(item, answer, prior + local, cfg)
            if not reason and item['character'] == 'usagi':
                combination = answer.replace(', ', ' ')
                if combination in combinations:
                    reason = 'duplicate'
                combinations.add(combination)
            if reason:
                errors.append(dict(id=item['id'], candidate=index, reason=reason))
            else:
                local.append(answer)
        accepted.append(dict(item, candidates=answers))
    if not errors:
        prior.extend(local)
    return accepted, errors


def check(work=WORK):
    assignments = plan()
    cfg = settings()
    checked, progress = [], {}
    prior = defaultdict(list)
    directory = work / 'batches'
    for path in directory.glob('*.done.jsonl'):
        if path.name.removesuffix('.done.jsonl') not in assignments:
            raise ValueError(f'알 수 없는 배치 {path}')
    for number, expected in assignments.items():
        name = expected[0]['character']
        report = progress[number] = dict(character=name, items=len(expected), status='todo', rejected=0)
        path = directory / f'{number}.done.jsonl'
        if not path.exists():
            continue
        try:
            if read_rows(directory / f'{number}.todo.jsonl') != expected:
                raise ValueError('원본과 다른 작업 항목')
            rows, errors = validate(read_rows(path), expected, prior[name], cfg)
        except (ValueError, OSError) as error:
            report.update(status='invalid', error=str(error))
            continue
        if name == 'usagi':
            report['diversity'] = diversity(rows)
        if errors:
            report.update(status='failed', rejected=len(errors), errors=errors)
        else:
            report.update(status='done')
            checked.extend(rows)
    summary = dict(batches=progress, items=len(checked), candidates=len(checked) * cfg['k'],
                   rejected=sum(row['rejected'] for row in progress.values()),
                   statuses=Counter(row['status'] for row in progress.values()))
    atomic_write(work / 'progress.json', json.dumps(summary, ensure_ascii=False, indent=2) + '\n')
    atomic_write(work / 'checked.jsonl', jsonl(checked))
    return summary


if __name__ == '__main__':
    result = check()
    print(encode({key: val for key, val in result.items() if key != 'batches'}))
    for number, batch in result['batches'].items():
        if 'diversity' in batch:
            print(number, '우사기 조합', encode(batch['diversity']))
        if batch['status'] in ('invalid', 'failed'):
            print(number, encode(batch))
    raise SystemExit(int(bool({'invalid', 'failed'} & result['statuses'].keys())))
