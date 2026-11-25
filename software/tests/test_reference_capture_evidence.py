"""Regression coverage for the reference acceptance harness and its evidence."""
import json
from pathlib import Path
import subprocess
import sys
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from PIL import Image, ImageDraw

from pocket_pi import three_d

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
with patch.object(sys, 'path', [str(SCRIPTS), *sys.path]):
    import check_reference_app_session as harness
    import reference_capture_evidence as evidence


class BrowserInspectionTests(unittest.TestCase):
    def test_3d_browser_launch_uses_subprocess_api_through_inspection(self):
        with patch.object(three_d, 'assets', return_value={}):
            self.assert_browser_launch(three_d.ThreeDView(None, None, None))

    @unittest.skipUnless(hasattr(three_d, 'EmbeddedBrowserView'), 'Requires a product with an embedded original view')
    def test_reference_browser_launch_uses_subprocess_api_through_inspection(self):
        from pocket_pi.reference_view import ReferenceView

        view = ReferenceView(None, None, None, character='chiikawa')
        with patch.object(view, '_load_routes', return_value={}):
            self.assert_browser_launch(view)

    def assert_browser_launch(self, view):
        session = harness.Acceptance.__new__(harness.Acceptance)
        session.args = SimpleNamespace(no_capture=False)
        server = Mock(server_port=12345)
        process = Mock(pid=456)
        process.wait.side_effect = [subprocess.TimeoutExpired('chromium', 2), 0]
        fake_os = SimpleNamespace(environ={'DISPLAY': ':42'}, killpg=Mock())
        launcher = Mock(return_value=process)
        service = SimpleNamespace(BaseHTTPRequestHandler=three_d.http.server.BaseHTTPRequestHandler,
                                  ThreadingHTTPServer=Mock(return_value=server))
        with (patch.object(three_d, 'sys', SimpleNamespace(platform='linux')),
              patch.object(three_d, 'os', fake_os),
              patch.object(three_d, 'shutil', SimpleNamespace(which=Mock(return_value='/fake/chromium'))),
              patch.object(three_d, 'http', SimpleNamespace(server=service)),
              patch.object(subprocess, 'Popen', launcher)):
            with session.browser_inspection():
                view._launch()
                try:
                    self.assertIsNone(view.error)
                    self.assertIs(view._process, process)
                    self.assertIs(three_d.subprocess.DEVNULL, subprocess.DEVNULL)
                    self.assertIs(three_d.subprocess.TimeoutExpired, subprocess.TimeoutExpired)
                    self.assertIs(three_d.subprocess.PIPE, subprocess.PIPE)
                    command, = launcher.call_args.args
                    self.assertEqual(command[-2:], ['--remote-debugging-address=127.0.0.1', '--remote-debugging-port=0'])
                    self.assertEqual(launcher.call_args.kwargs, {
                        'stdin': subprocess.DEVNULL, 'stdout': subprocess.DEVNULL,
                        'stderr': subprocess.DEVNULL, 'start_new_session': True,
                    })
                finally:
                    view._dispose(view._server, view._process, view._profile)
                self.assertEqual(process.wait.call_count, 2)
            self.assertIs(three_d.subprocess, subprocess)

    def test_other_subprocess_commands_are_preserved(self):
        module = Mock()
        proxy = evidence.InspectableSubprocess(module)
        for command in (('tool', '--option'), ('chromium', '--app=https://example.invalid/'), 'tool', (b'tool',)):
            self.assertIs(proxy.Popen(command), module.Popen.return_value)
            self.assertIs(module.Popen.call_args.args[0], command)

    def test_multiple_startup_errors_are_reported_without_private_data(self):
        private = 'http://127.0.0.1:12345/private-token /private/profile'
        reference = Mock(view_label='Original ASCII', character='usagi', _lock=threading.Lock(),
                         _snapshot={}, _process=None, _server=None, _profile=None,
                         _window=None, _web_ready=False, _visible=False,
                         error="'types.SimpleNamespace' object has no attribute 'DEVNULL' " + private,
                         shutdown_complete=True)
        model = Mock(character=private, _lock=threading.Lock(), _snapshot={}, _process=None,
                     _server=None, _profile=None, _window=None, _web_ready=False, _visible=False,
                     error='X11 embedding failed: ' + private, shutdown_complete=True)
        session = harness.Acceptance.__new__(harness.Acceptance)
        session.result, session.views = {'checks': []}, {}
        session.display = SimpleNamespace(original_ascii=None, three_d=model, retiring_browser=reference, close=Mock())
        session.cleanup()
        first, second = session.result['browser_startup']
        self.assertEqual((first['view'], first['role'], first['reason']), (1, 'three_d', 'x11_embedding_failed'))
        self.assertEqual((second['view'], second['role'], second['reason']),
                         (2, 'original_ascii', 'subprocess_attribute_missing'))
        self.assertEqual(second['character'], 'usagi')
        self.assertEqual(second['error_phase'], 'before_presentation')
        self.assertNotIn('character', first)
        self.assertNotIn('private', json.dumps(session.result))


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
