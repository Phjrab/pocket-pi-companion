"""Create stable, local writing assignments. Never replace existing work."""
import yaml

from dataset import CATEGORIES, ROOT, WORK, atomic_write, batches, jsonl, settings


def load_seeds():
    seeds = yaml.safe_load((ROOT / 'situations.yaml').read_text('utf-8'))
    if set(seeds) != set(CATEGORIES):
        raise ValueError('상황 카테고리 누락 또는 오타')
    seen = set()
    for category, values in seeds.items():
        if not isinstance(values, list) or len(values) < 20:
            raise ValueError(category)
        for seed in values:
            if category == 'memory':
                if not seed['answer'] or seed['answer'] not in seed['fact'] or seed['answer'] in seed['user']:
                    raise ValueError(seed)
                seed = seed['user']
            if not isinstance(seed, str) or not seed.strip() or seed in seen:
                raise ValueError(seed)
            seen.add(seed)
    return seeds


def plan():
    return {f'{i:03}': rows for i, rows in enumerate(batches(load_seeds(), settings()['batch_size']), 1)}


def prepare(work=WORK):
    created = 0
    for number, rows in plan().items():
        path = work / 'batches' / f'{number}.todo.jsonl'
        if path.exists():
            if path.read_text('utf-8') != jsonl(rows):
                raise ValueError(f'기존 작업과 설정이 다릅니다. {path}')
            continue
        atomic_write(path, jsonl(rows))
        created += 1
    return created


if __name__ == '__main__':
    print(f'새로 준비한 배치 {prepare()}개 · {WORK / "batches"}')
