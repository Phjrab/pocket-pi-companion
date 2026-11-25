import os
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

from pocket_pi.original_ascii import HTML_SHA256, ZIP_NAME, digest, install, reference_routes, verify

ORIGINAL = os.environ.get('POCKET_PI_ORIGINAL_ASCII_ZIP')


class OriginalAsciiTests(unittest.TestCase):
    def test_unreviewed_archive_cannot_create_installation(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / 'reference'
            with self.assertRaisesRegex(ValueError, 'ZIP SHA-256'):
                install(root, b'another archive')
            self.assertFalse(root.exists())

    @unittest.skipUnless(ORIGINAL, 'Use POCKET_PI_ORIGINAL_ASCII_ZIP to exercise the private official archive')
    def test_verified_runtime_has_only_chiikawa_and_rejects_mutated_files(self):
        archive = Path(ORIGINAL)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / 'reference'
            metadata = install(root, archive.read_bytes())
            self.assertEqual(metadata['enabled_characters'], ['chiikawa'])
            self.assertEqual((root / ZIP_NAME).read_bytes(), archive.read_bytes())
            with ZipFile(archive) as original:
                self.assertEqual(verify(root)['chiikawa/drawing.js'], original.read('chiikawa/drawing.js'))
                self.assertEqual((root / 'README.txt').read_bytes(), original.read('README.txt'))
            routes = reference_routes(root)
            self.assertEqual(digest(routes['reference/chiikawa/index.html'][1]), HTML_SHA256)
            self.assertFalse(any('usagi' in path or 'hachiware' in path for path in routes))
            with self.assertRaises(FileExistsError):
                install(root, archive.read_bytes())
            (root / 'chiikawa/drawing.js').write_text('altered')
            with self.assertRaisesRegex(ValueError, 'differs from creator ZIP'):
                reference_routes(root)
