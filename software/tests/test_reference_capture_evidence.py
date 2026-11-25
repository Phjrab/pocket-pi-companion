"""The proof must reject blank, stale-cache and wrong-foreground captures."""
import importlib.util
from pathlib import Path
import unittest

from PIL import Image, ImageDraw

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/reference_capture_evidence.py'
spec = importlib.util.spec_from_file_location('reference_capture_evidence', SCRIPT)
evidence = importlib.util.module_from_spec(spec)
spec.loader.exec_module(evidence)


class CompositionEvidenceTests(unittest.TestCase):
    def art(self, offset=0):
        image = Image.new('RGB', (240, 180), (6, 7, 11))
        draw = ImageDraw.Draw(image)
        for y in (60, 75, 90):
            draw.text((60+offset, y), '..oOOOooOOo..', fill=(205, 178, 145))
        return image

    def test_composite_requires_background_and_matching_foreground(self):
        current = self.art()
        match = evidence.compare_pixels(current, current.copy())
        self.assertTrue(match['matches'])
        self.assertEqual(match['foreground_iou'], 1)
        self.assertIsNotNone(match['foreground_roi'])
        for stale in (self.art(offset=50), Image.new('RGB', current.size, (6, 7, 11)),
                      Image.new('RGB', current.size, 'white')):
            self.assertFalse(evidence.compare_pixels(current, stale)['matches'])

    def test_wrong_geometry_is_rejected(self):
        with self.assertRaises(evidence.EvidenceError):
            evidence.compare_pixels(self.art(), Image.new('RGB', (241, 180)))

    def test_creator_inline_blocks_are_hashed_and_external_code_is_rejected(self):
        valid = b'<script>one\r\n</script><script>two</script><script>three</script>'
        normalized = valid.replace(b'\r\n', b'\n')
        self.assertEqual(evidence.original_script_hashes(valid), evidence.original_script_hashes(normalized))
        self.assertNotEqual(evidence.original_script_hashes(valid), evidence.original_script_hashes(valid.replace(b'two', b'changed')))
        with self.assertRaises(evidence.EvidenceError):
            evidence.original_script_hashes(valid.replace(b'<script>', b'<script src="other.js">', 1))


if __name__ == '__main__':
    unittest.main()
