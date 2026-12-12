"""Verify an extracted input archive or return the evaluated GGUF with its evidence."""
import argparse
from datetime import date
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import zipfile

ROOT = Path(__file__).resolve().parent
BASE_SHA = 'd2387ca2dbfee2ffabce7120d3770dadca0b293052bc2f0e138fdc940d9bc7b5'
REPORTS = ('summary.json', 'base.json', 'lora.json', 'blind.csv', 'key.json')


def sha(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def check_file(root, name):
    path = root / name
    if (not path.is_file() or path.resolve() != path or not path.is_relative_to(root)
            or '..' in Path(name).parts or Path(name).is_absolute() or not path.stat().st_size):
        raise ValueError(f'경로 또는 파일 확인 필요 {name}')
    return path


def verify(root, *, configured=False):
    manifest = json.loads(check_file(root, 'manifest.json').read_text('utf-8'))
    files = manifest['files']
    required = {'config.yaml', 'train_lora.py', 'eval.py', 'export_gguf.sh', 'bundle.py',
                'data/train.jsonl', 'data/val.jsonl', 'data/heldout.jsonl'}
    if not required <= files.keys():
        raise ValueError('입력 묶음 필수 항목이 누락됐습니다.')
    for name, expected in files.items():
        path = check_file(root, name)
        if configured and name == 'config.yaml':
            continue
        if sha(path) != expected:
            raise ValueError(f'입력 해시 불일치 {name}')
    print('입력 검증 완료', manifest['commit'], manifest['splits'])


def package(root, allow_partial=False):
    verify(root, configured=True)
    files = {name: root / name for name in ('manifest.json', 'config.yaml')}
    for name in ['train_log.json', *(f'eval/{f}' for f in REPORTS)]:
        files[name] = check_file(root, 'outputs/' + name)
    log = json.loads(files['train_log.json'].read_text('utf-8'))
    if log['dry_run'] or log['config_sha256'] != sha(files['config.yaml']):
        raise ValueError('실제 학습 당시의 config.yaml과 로그를 사용하세요.')
    report = json.loads(files['eval/summary.json'].read_text('utf-8'))
    if report['status'] == 'partial' and not allow_partial:
        raise ValueError('미완료 응답을 검토한 뒤 --allow-partial로 재실행하세요.')
    if (report['status'] not in ('complete', 'partial') or report['limit'] is not None
            or report['models']['base']['sha256'] != BASE_SHA):
        raise ValueError('C1 기준 GGUF로 전체 평가를 실행하세요.')
    # Return only the variant identified by the full evaluation, never an old sibling.
    models = report['models']
    kind, = set(models) - {'base'}
    name = {'merged': 'merged-Q4_K_M.gguf', 'adapter': 'adapter.gguf'}[kind]
    files[name] = check_file(root, 'outputs/' + name)
    hashes = {key: sha(path) for key, path in files.items()}
    if hashes[name] != models[kind]['sha256']:
        raise ValueError('평가한 GGUF와 파일 해시가 다릅니다.')
    result = root / f'persona-lora-result-{date.today():%Y%m%d}.zip'
    if result.exists() or result.with_suffix('.sha256').exists():
        raise ValueError('기존 결과 ZIP과 해시를 별도 폴더로 옮기세요.')
    with TemporaryDirectory(dir=root) as temp:
        path = Path(temp) / result.name
        with zipfile.ZipFile(path, 'w', allowZip64=True) as archive:
            for key, source in sorted(files.items()):
                archive.write(source, key)
            archive.writestr('SHA256SUMS', ''.join(f'{hashes[k]}  {k}\n' for k in sorted(files)))
        digest = sha(path)
        path.rename(result)
    result.with_suffix('.sha256').write_text(f'{digest}  {result.name}\n', encoding='utf-8')
    print(result.name, digest)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('verify', 'result'))
    parser.add_argument('--allow-partial', action='store_true')
    args = parser.parse_args()
    try:
        if args.action == 'verify':
            verify(ROOT)
        else:
            package(ROOT, args.allow_partial)
    except (ValueError, OSError, KeyError) as exc:
        raise SystemExit(str(exc))
