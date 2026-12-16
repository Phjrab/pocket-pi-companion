"""The proof must reject blank, stale-cache and wrong-foreground captures."""
import ctypes
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import Mock, patch
import unittest

from PIL import Image, ImageDraw

from pocket_pi import three_d

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/reference_capture_evidence.py'
spec = importlib.util.spec_from_file_location('reference_capture_evidence', SCRIPT)
evidence = importlib.util.module_from_spec(spec)
spec.loader.exec_module(evidence)


with patch.object(sys, 'path', [str(SCRIPT.parent), *sys.path]):
    import check_reference_app_session as harness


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


    def test_startup_diagnostics_do_not_expose_private_details(self):
        for msg, code in (("X11 embedding failed:", "x11_embedding_failed"),
                          ("object has no attribute 'DEVNULL'", "subprocess_attribute_missing"),
                          ("unknown", "unclassified_browser_error")):
            error = msg + ' http://127.0.0.1:12345/private-token /private/profile'
            self.assertEqual(evidence.browser_startup_reason(error), code)
            self.assertNotIn('private', harness.startup_reason(error))


class CaptureFocusTests(unittest.TestCase):
    def setUp(self):
        self.title = harness.APP_TITLE
        self.window = SimpleNamespace(winfo_id=lambda: 100, title=lambda: self.title, _w='.',
                                      tk=SimpleNamespace(call=lambda *_: '0x65'))
        self.canvas = SimpleNamespace(winfo_id=lambda: 200)
        self.parents = {100: 101, 101: 50, 200: 100, 300: 200, 301: 300, 900: 50}
        self.names = {101: harness.APP_TITLE.encode(), 900: b'private foreign title'}
        self.focused, self.active, self.map_state = 301, [101], 2

        def input_focus(_, focus, revert):
            ctypes.cast(focus, ctypes.POINTER(ctypes.c_ulong))[0] = self.focused
            ctypes.cast(revert, ctypes.POINTER(ctypes.c_int))[0] = 2

        def window_property(xid, key):
            if key == b'_NET_ACTIVE_WINDOW':
                return self.active
            return self.names.get(xid) if key == b'WM_NAME' else None

        self.x11 = SimpleNamespace(root=50, d=9, x=SimpleNamespace(XGetInputFocus=input_focus),
                                   _guard=lambda run: run(), _tree=lambda xid: (self.parents[xid], []),
                                   _attributes=lambda _: SimpleNamespace(map_state=self.map_state),
                                   _property=window_property)

    def observe(self):
        return evidence.window_focus(self.x11, self.window, self.canvas, 300, harness.APP_TITLE)

    def test_tk_reports_inner_xid_and_wm_owns_the_outer_client(self):
        outer = 7823
        self.window.tk.call = lambda *_: hex(100)
        self.parents.update({100: outer, outer: 50})
        self.names = {outer: harness.APP_TITLE.encode(), 900: harness.APP_TITLE.encode()}
        self.x11._tree = lambda xid: (self.parents[xid], [w for w, p in self.parents.items() if p == xid])
        managed = [900, outer]
        normal_property = self.x11._property
        self.x11._property = lambda xid, key: (managed if xid == 50 and key == b'_NET_CLIENT_LIST'
                                               else normal_property(xid, key))
        self.focused, self.active = outer, [outer]
        result = self.observe()
        self.assertEqual(result['reason'], 'tk_focus')
        self.assertEqual(result['title_window'], outer)
        self.assertTrue(result['sole_client_child'])
        self.focused = 301
        self.assertEqual(self.observe()['reason'], 'chromium_focus')
        self.active = [900]
        self.assertEqual(self.observe()['reason'], 'inactive_x11_toplevel')
        self.active, self.focused = [outer], 900
        self.assertEqual(self.observe()['reason'], 'foreign_x11_focus')
        self.focused = outer
        managed.remove(outer)
        self.assertEqual(self.observe()['reason'], 'title_mismatch')
        managed.append(outer)
        prop = self.x11._property
        with patch.object(self.x11, '_property', lambda xid, key: [0] if key == b'_NET_WM_PID' else prop(xid, key)):
            self.assertEqual(self.observe()['reason'], 'foreign_managed_wrapper')
        self.parents[777] = outer
        self.assertEqual(self.observe()['reason'], 'ambiguous_managed_wrapper')
        del self.parents[777]
        self.names[outer] = b'private unrelated window'
        self.names[100] = harness.APP_TITLE.encode()
        result = self.observe()
        self.assertEqual(result['reason'], 'title_mismatch')
        self.assertNotIn('private', json.dumps(result))

    def test_requires_owned_title_visible_embedding_and_real_focus(self):
        snapshot = self.observe()
        self.assertEqual(snapshot['reason'], 'chromium_focus')
        self.assertEqual(snapshot['title'], harness.APP_TITLE)
        self.assertEqual(snapshot['title_window'], 101)
        self.assertEqual(snapshot['focus_ancestry'], [301, 300, 200, 100, 101])
        self.assertEqual(snapshot['chromium_parent'], 200)
        for xid in (100, 101):
            self.focused = xid
            self.assertEqual(self.observe()['reason'], 'tk_focus')
        for xid in (0, 1, 50):
            self.focused = xid
            self.assertEqual(self.observe()['reason'], 'no_x11_focus')
        self.focused = 900
        self.assertEqual(self.observe()['reason'], 'foreign_x11_focus')
        self.focused = 100
        self.active = [900]
        self.assertEqual(self.observe()['reason'], 'inactive_x11_toplevel')
        self.active = None
        self.assertEqual(self.observe()['reason'], 'tk_focus')

    def test_foreign_title_stale_xid_and_reparented_child_fail_closed(self):
        self.map_state = 0
        self.assertEqual(self.observe()['reason'], 'embedding_changed')
        self.map_state = 2
        self.parents[300] = 900
        self.assertEqual(self.observe()['reason'], 'embedding_changed')
        self.parents[300] = 200
        self.names[101] = b'private window name'
        snapshot = self.observe()
        self.assertEqual(snapshot['reason'], 'title_mismatch')
        self.assertNotIn('private', json.dumps(snapshot))
        self.names[101] = harness.APP_TITLE.encode()
        del self.parents[301]
        self.assertEqual(self.observe()['reason'], 'x11_probe_failed')

    def test_acquires_only_when_needed_and_requires_two_stable_grim_observations(self):
        session = Mock()
        probes = {}
        capture = evidence.ReferenceCapture(session, self.window, self.observe, probes)
        capture.acquire_focus()
        session.focus_window.assert_not_called()
        self.focused = 1

        def activate(window):
            self.focused = 100
            self.assertTrue(session.has_focus(window))

        capture.phase = 'initial'
        session.focus_window.side_effect = activate
        capture.acquire_focus()
        session.focus_window.assert_called_once_with(self.window)
        self.assertEqual(probes['initial']['reason'], 'no_x11_focus')
        self.assertEqual(probes['after_activation']['reason'], 'tk_focus')

        def frame(focus_after):
            self.assertTrue(session.has_focus(self.window))
            self.focused = focus_after
            if not session.has_focus(self.window):
                raise RuntimeError('Capture window lost Tk focus')
            return 'compositor frame'

        session.read_frame.side_effect = lambda: frame(100)
        self.assertEqual(capture.read_frame(), 'compositor frame')
        session.read_frame.side_effect = lambda: frame(301)
        with self.assertRaisesRegex(RuntimeError, 'focus or identity changed during grim'):
            capture.read_frame()
        session.read_frame.side_effect = lambda: frame(900)
        with self.assertRaisesRegex(RuntimeError, 'lost Tk focus'):
            capture.read_frame()
        self.assertEqual(probes['after_grim']['reason'], 'foreign_x11_focus')
        session.read_frame.side_effect = None
        with self.assertRaisesRegex(RuntimeError, 'was not checked around grim'):
            capture.read_frame()

    def test_coverage_keeps_unproved_requested_artifacts_pending(self):
        focus = self.observe()
        still = {'pixel_comparison': {'matches': True}, 'focus': {'before_grim': focus, 'after_grim': focus},
                 'browser': {'sourceFrame': 72, 'sourceDraws': 8, 'animation': False}}
        unstable = {**still, 'focus': {'before_grim': focus}}
        captures = [{'file': 'original-chiikawa.png', **still}, {'file': 'fullscreen.png', **unstable},
                    {'file': 'static-original.png', 'static_frames': [still, unstable]},
                    {'file': 'product-reference.webp', 'matched_frames': [still, still]}]
        originals, coverage = evidence.reference_capture_coverage(captures, ('chiikawa',), video=True)
        self.assertEqual(originals['status'], 'verified')
        self.assertEqual(coverage['missing'], ['fullscreen.png', 'product-reference.webp', 'static-original.png'])
        captures[1].update(still)
        captures[2]['static_frames'] = [still, still]
        captures[3]['matched_frames'] = [still, {**still, 'browser': {'sourceFrame': 73}}]
        _, coverage = evidence.reference_capture_coverage(captures, ('chiikawa',), video=True)
        self.assertEqual(coverage['status'], 'verified')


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

    def test_inspected_launch_uses_the_real_subprocess_constants(self):
        from pocket_pi import three_d
        with patch.dict(sys.modules, reference_capture_evidence=evidence):
            path = SCRIPT.with_name('check_reference_app_session.py')
            spec = importlib.util.spec_from_file_location('app_session_qa', path)
            qa = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(qa)
        self.assertEqual(qa.startup_reason('X11 exception at http://private-path'), 'X11 display or embedding error')
        trial = SimpleNamespace(args=SimpleNamespace(no_capture=False))
        command = ['chromium', '--app=http://127.0.0.1:12345/local/']
        with patch.object(subprocess, 'Popen') as launch, qa.Acceptance.browser_inspection(trial):
            proxy = three_d.subprocess
            self.assertIs(proxy.TimeoutExpired, subprocess.TimeoutExpired)
            proxy.Popen(command, stdin=proxy.DEVNULL, stdout=proxy.DEVNULL, stderr=proxy.DEVNULL)
            self.assertIn('--remote-debugging-port=0', launch.call_args.args[0])
            self.assertEqual(launch.call_args.kwargs, dict.fromkeys(('stdin', 'stdout', 'stderr'), subprocess.DEVNULL))
        self.assertIs(three_d.subprocess, subprocess)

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
