"""Exercise the actual browser module with a virtual clock, without private assets."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


WEB = Path(__file__).resolve().parents[1] / 'pocket_pi' / 'three_d_web'


@unittest.skipUnless(shutil.which('node'), 'Node.js is needed to exercise the browser choreography')
class ChoreographyTests(unittest.TestCase):
    def test_companion_scenarios(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            # Use the same module names as the production ReferenceView routes.
            (root / 'package.json').write_text(json.dumps({'type': 'module'}))
            shutil.copyfile(WEB / 'reference_runtime.js', root / 'pocket-pi-reference-runtime.js')
            shutil.copyfile(WEB / 'reference_bridge.js', root / 'pocket-pi-bridge.js')
            shutil.copyfile(Path(__file__).with_name('reference_animation.mjs'), root / 'test.mjs')
            result = subprocess.run(['node', '--test', 'test.mjs'], cwd=root, timeout=30,
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
