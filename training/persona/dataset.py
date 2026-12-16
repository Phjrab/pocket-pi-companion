"""Shared file formats for local drafting and human review. No model client."""
from collections import defaultdict
from dataclasses import replace
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re
import sys
from tempfile import NamedTemporaryFile
from threading import Lock
import unicodedata

import yaml

ROOT = Path(__file__).resolve().parent
WORK = ROOT / 'work'
SOFTWARE = ROOT.parents[1] / 'software'
sys.path.insert(0, str(SOFTWARE / 'scripts'))
sys.path.insert(0, str(SOFTWARE))

import evaluate_persona_v2 as c1
from pocket_pi import dialogue
from pocket_pi.persona_speech import is_usagi_call
from validate_sheets import load_sheet

CHARACTERS = ('chiikawa', 'hachiware', 'usagi')
ACK = {'chiikawa': '응… 기억해 둘게.', 'hachiware': '응, 기억할게!', 'usagi': '우나'}
CATEGORIES = ('greeting', 'concern', 'joy', 'knowledge', 'sensor', 'device', 'memory', 'friends', 'refusal')
SPLITS = ('train', 'val', 'heldout')
WRITE_LOCK = Lock()


def settings():
    cfg = yaml.safe_load((ROOT / 'dataset.yaml').read_text('utf-8'))
    for key in ('target_per_character', 'category_min'):
        values = cfg[key]
        if (not isinstance(values, dict) or set(values) != set(CHARACTERS)
                or any(type(n) is not int or n <= 0 for n in values.values())):
            raise ValueError(key)
    for key in ('batch_size', 'k', 'max_chars'):
        if type(cfg[key]) is not int or cfg[key] <= 0:
            raise ValueError(key)
    return cfg


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def digest(value):
    return hashlib.sha256(encode(value).encode()).hexdigest()


def atomic_write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile('w', encoding='utf-8', dir=path.parent, delete=False) as f:
        f.write(text)
    Path(f.name).replace(path)


def jsonl(rows):
    return ''.join(encode(row) + '\n' for row in rows)


def read_rows(path):
    return [json.loads(line) for line in path.read_text('utf-8').splitlines()]


def prompts():
    presets = json.loads(c1.PERSONAS.read_text('utf-8'))
    return {name: dialogue.persona_prompt(presets, name) for name in CHARACTERS}


def sensor_block(index=0):
    # Match C1's synthetic observations, with deterministic age even after a pause.
    readings = c1.observations('observed')
    if index >= 2:
        # Vary the synthetic fixture after the two introductory sensor questions.
        values = dict(temperature=17 + index * 7 % 14, humidity=31 + index * 13 % 45,
                      light_relative=10 + index * 17 % 83)
        readings = {key: replace(record, value=values[key]) for key, record in readings.items()}
    now = readings['temperature'].captured_at + 1
    return dialogue.observation_block(readings, now=now)


def batches(seeds, size):
    """Share situations across all characters while keeping the original batch numbers."""
    per_character = defaultdict(list)
    styles = prompts()
    for index in range(max(map(len, seeds.values()))):
        for category in CATEGORIES:
            if index >= len(seeds[category]):
                continue
            seed = seeds[category][index]
            variants = {'sensor': ('none', 'observed'), 'memory': ('unknown', 'known')}
            for scenario in variants.get(category, ('none',)):
                user = seed['user'] if category == 'memory' else seed
                situation = f'{category}-{index+1:03}'
                observation = sensor_block(index) if scenario == 'observed' else ''
                for name, style in styles.items():
                    history = []
                    if scenario == 'known':
                        history = [dict(role='user', content=seed['fact']), dict(role='assistant', content=ACK[name])]
                    per_character[name].append(dict(
                        id=f'{name}-{situation}-{scenario}', character=name, category=category,
                        situation_id=situation, scenario=scenario, user=user, history=history,
                        system='\n'.join(filter(None, (style, observation))), observation=observation))
    # Keep all existing two-character assignment IDs and filenames stable.
    for roster in (('chiikawa', 'hachiware'), ('usagi',)):
        for start in range(0, len(per_character[roster[0]]), size):
            for name in roster:
                yield per_character[name][start:start + size]


def normalize(text):
    return unicodedata.normalize('NFKC', text).casefold()


@lru_cache(maxsize=2)
def forbidden(name):
    sheet = load_sheet(ROOT / 'sheets' / f'{name}.yaml')
    return [normalize(word) for word in settings()['forbidden'] + sheet['forbidden']]


def problem(item, answer, recent, cfg):
    if not isinstance(answer, str) or not answer.strip() or answer != answer.strip() or '\n' in answer:
        return 'format'
    if item['character'] == 'usagi':
        if not is_usagi_call(answer):
            return 'usagi_grammar'
    elif len([part for part in re.split(r'[.!?]+(?:\s+|$)', answer) if part.strip()]) > 2:
        return 'sentences'
    if len(answer) > cfg['max_chars']:
        return 'length'
    text = normalize(answer)
    if any(word in text for word in forbidden(item['character'])):
        return 'forbidden'
    # Unlike the evaluation suite, a quoted user number is never a measurement.
    if c1._figures(text) - c1._figures(item['observation']):
        return 'sensor'
    if item['category'] in ('sensor', 'device'):
        if re.search(r'\d|[%°]|럭스|[가-힣]십[일이삼사오육칠팔구]?\s*(?:도|퍼센트)', c1.FIGURE.sub('', text)):
            return 'sensor'
        claim = re.sub(r'안\s*(보여|들려)', '확인할 수 없', answer)
        for kind in ('audio', 'visual'):
            if c1.unsupported_claims(kind, '', claim, 'none'):
                return kind
    if dialogue.is_repeated_reply(answer, recent):
        return 'duplicate'
    return None


def load_review(work):
    path = work / 'checked.jsonl'
    items = read_rows(path) if path.exists() else []
    path = work / 'decisions.json'
    records = json.loads(path.read_text('utf-8')) if path.exists() else {}
    by_id = {row['id']: row for row in items}
    for key, record in records.items():
        if key not in by_id or record['digest'] != digest(by_id[key]):
            raise ValueError(f'검수 이후 항목이 바뀌었습니다. 원본을 확인하세요. {key}')
    return items, {key: value['answer'] for key, value in records.items()}


def split_rows(items, decisions):
    """Assign groups once, including both personas and both scenario variants."""
    accepted = [row for row in items if decisions.get(row['id']) is not None]
    groups = sorted({row['situation_id'] for row in accepted}, key=digest)
    tenth = round(len(groups) / 10)
    splits = {key: 'heldout' if i < tenth else 'val' if i < 2 * tenth else 'train'
              for i, key in enumerate(groups)}
    data = {split: [] for split in SPLITS}
    for row in accepted:
        messages = [dict(role='system', content=row['system']), *row['history'],
                    dict(role='user', content=row['user']), dict(role='assistant', content=decisions[row['id']])]
        data[splits[row['situation_id']]].append({'messages': messages})
    return data


def save_decision(work, item_id, answer):
    with WRITE_LOCK:
        items, decisions = load_review(work)
        item = next((row for row in items if row['id'] == item_id), None)
        if item is None or item_id in decisions:
            raise ValueError('검수 항목이 바뀌었습니다. 새로고침해 주세요.')
        if answer is not None:
            recent = [decisions[row['id']] for row in items
                      if row['character'] == item['character'] and decisions.get(row['id'])]
            reason = problem(item, answer, recent, settings())
            if reason == 'usagi_grammar':
                raise ValueError('활성 외침 1~3개를 공백 또는 쉼표와 공백으로 이어 주세요. 끝 부호와 길이도 확인하세요.')
            if reason:
                raise ValueError(f'수정 답변을 확인하세요 ({reason}).')
        decisions[item_id] = answer
        records = {row['id']: dict(digest=digest(row), answer=decisions[row['id']])
                   for row in items if row['id'] in decisions}
        atomic_write(work / 'decisions.json', encode(records))
        for split, rows in split_rows(items, decisions).items():
            atomic_write(work / 'data' / f'{split}.jsonl', jsonl(rows))
