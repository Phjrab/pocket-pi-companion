import os
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

from pocket_pi.original_ascii import (
    CHARACTERS, HTML_SHA256_BY_CHARACTER, ZIP_NAME, digest, install, reference_routes, verify,
)

ORIGINAL = os.environ.get('POCKET_PI_ORIGINAL_ASCII_ZIP')


class OriginalAsciiTests(unittest.TestCase):
    def test_unreviewed_archive_cannot_create_installation(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / 'reference'
            with self.assertRaisesRegex(ValueError, 'ZIP SHA-256'):
                install(root, b'another archive')
            self.assertFalse(root.exists())

    def test_route_selection_does_not_accept_paths(self):
        with self.assertRaisesRegex(ValueError, 'Unsupported original ASCII character'):
            reference_routes('/nonexistent', character='../usagi')

    @unittest.skipUnless(ORIGINAL, 'Use POCKET_PI_ORIGINAL_ASCII_ZIP to exercise the private official archive')
    def test_release_serves_only_the_selected_verified_original(self):
        archive = Path(ORIGINAL)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / 'reference'
            metadata = install(root, archive.read_bytes())
            self.assertEqual(metadata['enabled_characters'], list(CHARACTERS))
            self.assertEqual((root / ZIP_NAME).read_bytes(), archive.read_bytes())
            with ZipFile(archive) as original:
                self.assertEqual(verify(root), {name: original.read(name) for name in original.namelist()})
            for name in CHARACTERS:
                with self.subTest(character=name):
                    routes = reference_routes(root, character=name)
                    self.assertEqual(digest(routes[f'reference/{name}/index.html'][1]),
                                     HTML_SHA256_BY_CHARACTER[name])
                    self.assertIn(f'data-character="{name}"'.encode(),
                                  routes['reference-stage/index.html'][1])
                    self.assertEqual(sum(route.endswith('/index.html') for route in routes), 2)
                    self.assertNotIn(f'reference/{name}/template.html', routes)
            for name in CHARACTERS:
                drawing = root / name / 'drawing.js'
                contents = drawing.read_bytes()
                drawing.write_bytes(b'altered')
                with self.assertRaisesRegex(ValueError, 'differs from creator ZIP'):
                    reference_routes(root, character=name)
                drawing.write_bytes(contents)

    @unittest.skipUnless(ORIGINAL, 'Use POCKET_PI_ORIGINAL_ASCII_ZIP to exercise the private official archive')
    def test_separate_three_character_release_preserves_legacy_and_settings(self):
        archive = Path(ORIGINAL).read_bytes()
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            legacy = home / 'reference-v1'
            install(legacy, archive, character='chiikawa')
            settings = home / 'settings.json'
            settings.write_bytes(b'{"character":"chiikawa","visual_mode":"ascii","volume":14}')
            before = {path.relative_to(home): path.read_bytes() for path in home.rglob('*') if path.is_file()}
            with self.assertRaises(FileExistsError):
                install(legacy, archive)
            release = home / 'reference-v2'
            install(release, archive)
            for name in CHARACTERS:
                self.assertIn(f'reference/{name}/index.html', reference_routes(release, character=name))
            self.assertIn('reference/chiikawa/index.html', reference_routes(legacy))
            self.assertEqual({path: (home / path).read_bytes() for path in before}, before)
