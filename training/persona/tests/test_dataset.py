from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import warnings
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import check_batch
import dataset as ds
import make_bundle
import prepare_batches
from pocket_pi import dialogue
from pocket_pi.voice import CancelToken


class DatasetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = prepare_batches.plan()
        cls.rows = cls.plan['001']
        cls.cfg = ds.settings()

    def setUp(self):
        self.work = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.dir = self.work / 'batches'

    def test_coverage_and_scenarios(self):
        rows = [item for batch in self.plan.values() for item in batch]
        self.assertEqual(len({row['id'] for row in rows}), len(rows))
        self.assertEqual(set(row['character'] for row in rows), set(ds.CHARACTERS))
        self.assertGreaterEqual(len(rows), sum(self.cfg['target_per_character'].values()))
        for name in ds.CHARACTERS:
            counts = Counter(row['category'] for row in rows if row['character'] == name)
            self.assertEqual(set(counts), set(ds.CATEGORIES))
            self.assertGreaterEqual(min(counts.values()), 20)
        for row in rows:
            self.assertEqual(bool(row['history']), row['scenario'] == 'known')
            self.assertEqual(bool(row['observation']), row['scenario'] == 'observed')
        self.assertGreater(len({row['observation'] for row in rows}), 3)

    def test_system_matches_runtime_conversation_path(self):
        presets = json.loads(ds.c1.PERSONAS.read_text('utf-8'))
        for row in (self.rows[0], self.rows[5], self.plan['002'][5]):
            style = dialogue.persona_prompt(presets, row['character'])
            cfg = dict(provider='local', endpoint='http://127.0.0.1:18080/v1/chat/completions',
                       sensor_block=bool(row['observation']), observations=ds.c1.observations(row['scenario']))
            with patch.object(dialogue, 'LocalLLM') as model:
                model.return_value.reply.return_value = '우리 나란히 걷자.'
                dialogue.reply('우리 꽃길을 걷자.', CancelToken(), row['character'], (), style, cfg)
            self.assertEqual(model.call_args.kwargs['system_prompt'], row['system'])

    def test_usagi_append_only_runtime_prompt_and_history(self):
        self.assertEqual([self.plan[key][0]['character'] for key in ('001', '002', '003', '044', '045')],
                         ['chiikawa', 'hachiware', 'chiikawa', 'hachiware', 'usagi'])
        style = dialogue.persona_prompt(json.loads(ds.c1.PERSONAS.read_text('utf-8')), 'usagi')
        for batch in self.plan.values():
            for row in batch:
                if row['character'] == 'usagi':
                    self.assertEqual(row['system'], style + ('\n' + row['observation'] if row['observation'] else ''))
                    if row['history']:
                        self.assertTrue(ds.is_usagi_call(row['history'][-1]['content']))

    def test_usagi_batch_filters_and_diversity(self):
        rows = self.plan['045'][:1]
        self.enterContext(patch.object(check_batch, 'plan', return_value={'045': rows}))
        ds.atomic_write(self.dir / '045.todo.jsonl', ds.jsonl(rows))

        def inspect(answers):
            ds.atomic_write(self.dir / '045.done.jsonl', ds.jsonl([dict(id=rows[0]['id'], candidates=answers)]))
            return check_batch.check(self.work)['batches']['045']

        first = inspect(['야하!', '우라라, 우나?', '우라! 야하! 우나라'])
        self.assertEqual(first['errors'][0]['reason'], 'usagi_grammar')
        self.assertFalse(ds.load_review(self.work)[0])
        duplicate = inspect(['야하!', '우나 우라', '우나, 우라'])
        self.assertEqual(duplicate['errors'][0]['reason'], 'duplicate')
        good = inspect(['우나', '우라라! 야하! 우라!', '우라라, 우나?'])
        self.assertEqual(good['status'], 'done')
        self.assertEqual(good['diversity'], dict(valid=3, unique=3, authored=1, new=2, only_authored=False))
        with self.assertRaises(ValueError):
            ds.save_decision(self.work, rows[0]['id'], '우나! (반가워)')
        ds.save_decision(self.work, rows[0]['id'], '우라라? 우나…')
        self.assertEqual(ds.load_review(self.work)[1][rows[0]['id']], '우라라? 우나…')

    def test_preparation_preserves_done_and_rejects_drift(self):
        self.assertEqual(prepare_batches.prepare(self.work), len(self.plan))
        done = self.dir / '001.done.jsonl'
        done.write_text('unchanged')
        self.assertEqual(prepare_batches.prepare(self.work), 0)
        self.assertEqual(done.read_text(), 'unchanged')
        (self.dir / '001.todo.jsonl').write_text('old')
        with self.assertRaises(ValueError):
            prepare_batches.prepare(self.work)

    def test_filters(self):
        def problem(index, answer, recent=()):
            return ds.problem(self.rows[index], answer, recent, self.cfg)
        for value in ('26도야.', '２６℃', '온도는 27', '40 lx', '습도는 60퍼센트'):
            self.assertEqual(problem(4, value), 'sensor')
        self.assertIsNone(problem(5, '26도야. 습도는 55%야.'))
        self.assertEqual(problem(5, '온도는 55도야.'), 'sensor')
        self.assertEqual(problem(6, '소리가 들렸어.'), 'audio')
        self.assertEqual(problem(6, '인형이 보여.'), 'visual')
        self.assertIsNone(problem(6, '인형이 안 보여.'))
        self.assertEqual(problem(0, '안녕, 고객님.'), 'forbidden')
        self.assertEqual(problem(0, '아' * (self.cfg['max_chars'] + 1)), 'length')
        self.assertEqual(problem(0, '응. 응. 응.'), 'sentences')
        self.assertEqual(problem(0, '아주 오래 기다렸던 소풍이라서 무척 기뻐!', ['아주 오래 기다렸던 소풍이라서 무척 기뻐.']), 'duplicate')

    def test_fail_closed_and_resume(self):
        answers = ['바람을 쐬자.', '내 옆에 앉아.', '우리 같이 쉴까?']
        assignments = {'001': self.rows[:1], '002': self.plan['002'][:1], '003': self.plan['003'][:1]}
        self.enterContext(patch.object(check_batch, 'plan', return_value=assignments))
        for num, batch in assignments.items():
            ds.atomic_write(self.dir / f'{num}.todo.jsonl', ds.jsonl(batch))
            ds.atomic_write(self.dir / f'{num}.done.jsonl', ds.jsonl([dict(id=batch[0]['id'], candidates=answers)]))
        result = check_batch.check(self.work)
        self.assertEqual(result['rejected'], 3)
        self.assertEqual(result['items'], 2)
        self.assertEqual(result['batches']['003']['status'], 'failed')
        wrong = self.dir / '001.done.jsonl'
        for content in ('{', '{}\n', ds.jsonl([dict(id=self.rows[0]['id'], candidates=['한 개'])])):
            wrong.write_text(content)
            result = check_batch.check(self.work)
            self.assertEqual(result['batches']['001']['status'], 'invalid')
            self.assertNotIn(self.rows[0]['id'], {item['id'] for item in ds.load_review(self.work)[0]})

    def test_review_cannot_accept_stale_or_invalid_edit(self):
        queue = self.work / 'checked.jsonl'
        ds.atomic_write(queue, ds.jsonl(self.rows))
        key = self.rows[4]['id']
        with self.assertRaises(ValueError):
            ds.save_decision(self.work, key, '23도야.')
        ds.save_decision(self.work, key, None)
        with self.assertRaises(ValueError):
            ds.save_decision(self.work, key, '모르겠어.')
        self.assertEqual(ds.load_review(self.work)[1], {key: None})
        ds.atomic_write(queue, ds.jsonl(self.rows[:4]))
        with self.assertRaises(ValueError):
            ds.load_review(self.work)

    def test_no_situation_leakage_and_chatml(self):
        items = self.rows + self.plan['002']
        splits = ds.split_rows(items, {row['id']: '답변' for row in items})
        seen = set()
        for split in ('train', 'val', 'heldout'):
            users = set()
            for row in splits[split]:
                self.assertEqual(set(row), {'messages'})
                roles = [msg['role'] for msg in row['messages']]
                self.assertIn(roles, [['system', 'user', 'assistant'], ['system', 'user', 'assistant', 'user', 'assistant']])
                users.add(row['messages'][-2]['content'])
            self.assertTrue(users.isdisjoint(seen))
            self.assertTrue(users)
            seen.update(users)
        self.assertEqual(len(seen), 21)

    def test_bundle_allowlist_hashes_and_reproducibility(self):
        stamp = datetime(2026, 12, 12, tzinfo=timezone.utc)
        dist = self.work / 'dist'

        def build():
            return make_bundle.build(self.work, self.work, dist, 'a' * 40, stamp)

        items = [dict(row, candidates=['미채택 답변']) for row in self.rows]
        ds.atomic_write(self.work / 'checked.jsonl', ds.jsonl(items))
        with self.assertRaises(ValueError):
            build()
        for i, row in enumerate(items):
            text = None if i == 0 else f'테스트{hashlib.sha256(row["id"].encode()).hexdigest()[:12]}'
            if row['category'] in ('device', 'sensor'):
                text = None
            ds.save_decision(self.work, row['id'], text)
        with warnings.catch_warnings(record=True) as notices:
            warnings.simplefilter('always')
            with self.assertRaisesRegex(ValueError, 'T6'):
                build()
            for name in (*make_bundle.TRAIN_FILES, '.env', 'candidates.jsonl'):
                (self.work / name).write_text(name)
            path = build()
            content = path.read_bytes()
            self.assertEqual(build().read_bytes(), content)
            self.assertTrue(any('최소 수' in str(notice.message) for notice in notices))
        self.assertEqual(path.with_suffix('.sha256').read_text().split()[0], hashlib.sha256(content).hexdigest())
        with zipfile.ZipFile(path) as archive:
            self.assertEqual(archive.read('eval/usagi.gbnf').decode(), dialogue.persona_speech.USAGI_REPLY_GRAMMAR)
            self.assertEqual(archive.read('eval/usagi_vocab.json'),
                             (ds.SOFTWARE / 'pocket_pi/config/usagi_vocab.json').read_bytes())
            manifest = json.loads(archive.read('manifest.json'))
            self.assertEqual(archive.read('manifest.json'), (dist / 'manifest.json').read_bytes())
            self.assertEqual(set(archive.namelist()), set(manifest['files']) | {'manifest.json'})
            self.assertTrue({'.env', 'candidates.jsonl', 'decisions.json'}.isdisjoint(archive.namelist()))
            for key, digest in manifest['files'].items():
                self.assertEqual(digest, hashlib.sha256(archive.read(key)).hexdigest())
                self.assertNotIn('미채택 답변'.encode(), archive.read(key))
            self.assertEqual(len(json.loads(archive.read('eval/persona-quality/questions.json'))['standard']), 17)
