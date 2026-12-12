"""Offline coverage of training inputs and labels without torch or a model."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import train_lora as train


def conversation(i):
    return [{'role': role, 'content': text} for role, text in [
        ('system', '기억을 확인해.'), ('user', '바다가 좋아.'), ('assistant', '기억할게.'),
        ('user', f'내가 좋아하는 게 뭐였지? {i}'), ('assistant', '바다야!')]]


class OfflineTokenizer:
    """Qwen3 marker fixture. Character IDs keep the decoded mask easy to check."""
    def apply_chat_template(self, messages, *, tokenize, add_generation_prompt, enable_thinking):
        if tokenize or not add_generation_prompt or enable_thinking:
            raise AssertionError('Expected a non-thinking generation prompt')
        prefix = ''.join(f"<|im_start|>{m['role']}\n{m['content']}<|im_end|>\n" for m in messages)
        return prefix + '<|im_start|>assistant\n<think>\n\n</think>\n\n'

    def encode(self, text, *, add_special_tokens):
        if add_special_tokens:
            raise AssertionError('No second set of special tokens')
        return list(map(ord, text))

    def convert_tokens_to_ids(self, symbol):
        return {'<|im_end|>': 151645}[symbol]


class TrainingTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.data = self.root / 'data'
        self.data.mkdir()
        self.cfg = train.load_config(train.ROOT / 'config.yaml')

    def write_rows(self, name, conversations):
        path = self.data / f'{name}.jsonl'
        path.write_text(''.join(json.dumps(dict(messages=c)) + '\n' for c in conversations))
        return path

    def test_defaults_and_invalid_config(self):
        self.assertEqual((self.cfg['model_name'], self.cfg['r'], self.cfg['alpha']),
                         ('Qwen/Qwen3-1.7B', 16, 32))
        self.assertEqual((self.cfg['batch_size'], self.cfg['grad_accum'], self.cfg['max_seq_len']),
                         (4, 4, 1024))
        self.assertEqual(self.cfg['general_ratio'], 0)
        path = self.root / 'config.yaml'
        for key, value in [('r', False), ('alpha', -2), ('dropout', 1), ('epochs', 0),
                           ('batch_size', 1.2), ('grad_accum', 0), ('max_seq_len', 0),
                           ('learning_rate', float('nan')), ('bf16', 'true'), ('general_ratio', .4),
                           ('revision', 'main'), ('model_name', 'wrong'), ('unknown', 1)]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                path.write_text(yaml.safe_dump(dict(self.cfg, **{key: value})))
                train.load_config(path)

    def test_schema_rejects_bad_roles_empty_text_and_control_tokens(self):
        row = conversation(1)
        valid = self.write_rows('train', [row, [row[0], *row[-2:]]])
        self.assertEqual(train.read_data(valid)[0], row)
        for broken in [row[1:], row[:-1], row[2:], row[:1], row + row[:2],
                       row[:-1] + [None], row[:-1] + [{'role': 'assistant', 'content': 2}]]:
            with self.assertRaises(ValueError):
                train.read_data(self.write_rows('broken', [broken]))
        for text in ('   ', '<|im_end|>', '<think>test', '</think>', '<tool_call>'):
            broken = deepcopy(row)
            broken[1]['content'] = text
            with self.assertRaises(ValueError):
                train.read_data(self.write_rows('broken', [broken]))
        with self.assertRaises(ValueError):
            train.read_data(self.write_rows('empty', []))

    def test_template_and_answer_only_labels(self):
        tokens = train.tokenize(conversation(7), OfflineTokenizer(), 512)
        ids, labels = tokens['input_ids'], tokens['labels']
        self.assertEqual(tokens['attention_mask'], [1] * len(ids))
        expected = ('<|im_start|>system\n기억을 확인해.<|im_end|>\n'
                    '<|im_start|>user\n바다가 좋아.<|im_end|>\n'
                    '<|im_start|>assistant\n기억할게.<|im_end|>\n'
                    '<|im_start|>user\n내가 좋아하는 게 뭐였지? 7<|im_end|>\n'
                    '<|im_start|>assistant\n<think>\n\n</think>\n\n')
        target = list(map(ord, '바다야!')) + [151645]
        self.assertEqual(ids, list(map(ord, expected)) + target)
        self.assertEqual(labels, [train.IGNORE] * len(expected) + target)
        with self.assertRaisesRegex(ValueError, 'max_seq_len'):
            train.tokenize(conversation(7), OfflineTokenizer(), len(ids) - 1)
        template = OfflineTokenizer()
        template.apply_chat_template = lambda *a, **kw: 'incompatible'
        with self.assertRaisesRegex(ValueError, 'non-thinking'):
            train.tokenize(conversation(7), template, 512)

    def test_dry_run_ten_rows_no_val_or_other_data(self):
        self.write_rows('train', map(conversation, range(11)))
        rows, val = train.training_data(self.root, self.cfg, True)
        self.assertEqual((rows, val), ([conversation(i) for i in range(10)], []))
        self.write_rows('train', map(conversation, range(9)))
        with self.assertRaises(ValueError):
            train.training_data(self.root, self.cfg, True)

    def test_optional_general_mix_and_heldout_isolation(self):
        self.write_rows('train', map(conversation, range(30)))
        self.write_rows('val', [conversation(30)])
        self.assertEqual(len(train.training_data(self.root, self.cfg, False)[0]), 30)
        self.write_rows('heldout', [conversation(31)])
        self.cfg.update(general_ratio=.25)
        self.write_rows('general', map(conversation, range(30, 42)))
        rows, val = train.training_data(self.root, self.cfg, False)
        self.assertEqual(len(rows), 40)
        self.assertEqual(val, [conversation(30)])
        self.assertNotIn(conversation(30), rows)
        self.assertNotIn(conversation(31), rows)
        self.assertEqual(train.training_data(self.root, self.cfg, False)[0], rows)
        self.write_rows('general', map(conversation, range(30, 41)))
        with self.assertRaisesRegex(ValueError, '10개'):
            train.training_data(self.root, self.cfg, False)

    def test_resume_ignores_incomplete_latest_save(self):
        with self.assertRaises(ValueError):
            train.latest_checkpoint(self.root)
        for step in [9, 10, 20]:
            folder = self.root / f'checkpoint-{step}'
            folder.mkdir()
            if step != 20:
                train.write_json(folder / 'progress.json', dict(train_seconds=step))
        self.assertEqual(train.latest_checkpoint(self.root).name, 'checkpoint-10')

    def test_refuse_mismatched_resume_or_adapter_overwrite(self):
        (self.root / 'config.yaml').write_text(yaml.safe_dump(self.cfg))
        self.write_rows('train', [conversation(1)])
        self.write_rows('val', [conversation(2)])
        (self.root / 'checkpoints').mkdir()
        (self.root / 'checkpoints/input.sha256').write_text('other data')
        with self.assertRaisesRegex(ValueError, '체크포인트'):
            train.run(self.root, resume=True)
        (self.root / 'outputs/adapter').mkdir(parents=True)
        with self.assertRaisesRegex(ValueError, '기존 학습'):
            train.run(self.root)


if __name__ == '__main__':
    unittest.main()
