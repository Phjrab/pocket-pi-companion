"""Round-trip a synthetic result without external tools or model downloads."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import bundle
import make_bundle


class BundleTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        out = self.root / 'outputs'
        (out / 'eval').mkdir(parents=True)
        inputs = [*make_bundle.TRAIN_FILES, 'data/train.jsonl', 'data/val.jsonl', 'data/heldout.jsonl']
        hashes = {}
        for name in inputs:
            path = self.root / name
            path.parent.mkdir(exist_ok=True)
            path.write_text(name)
            hashes[name] = bundle.sha(path)
        (self.root / 'manifest.json').write_text(json.dumps(dict(files=hashes, commit='test', splits={})))
        (out / 'train_log.json').write_text(json.dumps(dict(dry_run=False, config_sha256=hashes['config.yaml'])))
        for report in bundle.REPORTS:
            (out / 'eval' / report).write_text('{}')
        self.model = out / 'merged-Q4_K_M.gguf'
        self.model.write_bytes(b'GGUF sample')
        self.report = out / 'eval/summary.json'
        self.report.write_text(json.dumps(dict(status='complete', limit=None, models=dict(
            base=dict(sha256=bundle.BASE_SHA), merged=dict(sha256=bundle.sha(self.model))))))

    def test_archive_includes_only_evaluated_files_and_matching_sums(self):
        (self.root / 'outputs/adapter.gguf').write_bytes(b'stale')
        (self.root / 'outputs/.env').write_text('not in the result')
        result = bundle.package(self.root)
        self.assertEqual(result.with_suffix('.sha256').read_text().split()[0], bundle.sha(result))
        with zipfile.ZipFile(result) as z:
            self.assertEqual(set(z.namelist()), {'config.yaml', 'train_log.json', 'manifest.json',
                             self.model.name, 'SHA256SUMS', *(f'eval/{r}' for r in bundle.REPORTS)})
            for line in z.read('SHA256SUMS').decode().splitlines():
                expected, name = line.split('  ')
                self.assertEqual(sha256(z.read(name)).hexdigest(), expected)
        with self.assertRaises(ValueError):
            bundle.package(self.root)

    def test_modified_input_or_model_is_rejected(self):
        self.model.write_bytes(b'different')
        with self.assertRaisesRegex(ValueError, 'GGUF'):
            bundle.package(self.root)
        (self.root / 'data/train.jsonl').write_bytes(b'different')
        with self.assertRaisesRegex(ValueError, 'train.jsonl'):
            bundle.verify(self.root)

    def test_partial_requires_acknowledgement_and_smoke_is_never_exported(self):
        report = json.loads(self.report.read_text())
        for status, limit in (('partial', None), ('complete', 1), ('failed', None)):
            self.report.write_text(json.dumps(dict(report, status=status, limit=limit)))
            with self.assertRaises(ValueError):
                bundle.package(self.root)
        self.report.write_text(json.dumps(dict(report, status='partial')))
        bundle.package(self.root, allow_partial=True)

    def test_exporter_syntax_dependencies_and_files(self):
        for name in make_bundle.TRAIN_FILES:
            self.assertTrue((bundle.ROOT / name).is_file(), name)
        subprocess.run(['bash', '-n', bundle.ROOT / 'export_gguf.sh'], check=True)
        for line in (bundle.ROOT / 'requirements.txt').read_text().splitlines():
            if line and not line.startswith('#'):
                self.assertRegex(line, r'^[\w.-]+==[\w.]+$')
