"""Exercise the actual browser module with a virtual clock, without private assets."""
from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which('node'), 'Node.js is needed to exercise the browser choreography')
class ChoreographyTests(unittest.TestCase):
    def test_companion_scenarios(self):
        script = Path(__file__).resolve().with_name('reference_animation.mjs')
        result = subprocess.run(['node', '--test', str(script)], timeout=30,
                                capture_output=True, text=True, encoding='utf-8')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
