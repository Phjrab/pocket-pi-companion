"""Read-only capture evidence for an owned Chromium tab inside the app window."""
import base64
from contextlib import closing, contextmanager
import ctypes
import hashlib
from html.parser import HTMLParser
import io
import json
import os
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, build_opener

from PIL import Image, ImageChops


class EvidenceError(RuntimeError):
    """A bounded audit reason safe to put into the result JSON."""


class InspectableSubprocess:
    """Delegate the subprocess API and expose CDP for the harness's loopback app browser."""

    def __init__(self, subprocess_module):
        self._subprocess = subprocess_module

    def __getattr__(self, name):
        return getattr(self._subprocess, name)

    def Popen(self, args, *positional, **kwargs):
        if isinstance(args, (list, tuple)) and any(
            isinstance(item, str) and item.startswith('--app=http://127.0.0.1:') for item in args
        ):
            args = [*args, '--remote-debugging-address=127.0.0.1', '--remote-debugging-port=0']
        return self._subprocess.Popen(args, *positional, **kwargs)


def browser_startup_reason(error):
    """Map product error text to a fixed code without copying private details."""
    if error is None:
        return None
    detail = error.lower()
    if detail.startswith(('original ascii:', '3d viewer:', '3d:')):
        return 'web_renderer_error'
    if 'has no attribute' in detail and any(name in detail for name in ('devnull', 'timeoutexpired', 'popen')):
        return 'subprocess_attribute_missing'
    for prefix, reason in (
        ('chromium not found', 'chromium_missing'),
        ('x11 embedding failed:', 'x11_embedding_failed'),
        ('x11 embedding lost:', 'x11_embedding_lost'),
        ('x11 display failed:', 'x11_display_failed'),
        ('[errno 2]', 'startup_file_missing'),
        ('[errno 13]', 'startup_permission_denied'),
        ('invalid asset:', 'asset_validation_failed'),
        ('invalid original ascii stage wrapper', 'asset_validation_failed'),
        ('invalid private reference path:', 'asset_validation_failed'),
        ('creator zip sha-256', 'asset_validation_failed'),
        ('original ascii file differs', 'asset_validation_failed'),
    ):
        if detail.startswith(prefix):
            return reason
    if 'requires linux x11/xwayland display' in detail:
        return 'display_unavailable'
    if 'chromium exited' in detail:
        return 'chromium_exited'
    if 'startup timed out' in detail:
        return 'browser_startup_timeout'
    return 'unclassified_browser_error'


def window_focus(x11, window, canvas, child, title):
    """Read the owned Tk/Chromium relationship and live X11 keyboard focus."""
    state = {'reason': 'x11_probe_failed'}
    try:
        client = window.winfo_id()
        frame = int(str(window.tk.call('wm', 'frame', window._w)), 0)
        canvas_id = canvas.winfo_id()
        state.update(client=client, frame=frame, canvas=canvas_id, chromium=child)
        tk_title_matches = window.title() == title

        def ancestry(xid):
            parents = []
            while xid > 1 and xid != x11.root and xid not in parents and len(parents) < 20:
                parents.append(xid)
                xid, _ = x11._tree(xid)
            return parents

        def inspect():
            get_focus = x11.x.XGetInputFocus
            get_focus.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_int)]
            get_focus.restype = ctypes.c_int
            focused, revert = ctypes.c_ulong(), ctypes.c_int()
            get_focus(x11.d, ctypes.byref(focused), ctypes.byref(revert))
            active = x11._property(x11.root, b'_NET_ACTIVE_WINDOW')
            state.update(input_focus=focused.value, revert_to=revert.value,
                         active_window=active[0] if isinstance(active, list) and len(active) == 1 else None)
            parent, _ = x11._tree(child)
            state['chromium_parent'] = parent
            client_path = ancestry(client)
            state['client_ancestry'] = client_path
            if (frame not in client_path or client not in ancestry(canvas_id)
                    or parent != canvas_id or x11._attributes(child).map_state != 2):
                return 'embedding_changed'
            # On XWayland, both Tk identifiers can name the inner client. The
            # WM registers and titles its immediate outer wrapper instead.
            title_candidates = (frame, client)
            owners = {client, frame}
            managed = x11._property(x11.root, b'_NET_CLIENT_LIST')
            if isinstance(managed, list) and client in managed:
                title_candidates = (client,)
                owners = {client}
            elif isinstance(managed, list) and len(client_path) > 1:
                outer = client_path[1]
                if outer in managed:
                    _, children = x11._tree(outer)
                    state['managed_parent'] = outer
                    state['sole_client_child'] = children == [client]
                    wm_pid = x11._property(outer, b'_NET_WM_PID')
                    if wm_pid is not None and wm_pid != [os.getpid()]:
                        return 'foreign_managed_wrapper'
                    if (client not in children or (outer != frame and not state['sole_client_child'])
                            or x11._attributes(outer).map_state != 2):
                        return 'ambiguous_managed_wrapper'
                    title_candidates = (outer,)
                    owners = {client, outer}
            expected = title.encode()
            for xid in dict.fromkeys(title_candidates):
                name = x11._property(xid, b'_NET_WM_NAME')
                if name is None:
                    name = x11._property(xid, b'WM_NAME')
                if name == expected:
                    state['title_window'] = xid
                    break
            if not tk_title_matches or 'title_window' not in state:
                return 'title_mismatch'
            state['title'] = title
            if focused.value in (0, 1, x11.root):
                return 'no_x11_focus'
            trail = ancestry(focused.value)
            state['focus_ancestry'] = trail
            if active is not None and state['active_window'] not in owners | {child}:
                return 'inactive_x11_toplevel'
            if child in trail:
                return 'chromium_focus'
            if client in trail or focused.value in owners:
                return 'tk_focus'
            return 'foreign_x11_focus'

        state['reason'] = x11._guard(inspect)
    except Exception:
        # A window can disappear between the reads. Report observations without arbitrary titles or errors.
        pass
    return state


class ReferenceCapture:
    """Use the real app focus checks before and after the compositor frame."""

    OWNED = ('tk_focus', 'chromium_focus')
    ACTIVATABLE = ('no_x11_focus', 'foreign_x11_focus', 'inactive_x11_toplevel')

    def __init__(self, session, root, observe, observations):
        self.session, self.root, self.observe = session, root, observe
        self.observations = observations
        self.phase = 'initial'
        session.has_focus = self.has_focus

    def has_focus(self, window):
        if window is not self.root:
            return False
        snapshot = self.observe()
        self.observations[self.phase] = snapshot
        if self.phase == 'before_grim':
            self.phase = 'after_grim'
        return snapshot['reason'] in self.OWNED

    def acquire_focus(self):
        if self.has_focus(self.root):
            return
        if self.observations['initial']['reason'] not in self.ACTIVATABLE:
            raise EvidenceError('Cannot verify title and embedding before acquiring capture focus')
        self.phase = 'after_activation'
        self.session.focus_window(self.root)

    def read_frame(self):
        if 'initial' not in self.observations:
            self.acquire_focus()
        for phase in ('before_grim', 'after_grim'):
            self.observations.pop(phase, None)
        self.phase = 'before_grim'
        frame = self.session.read_frame()
        before = self.observations.get('before_grim')
        after = self.observations.get('after_grim')
        if before is None or after is None or before['reason'] not in self.OWNED:
            raise RuntimeError('Capture window focus was not checked around grim')
        if before != after:
            raise RuntimeError('Capture window focus or identity changed during grim')
        return frame


def reference_capture_coverage(captures, characters, *, video):
    def matched(frame):
        focus = frame.get('focus', {})
        before = focus.get('before_grim', {})
        return (frame.get('pixel_comparison', {}).get('matches') is True
                and before.get('reason') in ReferenceCapture.OWNED and before == focus.get('after_grim'))

    originals = {f'original-{character}.png' for character in characters}
    expected = originals | {'fullscreen.png', 'static-original.png'}
    if video:
        expected.add('product-reference.webp')
    verified = set()
    for capture in captures:
        name = capture['file']
        if name == 'product-reference.webp':
            frames = capture.get('matched_frames', [])
            if all(matched(frame) for frame in frames) and len({f['browser']['sourceFrame'] for f in frames}) >= 2:
                verified.add(name)
        elif name == 'static-original.png':
            frames = capture.get('static_frames', [])
            if len(frames) == 2 and all(matched(frame) for frame in frames):
                first, second = (frame['browser'] for frame in frames)
                if (first['animation'] is second['animation'] is False
                        and (first['sourceFrame'], first['sourceDraws']) == (second['sourceFrame'], second['sourceDraws'])):
                    verified.add(name)
        elif name in expected and matched(capture):
            verified.add(name)

    def summarize(required):
        return {'status': 'verified' if required <= verified else 'unverified',
                'verified': sorted(required & verified), 'missing': sorted(required - verified)}

    return summarize(originals), summarize(expected)


def original_script_hashes(html):
    """Hash the publisher's three inline blocks, including the source shell."""
    class Scripts(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=False)
            self.blocks = []
            self.current = None

        def handle_starttag(self, tag, attrs):
            if tag == 'script':
                if 'src' in dict(attrs):
                    raise EvidenceError('Original page unexpectedly uses an external script')
                self.current = []

        def handle_data(self, data):
            if self.current is not None:
                self.current.append(data)

        def handle_endtag(self, tag):
            if tag == 'script' and self.current is not None:
                self.blocks.append(hashlib.sha256(''.join(self.current).encode()).hexdigest())
                self.current = None

    parsed = Scripts()
    parsed.feed(html.decode('utf-8').replace('\r\n', '\n').replace('\r', '\n'))
    parsed.close()
    if len(parsed.blocks) != 3:
        raise EvidenceError('Expected three inline scripts in the verified creator page')
    return parsed.blocks


class BrowserProbe:
    def __init__(self, socket):
        self.socket = socket
        self.request_id = 0

    def call(self, method, **kwargs):
        self.request_id += 1
        self.socket.send(json.dumps({'id': self.request_id, 'method': method, 'params': kwargs}))
        while True:
            reply = json.loads(self.socket.recv())
            if reply.get('id') == self.request_id:
                break
        data = reply.get('result', {})
        if 'error' in reply or 'exceptionDetails' in data:
            raise EvidenceError('Chromium rejected the capture inspection')
        return data

    def loaded_scripts(self, expected_url, expected_hashes):
        # A late-attached debugger cannot always retrieve the raw navigated
        # response body. Inspect the loaded DOM separately from the HTTP hash.
        expression = '''(async (url) => {
            const hex = b => Array.from(new Uint8Array(b), x => x.toString(16).padStart(2,'0')).join('');
            const hash = async s => hex(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(s)));
            return Promise.all(Array.from(document.querySelectorAll('iframe'), async frame => {
                const doc = frame.contentDocument, own = frame.contentWindow;
                if (doc?.URL !== url || typeof own?.frame !== 'function' || own.TOTAL_FRAMES !== 420) return null;
                return Promise.all(Array.from(doc.scripts, script => script.hasAttribute('src') ? null : hash(script.textContent)));
            }));
        })(SOURCE_URL)'''.replace('SOURCE_URL', json.dumps(expected_url))
        data = self.call('Runtime.evaluate', expression=expression, awaitPromise=True, returnByValue=True)
        docs = data['result'].get('value') or []
        if not docs or any(hashes != expected_hashes for hashes in docs):
            raise EvidenceError('Loaded original iframe URL, renderer or script hashes differ')
        return {'documents': len(docs), 'loaded_inline_script_sha256': expected_hashes}

    def sample(self):
        value = self.call('Runtime.evaluate', returnByValue=True, expression='''(() => {
            const stage = window.pocketReferenceStage?.diagnostics();
            const bridge = window.pocketPiReference;
            const canvas = document.getElementById('reference-art');
            if (!stage?.ready || !canvas || !bridge) return null;
            const r = canvas.getBoundingClientRect();
            return {character: stage.character, sourceFrame: stage.frame, sourceDraws: stage.frames,
              presentation: bridge.presentation, animation: bridge.animation, visible: !document.hidden,
              viewport: [innerWidth, innerHeight], stageSize: [canvas.width, canvas.height],
              background: getComputedStyle(document.body).backgroundColor,
              stageBounds: [r.x, r.y, r.width, r.height]};
        })()''')['result'].get('value')
        if value is None:
            raise EvidenceError('Creator stage is not ready in the owned tab')
        return value

    def screenshot(self):
        data = self.call('Page.captureScreenshot', format='png', fromSurface=True)
        with Image.open(io.BytesIO(base64.b64decode(data['data'], validate=True))) as image:
            return image.convert('RGB')


@contextmanager
def attach(profile, app_url):
    try:
        import websocket
    except ImportError as exc:
        raise EvidenceError('websocket-client is required for composed-pixel proof') from exc

    path = Path(profile) / 'DevToolsActivePort'
    try:
        port = int(path.read_text().splitlines()[0])
    except (OSError, ValueError, IndexError) as exc:
        raise EvidenceError('Owned browser DevTools endpoint unavailable') from exc
    if not 1 <= port <= 65535:
        raise EvidenceError('Owned browser DevTools port invalid')
    opener = build_opener(ProxyHandler({}))
    with opener.open(f'http://127.0.0.1:{port}/json/list', timeout=2) as response:
        matches = [tab for tab in json.loads(response.read(131072)) if tab.get('type') == 'page' and tab.get('url') == app_url]
    if len(matches) != 1:
        raise EvidenceError('Expected exactly one owned app tab')
    target = urlsplit(matches[0]['webSocketDebuggerUrl'])
    if (target.scheme != 'ws' or target.hostname != '127.0.0.1' or target.port != port
            or not target.path.startswith('/devtools/page/')):
        raise EvidenceError('Unexpected owned browser inspection address')
    with closing(websocket.create_connection(target.geturl(), suppress_origin=True, timeout=5,
                                              http_no_proxy=['127.0.0.1'])) as connection:
        yield BrowserProbe(connection)


def compare_pixels(browser, composed, background=(6, 7, 11)):
    """Require a dark stage and matching, nontrivial bright letter pixels."""
    if browser.size != composed.size:
        raise EvidenceError('Chromium viewport and composited child crop differ in size')
    area = browser.width * browser.height
    if area == 0:
        raise EvidenceError('Empty Chromium viewport')
    expected, actual = browser.convert('RGB'), composed.convert('RGB')

    def mask(image):
        red, green, blue = image.split()
        return ImageChops.lighter(ImageChops.lighter(red, green), blue).point(lambda v: 255 if v >= 55 else 0)

    def background_ratio(image):
        difference = ImageChops.difference(image, Image.new('RGB', image.size, background))
        red, green, blue = difference.split()
        distance = ImageChops.lighter(ImageChops.lighter(red, green), blue)
        return sum(distance.histogram()[:13]) / area

    left, right = mask(expected), mask(actual)
    left_count, right_count = left.histogram()[255], right.histogram()[255]
    overlap = ImageChops.darker(left, right).histogram()[255]
    union = left_count + right_count - overlap
    iou = overlap / union if union else 0
    roi = left.getbbox()
    difference = ImageChops.difference(expected, actual)
    histogram = difference.crop(roi).histogram() if roi else []
    samples = sum(histogram)
    mean = sum((i % 256) * count for i, count in enumerate(histogram)) / samples if samples else None
    dark = [background_ratio(image) for image in (expected, actual)]
    enough = max(40, area // 2500)
    passed = (min(dark) >= .5 and min(left_count, right_count) >= enough
              and iou >= .80 and mean is not None and mean <= 12)
    return {'matches': passed, 'viewport': list(browser.size), 'foreground_roi': roi,
            'foreground_pixels': [left_count, right_count], 'foreground_iou': round(iou, 4),
            'stage_background_fraction': [round(value, 4) for value in dark],
            'foreground_roi_mean_rgb_error': round(mean, 3) if mean is not None else None}
