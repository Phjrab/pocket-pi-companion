"""Optional X11 Chromium child view. All Tk/Xlib work occurs in poll() on Tk's thread."""
import ctypes
import ctypes.util
from functools import partial
import http.server
import json
import math
import os
from pathlib import Path
import queue
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import urlsplit
from .motions import EMOTION_LABELS
from .themes import snapshot_theme, theme_routes

CHARACTERS = ('chiikawa', 'hachiware', 'usagi')
VENDOR = ('three.module.js', 'GLTFLoader.js', 'BufferGeometryUtils.js')
CLIPS = ('Idle', 'Listen', 'Talk', 'Sleep', 'Wave', 'Hop')
ACTION_CLIPS = {'wave': 'Wave', 'hop': 'Hop'}
MOOD_CLIPS = {'listen': 'Listen', 'speak': 'Talk', 'talk': 'Talk'}
ACTION_MOODS = ('idle', 'touch', 'pet', 'tilt', 'dark')
KEY_EVENTS = ('escape', 'fullscreen', 'quit_app', 'chat', 'animation_request', 'next', 'menu', 'favorite', 'listen', 'clean', 'tilt_demo', 'dark_demo', 'light_demo')


def assets(root):
    root = Path(root).resolve(strict=True)
    web = Path(__file__).with_name('three_d_web').resolve()
    routes = theme_routes()
    def add(url, path, boundary, mime):
        path = path.resolve(strict=True)
        if not path.is_relative_to(boundary) or not path.is_file() or path.stat().st_size > 64 * 1024 * 1024:
            raise ValueError('Invalid asset: ' + url)
        routes[url] = (mime, path.read_bytes())
    add('', web / 'index.html', web, 'text/html; charset=utf-8')
    add('app.js', web / 'app.js', web, 'text/javascript; charset=utf-8')
    for name in CHARACTERS:
        add('models/' + name + '.glb', root / (name + '.glb'), root, 'model/gltf-binary')
    for name in VENDOR:
        add('vendor/' + name, root / 'viewer' / 'vendor' / name, root, 'text/javascript; charset=utf-8')
    return routes


def visual_snapshot(snapshot):
    """Translate application state into a clip request, independent of GLB data."""
    character = snapshot.get('character')
    mood = snapshot.get('mood')
    if mood not in (*ACTION_MOODS, *MOOD_CLIPS, *EMOTION_LABELS, 'think', 'sleep', 'error', 'reply'):
        mood = 'idle'
    animation = bool(snapshot.get('animation'))
    clip = 'Idle'
    action_id = None
    if animation:
        if snapshot.get('sleeping') or mood == 'sleep':
            clip = 'Sleep'
        elif mood in MOOD_CLIPS:
            clip = MOOD_CLIPS[mood]
        elif mood in ACTION_MOODS:
            action = snapshot.get('action')
            occurrence = snapshot.get('action_id')
            if (isinstance(action, str) and action in ACTION_CLIPS
                    and type(occurrence) in (int, float) and 0 <= occurrence <= 2**53 - 1):
                clip = ACTION_CLIPS[action]
                action_id = occurrence
    return {
        'character': character if character in CHARACTERS else 'chiikawa',
        'mood': mood, 'requestedClip': clip, 'actionId': action_id,
        'theme': snapshot_theme(snapshot.get('theme')),
        'animation': animation, 'active': bool(snapshot.get('active')),
        'cleaning': bool(snapshot.get('cleaning')),
    }


def validate_diagnostics(value):
    """Accept only the fixed, non-sensitive metrics schema; return a new copy."""
    keys = {'character', 'clip', 'fps', 'frames', 'animationTime', 'animation', 'visible', 'renderSize'}
    if not isinstance(value, dict) or value.keys() - {'frameTiming'} != keys:
        raise ValueError('invalid diagnostic fields')
    if value['character'] not in CHARACTERS or value['clip'] not in CLIPS:
        raise ValueError('invalid diagnostic enum')
    def number(name, maximum):
        v = value[name]
        if type(v) not in (int, float) or not 0 <= v <= maximum or not math.isfinite(v):
            raise ValueError('invalid diagnostic number')
        return v
    fps = number('fps', 120)
    animation_time = number('animationTime', 86400000)
    frames = value['frames']
    if type(frames) is not int or not 0 <= frames <= 9007199254740991:
        raise ValueError('invalid frame count')
    if type(value['animation']) is not bool or type(value['visible']) is not bool:
        raise ValueError('invalid diagnostic flag')
    size = value['renderSize']
    if not isinstance(size, list) or len(size) != 2 or any(type(n) is not int or not 1 <= n <= 16384 for n in size):
        raise ValueError('invalid render dimensions')
    result = {'character': value['character'], 'clip': value['clip'], 'fps': fps,
              'frames': frames, 'animationTime': animation_time, 'animation': value['animation'],
              'visible': value['visible'], 'renderSize': list(size)}
    if 'frameTiming' in value:
        timing = value['frameTiming']
        if timing is not None:
            if not isinstance(timing, dict) or timing.keys() != {'count', 'p50Ms', 'p95Ms', 'maxMs'}:
                raise ValueError('invalid frame timing fields')
            count = timing['count']
            intervals = [timing[name] for name in ('p50Ms', 'p95Ms', 'maxMs')]
            if (type(count) is not int or not 1 <= count <= 120
                    or any(type(v) not in (int, float) or not 0 <= v <= 86400000 for v in intervals)
                    or intervals != sorted(intervals)):
                raise ValueError('invalid frame timing values')
            timing = dict(timing)
        result['frameTiming'] = timing
    return result


class _BrowserRequestHandler(http.server.BaseHTTPRequestHandler):
    def __init__(self, request, client_address, server, *, view, routes, token):
        self.view, self.routes, self.token = view, routes, token
        super().__init__(request, client_address, server)

    def log_message(self, *args): pass
    def route(self):
        if self.headers.get('Host') != '127.0.0.1:' + str(self.server.server_port): return None
        origin = self.headers.get('Origin')
        if origin not in (None, 'http://127.0.0.1:' + str(self.server.server_port)): return None
        path = urlsplit(self.path)
        prefix = '/' + self.token + '/'
        if path.scheme or path.netloc or path.fragment or not path.path.startswith(prefix): return None
        route = path.path[len(prefix):]
        return self.view._resolve_route(self.command, route, path.query)
    def send_data(self, code, content, kind='application/json'):
        self.send_response(code); self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(content))); self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Content-Security-Policy', self.view._csp(self.route()))
        self.end_headers(); self.wfile.write(content)
    def do_GET(self):
        view, routes = self.view, self.routes
        route = self.route()
        if route == 'state':
            with view._lock: data = json.dumps(view._snapshot).encode()
            return self.send_data(200, data)
        if route in routes:
            kind, data = routes[route]; return self.send_data(200, data, kind)
        self.send_error(404)
    def do_POST(self):
        view = self.view
        route = self.route()
        if route not in ('event', 'status') or self.headers.get('Origin') != 'http://127.0.0.1:' + str(self.server.server_port):
            return self.send_error(403)
        try:
            n = int(self.headers.get('Content-Length', '0'))
            if not 0 < n <= 1024: raise ValueError()
            data = json.loads(self.rfile.read(n))
            if not isinstance(data, dict): raise ValueError()
            if route == 'event':
                name = data.get('type')
                if name not in ('pointer_down', 'pointer_move', 'pointer_up', 'cancel', *KEY_EVENTS): raise ValueError()
                if name.startswith('pointer_'):
                    x, y = data.get('x'), data.get('y')
                    if type(x) not in (int, float) or type(y) not in (int, float) or not math.isfinite(x) or not math.isfinite(y) or not (0 <= x < 320 and 0 <= y < 240): raise ValueError()
                    event = (name, (int(x), int(y)))
                else: event = (name, None)
                if not view._queue_event(event, data): return self.send_error(409)
            else:
                if data.get('status') not in ('ready', 'error'): raise ValueError()
                diagnostic = view._validate_diagnostics(data['diagnostics']) if 'diagnostics' in data else None
                if diagnostic is not None and data['status'] != 'ready': raise ValueError()
                with view._lock:
                    if view._cancel.is_set(): return self.send_error(410)
                    if not view._status_current(data): return self.send_error(409)
                    if data['status'] == 'ready':
                        view._web_ready = True
                        if diagnostic is not None and view._snapshot.get('active') and not view._snapshot.get('cleaning') and view._diagnostic_matches(diagnostic):
                            view._diagnostics = diagnostic
                            view._diagnostics_at = time.monotonic()
                    else: view.error = view.view_label + ': ' + str(data.get('message', 'unknown error'))[:300]
        except (ValueError, TypeError, json.JSONDecodeError, queue.Full): return self.send_error(400)
        self.send_data(200, b'{}')


def handler_for(view, routes, token):
    # A new handler class per server keeps its closure (and route bytes)
    # alive in a class cycle after shutdown. Bind state to a factory instead.
    return partial(_BrowserRequestHandler, view=view, routes=routes, token=token)

class WindowAttributes(ctypes.Structure):
    _fields_ = [('x',ctypes.c_int),('y',ctypes.c_int),('width',ctypes.c_int),('height',ctypes.c_int),
        ('border_width',ctypes.c_int),('depth',ctypes.c_int),('visual',ctypes.c_void_p),('root',ctypes.c_ulong),
        ('window_class',ctypes.c_int),('bit_gravity',ctypes.c_int),('win_gravity',ctypes.c_int),
        ('backing_store',ctypes.c_int),('backing_planes',ctypes.c_ulong),('backing_pixel',ctypes.c_ulong),
        ('save_under',ctypes.c_int),('colormap',ctypes.c_ulong),('map_installed',ctypes.c_int),
        ('map_state',ctypes.c_int),('all_event_masks',ctypes.c_long),('your_event_mask',ctypes.c_long),
        ('do_not_propagate_mask',ctypes.c_long),('override_redirect',ctypes.c_int),('screen',ctypes.c_void_p)]


class XErrorEvent(ctypes.Structure):
    _fields_ = [('type', ctypes.c_int), ('display', ctypes.c_void_p),
                ('resourceid', ctypes.c_ulong), ('serial', ctypes.c_ulong),
                ('error_code', ctypes.c_ubyte), ('request_code', ctypes.c_ubyte),
                ('minor_code', ctypes.c_ubyte)]


class X11ReadError(RuntimeError):
    def __init__(self, message, window, request_code):
        super().__init__(message)
        self.window = window
        self.request_code = request_code


class X11:
    # Core X protocol error and request codes.
    BadWindow = 3
    GetWindowAttributes = 3
    QueryTree = 15
    GetProperty = 20

    def __init__(self):
        lib = ctypes.util.find_library('X11')
        if not lib: raise RuntimeError('X11 library unavailable')
        self.x = ctypes.CDLL(lib)
        specs = {'XOpenDisplay': ([ctypes.c_char_p], ctypes.c_void_p), 'XDefaultRootWindow': ([ctypes.c_void_p], ctypes.c_ulong),
                 'XGetWindowAttributes': ([ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(WindowAttributes)], ctypes.c_int),
                 'XQueryTree': ([ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.POINTER(ctypes.c_ulong)), ctypes.POINTER(ctypes.c_uint)], ctypes.c_int),
                 'XInternAtom': ([ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int], ctypes.c_ulong),
                 'XGetWindowProperty': ([ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_long, ctypes.c_long, ctypes.c_int, ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.POINTER(ctypes.c_ubyte))], ctypes.c_int),
                 'XFree': ([ctypes.c_void_p], ctypes.c_int), 'XReparentWindow': ([ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_int, ctypes.c_int], ctypes.c_int),
                 'XMoveResizeWindow': ([ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_int, ctypes.c_uint, ctypes.c_uint], ctypes.c_int),
                 'XGetInputFocus': ([ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_int)], ctypes.c_int),
                 'XMapWindow': ([ctypes.c_void_p, ctypes.c_ulong], ctypes.c_int), 'XUnmapWindow': ([ctypes.c_void_p, ctypes.c_ulong], ctypes.c_int),
                 'XFlush': ([ctypes.c_void_p], ctypes.c_int), 'XSync': ([ctypes.c_void_p, ctypes.c_int], ctypes.c_int), 'XSetErrorHandler': ([ctypes.c_void_p], ctypes.c_void_p), 'XCloseDisplay': ([ctypes.c_void_p], ctypes.c_int)}
        for name, (args, result) in specs.items():
            fn = getattr(self.x, name); fn.argtypes = args; fn.restype = result
        self.d = self.x.XOpenDisplay(None)
        if not self.d: raise RuntimeError('Cannot open X11 display')
        self.root = self.x.XDefaultRootWindow(self.d); self.atom = self.x.XInternAtom(self.d, b'_NET_WM_PID', 1)
    def _property(self, window, name):
        atom = self.x.XInternAtom(self.d, name, 1)
        if not atom: return None
        typ=ctypes.c_ulong(); fmt=ctypes.c_int(); count=ctypes.c_ulong(); left=ctypes.c_ulong(); prop=ctypes.POINTER(ctypes.c_ubyte)()
        rc=self.x.XGetWindowProperty(self.d,window,atom,0,128,0,0,ctypes.byref(typ),ctypes.byref(fmt),ctypes.byref(count),ctypes.byref(left),ctypes.byref(prop))
        try:
            if rc != 0:
                raise X11ReadError('Cannot read X11 window property', window, self.GetProperty)
            if not prop or left.value: return None
            if fmt.value == 32: return list(ctypes.cast(prop,ctypes.POINTER(ctypes.c_ulong))[:count.value])
            if fmt.value == 8: return ctypes.string_at(prop,count.value)
            return None
        finally:
            if prop: self.x.XFree(prop)
    def _tree(self, window):
        root=ctypes.c_ulong(); parent=ctypes.c_ulong(); children=ctypes.POINTER(ctypes.c_ulong)(); n=ctypes.c_uint()
        if not self.x.XQueryTree(self.d,window,ctypes.byref(root),ctypes.byref(parent),ctypes.byref(children),ctypes.byref(n)):
            raise X11ReadError('Cannot query X11 window parent', window, self.QueryTree)
        try: return parent.value, list(children[:n.value])
        finally:
            if children: self.x.XFree(children)
    def _attributes(self, window):
        result=WindowAttributes()
        if not self.x.XGetWindowAttributes(self.d,window,ctypes.byref(result)):
            raise X11ReadError('Cannot read X11 window attributes', window, self.GetWindowAttributes)
        return result
    def _find(self, pid):
        normal=self.x.XInternAtom(self.d,b'_NET_WM_WINDOW_TYPE_NORMAL',1)
        if not normal: return None
        todo=[(self.root,0)]; seen=set(); candidates=[]
        while todo and len(seen)<4096:
            window,depth=todo.pop(0)
            if window in seen: continue
            seen.add(window)
            _,children=self._tree(window)
            if depth<8: todo.extend((child,depth+1) for child in children)
            if self._property(window,b'_NET_WM_PID') != [pid]: continue
            attrs=self._attributes(window)
            # IsViewable + InputOutput + normal-sized managed Chromium app.
            # A PID can own an unmapped 1x1 IPC window before its real app exists.
            if not attrs or attrs.map_state != 2 or attrs.window_class != 1 or attrs.override_redirect or attrs.width<64 or attrs.height<64: continue
            types=self._property(window,b'_NET_WM_WINDOW_TYPE')
            klass=self._property(window,b'WM_CLASS')
            if not isinstance(types,list) or normal not in types: continue
            if not isinstance(klass,bytes) or not any(part.lower() in (b'chromium',b'chromium-browser',b'google-chrome',b'google-chrome-stable') for part in klass.split(b'\0')): continue
            candidates.append(window)
        if todo: raise RuntimeError('X11 window discovery exceeded bounded tree scan')
        if len(candidates)>1: raise RuntimeError('Multiple visible Chromium app windows; refusing ambiguous embedding')
        return candidates[0] if candidates else None
    def _verify_parent(self, window, parent):
        actual,_=self._tree(window)
        if actual != parent: raise RuntimeError('Chromium window is not a child of the Tk canvas')
    def _embed(self, window, parent):
        self.x.XReparentWindow(self.d,window,parent,0,0)
        self.x.XSync(self.d,0)
        self._verify_parent(window,parent)
    def _show(self, window, width, height):
        self.x.XMoveResizeWindow(self.d, window, 0, 0, max(1,width), max(1,height)); self.x.XMapWindow(self.d, window); self.x.XFlush(self.d)
    def _hide(self, window): self.x.XUnmapWindow(self.d,window); self.x.XFlush(self.d)
    def _unclaimed_focus(self, target):
        focus, revert = ctypes.c_ulong(), ctypes.c_int()
        self.x.XGetInputFocus(self.d, ctypes.byref(focus), ctypes.byref(revert))
        if focus.value != 1:  # A particular X window owns focus.
            return False
        active = self._property(self.root, b'_NET_ACTIVE_WINDOW')
        return not active or active[0] in (0, target, self._tree(target)[0])

    def _guard(self, fn, *args, discovery=False):
        # Xlib's default asynchronous error handler terminates the process on
        # BadWindow. Temporarily catch errors on this main-thread operation.
        errors = []
        callback_type = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(XErrorEvent))
        def record_error(display, event):
            error = event.contents
            errors.append((display, error.resourceid, error.request_code, error.error_code))
            return 0
        callback = callback_type(record_error)
        # The c_void_p argument accepts the callback directly. Explicitly casting
        # it makes ctypes retain the callback in its own keepalive dictionary.
        previous = self.x.XSetErrorHandler(callback)
        try:
            try:
                result = fn(*args)
            finally:
                self.x.XSync(self.d, 0)
        except X11ReadError as exc:
            # Children can disappear between listing a parent and probing the
            # child. Discard this scan and let poll() use its existing deadline.
            stale = (self.d, exc.window, exc.request_code, self.BadWindow)
            if discovery and exc.window != self.root and errors and all(e == stale for e in errors):
                return None
            raise
        else:
            if errors:
                _, _, request, code = errors[0]
                raise RuntimeError(f'X11 window operation failed (error {code}, request {request})')
            return result
        finally:
            self.x.XSetErrorHandler(previous)
    def find(self, pid): return self._guard(self._find, pid, discovery=True)
    def embed(self, window, parent): return self._guard(self._embed, window, parent)
    def unclaimed_focus(self, target):
        return self._guard(self._unclaimed_focus, target)

    def verify_parent(self, window, parent): return self._guard(self._verify_parent, window, parent)
    def show(self, window, width, height): return self._guard(self._show, window, width, height)
    def hide(self, window): return self._guard(self._hide, window)
    def close(self): self.x.XCloseDisplay(self.d)


class EmbeddedBrowserView:
    view_label = 'Browser view'
    content_security_policy = ("default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'unsafe-inline'; "
                               "connect-src 'self'; img-src 'self' blob: data:; base-uri 'none'; frame-ancestors 'none'")
    hide_until_ready = False
    entry_route = ''

    def _resolve_route(self, method, route, query):
        return route if not query else None

    def _csp(self, route):
        return self.content_security_policy

    def _queue_event(self, event, data):
        if self._cancel.is_set():
            return False
        self._events.put_nowait(event)
        return True

    def _status_current(self, data):
        return True

    def _after_hide(self):
        pass

    def _diagnostic_matches(self, diagnostic):
        return diagnostic['character'] == self._snapshot.get('character')

    def _set_snapshot(self, clean):
        if (clean['character'] != self._snapshot.get('character') or not clean['active'] or clean['cleaning']):
            self._diagnostics = None
        self._snapshot = clean

    def __init__(self, parent, asset_root, on_event):
        self.parent, self.asset_root, self.on_event = parent, asset_root, on_event
        self.ready = False; self.error = None; self._lock = threading.Lock(); self._events = queue.Queue(maxsize=128)
        self._snapshot = {}; self._diagnostics = None; self._diagnostics_at = 0; self._web_ready = False; self._cancel = threading.Event(); self._started = False
        self._server = self._process = self._profile = self._x = self._window = None
        self._deadline = 0; self._last_find = 0; self._visible = False; self._size = None
        self._launch_done = threading.Event()
        self._cleanup_done = threading.Event()

    @property
    def shutdown_complete(self):
        return self._cleanup_done.is_set() and (not self._started or self._launch_done.is_set())

    @property
    def diagnostics(self):
        """A recent metrics copy, or None if unavailable/stale for over 3 seconds."""
        with self._lock:
            if self._diagnostics is None or time.monotonic() - self._diagnostics_at > 3: return None
            result = {**self._diagnostics, 'renderSize': list(self._diagnostics['renderSize'])}
            if result.get('frameTiming') is not None:
                result['frameTiming'] = dict(result['frameTiming'])
            return result

    def can_restore_editor_focus(self):
        return bool(self._visible and self._x and
                    self._x.unclaimed_focus(self.parent.winfo_toplevel().winfo_id()))

    def start(self):
        if self._started or self._cancel.is_set(): return
        self._started = True; self._deadline = time.monotonic() + 10
        threading.Thread(target=self._launch, daemon=False).start()
    def _launch(self):
        server = process = profile = None
        try:
            if not sys.platform.startswith('linux') or not os.environ.get('DISPLAY'): raise RuntimeError(self.view_label + ' requires Linux X11/XWayland display')
            executable = next((shutil.which(n) for n in ('chromium', 'chromium-browser', 'google-chrome') if shutil.which(n)), None)
            if not executable: raise RuntimeError('Chromium not found')
            routes = self._load_routes(); token = secrets.token_urlsafe(32)
            server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), handler_for(self, routes, token)); server.daemon_threads = True
            profile = tempfile.TemporaryDirectory(prefix='pocket-pi-browser-')
            with self._lock:
                if self._cancel.is_set(): return
                process = subprocess.Popen([executable, '--ozone-platform=x11', '--no-first-run', '--no-default-browser-check', '--password-store=basic', '--disable-background-networking', '--user-data-dir='+profile.name, '--app=http://127.0.0.1:'+str(server.server_port)+'/'+token+'/'+self.entry_route], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
                self._server, self._profile, self._process = server, profile, process
                server = process = profile = None
                threading.Thread(target=self._server.serve_forever, daemon=True).start()
        except Exception as exc:
            with self._lock:
                if not self._cancel.is_set(): self.error = str(exc)
        finally:
            self._dispose(server, process, profile)
            self._launch_done.set()
    @staticmethod
    def _dispose(server, process, profile, *, signal_process=True):
        if server: server.server_close()
        if process:
            if signal_process:
                try: os.killpg(process.pid, signal.SIGTERM)
                except ProcessLookupError: pass
            try: process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                try: os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError: pass
                process.wait()
        if profile: profile.cleanup()
    def poll(self, snapshot, width, height):
        if self._cancel.is_set() or not self._started: return
        clean = self._visual_snapshot(snapshot)
        with self._lock:
            self._set_snapshot(clean)
            process = self._process; web_ready = self._web_ready
        if process and process.poll() is not None: self.error = self.view_label + ' Chromium exited'
        if not self.error and not self.ready and time.monotonic() > self._deadline: self.error = self.view_label + ' startup timed out after 10 seconds'
        if not self.error and process and not self._window and time.monotonic() - self._last_find > .2:
            self._last_find = time.monotonic()
            try:
                if not self._x: self._x = X11()
                self._window = self._x.find(process.pid)
                if self._window:
                    self._x.embed(self._window, self.parent.winfo_id())
                    if self.hide_until_ready:
                        self._x.hide(self._window)
            except Exception as exc: self.error = 'X11 embedding failed: ' + str(exc)
        if not self.error and self._window:
            try: self._x.verify_parent(self._window,self.parent.winfo_id())
            except Exception as exc: self.error = 'X11 embedding lost: ' + str(exc)
        if self.error:
            self.ready = False; self.close(); return
        self.ready = bool(self._window and web_ready)
        if self._window:
            visible = self.ready and bool(clean['active']) and not bool(clean['cleaning']) and width > 0 and height > 0
            try:
                if visible and (not self._visible or self._size != (width,height)):
                    self._x.show(self._window, int(width), int(height))
                    self._x.verify_parent(self._window,self.parent.winfo_id())
                    self._size = (width,height)
                elif not visible and self._visible:
                    self._x.hide(self._window)
                    self._after_hide()
            except Exception as exc:
                self.error = 'X11 display failed: ' + str(exc); self.close(); return
            self._visible = visible
        for _ in range(32):
            try: name, value = self._events.get_nowait()
            except queue.Empty: break
            if self.ready and self._visible: self.on_event(name, value)
    def close(self):
        if self._cancel.is_set(): return
        self._cancel.set(); self.ready = False
        with self._lock:
            self._diagnostics = None
            server, process, profile = self._server, self._process, self._profile
            self._server = self._process = self._profile = None
            if process:
                try: os.killpg(process.pid, signal.SIGTERM)
                except ProcessLookupError: pass
        if self._x:
            if self._window:
                try:
                    self._x.hide(self._window)
                    if self._visible: self._after_hide()
                except Exception:
                    pass
            self._x.close(); self._x = self._window = None
        def cleanup():
            if server: server.shutdown()
            self._dispose(server, process, profile, signal_process=False)
            self._cleanup_done.set()
        # The Tk close callback returns immediately. Let process/profile cleanup
        # finish before interpreter shutdown runs TemporaryDirectory finalizers.
        threading.Thread(target=cleanup, daemon=False).start()


class ThreeDView(EmbeddedBrowserView):
    view_label = '3D viewer'
    _visual_snapshot = staticmethod(visual_snapshot)
    _validate_diagnostics = staticmethod(validate_diagnostics)

    def _load_routes(self):
        return assets(self.asset_root)
