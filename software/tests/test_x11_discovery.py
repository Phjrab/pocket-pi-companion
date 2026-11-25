import ctypes
import os
import sys
import unittest
import weakref
from types import SimpleNamespace
from unittest.mock import Mock, patch

from pocket_pi.three_d import ThreeDView, X11, XErrorEvent


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.x = X11.__new__(X11)
        self.x.d = 123
        self.x.root = 10
        self.lib = self.x.x = Mock()
        self.lib.XInternAtom.return_value = 42
        self.previous = 789
        self.lib.XSetErrorHandler.return_value = self.previous
        self.stale, self.foreign, self.target = 20, 30, 40
        self.children = [self.stale, self.foreign, self.target]
        self.lib.XQueryTree.return_value = 0
        query_tree = self.x._tree

        def tree(window):
            if window == self.stale:
                return query_tree(window)
            return (self.x.root, self.children if window == self.x.root else [])

        self.x._tree = tree
        self.x._attributes = Mock(return_value=Mock(map_state=2, window_class=1,
                                                   override_redirect=0, width=320, height=200))
        self.x._property = lambda window, name: {
            b'_NET_WM_PID': [100 if window == self.target else 200],
            b'_NET_WM_WINDOW_TYPE': [42], b'WM_CLASS': b'Chromium\0'
        }[name] if window != self.x.root else None

    def report_on_sync(self, *events):
        # Exercise the installed ctypes handler, including delivery after a
        # synchronous Xlib read has already reported failure to Python.
        def sync(*_):
            handler = self.lib.XSetErrorHandler.call_args.args[0]
            for display, window, request, code in events:
                event = XErrorEvent(resourceid=window, request_code=request, error_code=code)
                handler(display, ctypes.byref(event))
        self.lib.XSync.side_effect = sync

    def test_operation_releases_callback_after_restoring_handler(self):
        # Exercise the real ctypes c_void_p conversion without a Mock retaining
        # its argument. The original cast leaves the callback in a reference cycle.
        callback_type = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p,
                                         ctypes.POINTER(XErrorEvent))
        setters = []
        callbacks = []

        @ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p)
        def set_handler(pointer):
            setters.append(pointer)
            return self.previous

        def track_callback(function):
            callback = callback_type(function)
            callbacks.append(weakref.ref(callback))
            return callback

        self.x.x = SimpleNamespace(XSetErrorHandler=set_handler, XSync=lambda *_: None)
        with patch('pocket_pi.three_d.ctypes.CFUNCTYPE', return_value=track_callback):
            self.assertEqual(self.x._guard(lambda: 42), 42)
        installed, restored = setters
        self.assertTrue(installed)
        self.assertEqual(restored, self.previous)
        self.assertIsNone(callbacks[0]())

    def test_poll_retries_then_embeds_only_its_own_window(self):
        self.report_on_sync((self.x.d, self.stale, X11.QueryTree, X11.BadWindow))
        view = ThreeDView(Mock(winfo_id=Mock(return_value=17)), None, Mock())
        view._process = Mock(pid=100, poll=Mock(return_value=None))
        view._x, view._started, view._web_ready, view._deadline = self.x, True, True, 11
        self.x.embed, self.x.show, self.x.verify_parent = Mock(), Mock(), Mock()
        with patch('pocket_pi.three_d.time.monotonic', return_value=1) as now:
            view.poll({'active': True}, 320, 200)
            self.assertIsNone(view.error)
            self.assertFalse(view.ready)
            self.x.embed.assert_not_called()
            self.lib.XSetErrorHandler.assert_called_with(self.previous)

            self.children.remove(self.stale)
            self.report_on_sync()
            now.return_value = 1.1
            view.poll({'active': True}, 320, 200)
            self.x.embed.assert_not_called()
            now.return_value = 1.3
            view.poll({'active': True}, 320, 200)
        self.assertTrue(view.ready)
        self.assertEqual(view._deadline, 11)
        self.x.embed.assert_called_once_with(self.target, 17)
        self.x.show.assert_called_once_with(self.target, 320, 200)

    def test_repeated_disappearance_expires_at_original_deadline(self):
        self.report_on_sync((self.x.d, self.stale, X11.QueryTree, X11.BadWindow))
        view = ThreeDView(None, None, Mock())
        view._process = Mock(pid=100, poll=Mock(return_value=None))
        view._x, view._started, view._deadline = self.x, True, 11
        with patch('pocket_pi.three_d.time.monotonic', return_value=10) as now, \
                patch('pocket_pi.three_d.os.killpg'):
            view.poll({}, 320, 200)
            now.return_value = 10.9
            view.poll({}, 320, 200)
            now.return_value = 11.1
            view.poll({}, 320, 200)
        self.assertEqual(self.lib.XQueryTree.call_count, 2)
        self.assertIn('startup timed out', view.error)
        self.assertTrue(view._cancel.is_set())

    def test_unconfirmed_root_mismatched_and_mixed_errors_are_fatal(self):
        d, w, q = self.x.d, self.stale, X11.QueryTree
        stale = (d, w, q, X11.BadWindow)
        for events in ([], [(d, w, q, 10)], [(d, 41, q, 3)], [(124, w, q, 3)],
                       [(d, w, X11.GetProperty, 3)], [stale, (d, w, q, 10)]):
            with self.subTest(events=events):
                self.report_on_sync(*events)
                with self.assertRaisesRegex(RuntimeError, 'Cannot query'):
                    self.x.find(100)
                self.lib.XSetErrorHandler.assert_called_with(self.previous)
        self.x.root = w
        self.report_on_sync(stale)
        with self.assertRaisesRegex(RuntimeError, 'Cannot query'):
            self.x.find(100)

    def test_property_and_attribute_reads_can_also_lose_a_child(self):
        self.children[:] = [self.target]
        for name, request in (('_property', X11.GetProperty), ('_attributes', X11.GetWindowAttributes)):
            with self.subTest(name=name):
                original = getattr(self.x, name)
                read = getattr(X11, name)
                def probe(window, *args):
                    if window == self.target:
                        return read(self.x, window, *args)
                    return original(window, *args)
                self.lib.XGetWindowProperty.return_value = 1
                self.lib.XGetWindowAttributes.return_value = 0
                self.report_on_sync((self.x.d, self.target, request, X11.BadWindow))
                with patch.object(self.x, name, probe):
                    self.assertIsNone(self.x.find(100))

    def test_lost_window_is_fatal_during_embed_and_parent_verification(self):
        self.report_on_sync((self.x.d, self.stale, X11.QueryTree, X11.BadWindow))
        for op in (self.x.embed, self.x.verify_parent):
            with self.subTest(op=op.__name__), self.assertRaisesRegex(RuntimeError, 'Cannot query'):
                op(self.stale, 17)


@unittest.skipUnless(sys.platform.startswith('linux') and os.environ.get('DISPLAY'),
                     'requires Linux X11 or Xvfb')
class LiveX11Smoke(unittest.TestCase):
    def test_destroyed_child_during_discovery_and_verification(self):
        import tkinter as tk
        parent = tk.Tk()
        self.addCleanup(parent.destroy)
        parent.withdraw()
        child = tk.Frame(parent)
        child.pack()
        parent.update_idletasks()
        dead = child.winfo_id()
        child.destroy()
        parent.winfo_pointerxy()  # Round trip after DestroyWindow on Tk's connection.
        x = X11()
        self.addCleanup(x.close)
        x.root = parent.winfo_id()
        x.x.XInternAtom(x.d, b'_NET_WM_WINDOW_TYPE_NORMAL', 0)
        query = x._tree
        # Replay a child list observed just before the window was destroyed.
        with patch.object(x, '_tree', side_effect=lambda w: (0, [dead]) if w == x.root else query(w)):
            self.assertIsNone(x.find(os.getpid()))
        with self.assertRaisesRegex(RuntimeError, 'Cannot query'):
            x.verify_parent(dead, x.root)
