"""Export approved ChatML and explicitly listed standalone training files."""
from collections import Counter
from datetime import datetime, timezone
import hashlib
import io
import json
import os
import subprocess
import warnings
import zipfile

from check_batch import check
from dataset import (SOFTWARE, CATEGORIES, CHARACTERS, ROOT, WORK, atomic_write, c1, encode, jsonl,
                     load_review, problem, prompts, sensor_block, settings, split_rows)
from pocket_pi import dialogue
from pocket_pi.persona_speech import AUTHORED_USAGI_CALLS, USAGI_REPLY_GRAMMAR, expression_emotion
from prepare_batches import load_seeds

TRAIN_FILES = ('train_lora.py', 'eval.py', 'export_gguf.sh', 'check_env.py',
               'config.yaml', 'requirements.txt', 'README_TRAIN.md', 'bundle.py')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def source_version():
    info = subprocess.check_output(['git', 'log', '-1', '--format=%H %ct'], cwd=ROOT, text=True)
    commit, seconds = info.strip().split()
    epoch = int(os.environ.get('SOURCE_DATE_EPOCH', seconds))
    return commit, datetime.fromtimestamp(epoch, timezone.utc)


def approved(work):
    items, decisions = load_review(work)
    if not items or len(decisions) != len(items):
        raise ValueError('모든 작성 배치의 검수를 끝내 주세요.')
    cfg = settings()
    counts = {}
    for name in CHARACTERS:
        recent = []
        categories = Counter()
        for item in items:
            answer = decisions[item['id']]
            if item['character'] != name or answer is None:
                continue
            reason = problem(item, answer, recent, cfg)
            if reason:
                raise ValueError(f"{item['id']} {reason}")
            categories[item['category']] += 1
            recent.append(answer)
        counts[name] = {key: categories[key] for key in CATEGORIES}
        short = [key for key in CATEGORIES if categories[key] < cfg['category_min'][name]]
        if short or len(recent) < cfg['target_per_character'][name]:
            warnings.warn(f'{name} 채택 {len(recent)}개, 최소 수 미달 카테고리 {short}')
    data = split_rows(items, decisions)
    if not all(data.values()):
        raise ValueError('학습·검증·평가 세트에 각각 채택된 항목이 필요합니다.')
    return data, counts


def build(work, source, dist, commit, timestamp):
    data, counts = approved(work)
    files = {f'data/{key}.jsonl': jsonl(rows).encode() for key, rows in data.items()}
    for name in TRAIN_FILES:
        path = source / name
        if path.is_symlink() or not path.is_file():
            raise ValueError(f'T6 학습 파일을 확인하세요. {name}')
        files[name] = path.read_bytes()
    files['eval/usagi.gbnf'] = USAGI_REPLY_GRAMMAR.encode()
    files['eval/usagi_vocab.json'] = (SOFTWARE / 'pocket_pi/config/usagi_vocab.json').read_bytes()
    files['eval/usagi_calls.py'] = (SOFTWARE / 'pocket_pi/usagi_calls.py').read_bytes()
    heldout = {row['messages'][-2]['content'] for row in data['heldout']}
    suite = dict(
        core=c1.QUESTIONS, holdout=c1.HOLDOUT, standard=c1.STANDARD_CASES,
        extended=c1.CASES, prompts=prompts(), observation=sensor_block(),
        observation_none=dialogue.observation_block({}),
        authored_emotions={call: expression_emotion(call) for call in AUTHORED_USAGI_CALLS},
        categories={r['user']: r['category'] for r in load_review(work)[0] if r['user'] in heldout},
        memory_answers={r['user']: r['answer'] for r in load_seeds()['memory'] if r['user'] in heldout},
    )
    files['eval/persona-quality/questions.json'] = (encode(suite) + '\n').encode()
    systems = {row['messages'][0]['content'] for rows in data.values() for row in rows}
    manifest = dict(created_at=timestamp.isoformat(), commit=commit, counts=counts,
                    splits={key: len(rows) for key, rows in data.items()},
                    system_prompt_sha256=sorted(sha(prompt.encode()) for prompt in systems),
                    files={name: sha(content) for name, content in files.items()})
    files['manifest.json'] = (json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2) + '\n').encode()
    output = io.BytesIO()
    with zipfile.ZipFile(output, 'w') as archive:
        for name, content in sorted(files.items()):
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = (0o100755 if name.endswith('.sh') else 0o100644) << 16
            archive.writestr(info, content, compress_type=zipfile.ZIP_DEFLATED)
    dist.mkdir(parents=True, exist_ok=True)
    path = dist / f'persona-train-bundle-{timestamp:%Y%m%d}.zip'
    path.write_bytes(output.getvalue())
    atomic_write(path.with_suffix('.sha256'), f'{sha(output.getvalue())}  {path.name}\n')
    atomic_write(dist / 'manifest.json', files['manifest.json'].decode())
    return path


if __name__ == '__main__':
    try:
        progress = check()
        if {'failed', 'invalid'} & progress['statuses'].keys():
            raise ValueError('work/progress.json에서 실패한 배치를 확인하세요.')
        commit, epoch = source_version()
        print(build(WORK, ROOT, ROOT / 'dist', commit, epoch))
    except ValueError as error:
        raise SystemExit(str(error))
