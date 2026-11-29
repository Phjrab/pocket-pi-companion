"""Host a reviewed, locally staged creator HTML adaptation in the Tk canvas."""
import math
from pathlib import Path
import queue
import secrets

from .three_d import CHARACTERS, EmbeddedBrowserView
from .motions import EMOTION_LABELS
from .themes import snapshot_theme, theme_routes


STAGE_PATH = 'reference-stage/'
MOODS = {
    **{emotion: emotion for emotion in EMOTION_LABELS},
    'idle': 'idle', 'touch': 'touch', 'pet': 'touch', 'listen': 'listen',
    'think': 'think', 'speak': 'talk', 'talk': 'talk', 'sleep': 'sleep', 'error': 'error',
    'surprise': 'surprise', 'reply': 'reply',
}
PRESENTATIONS = ('demo', 'companion')


def _finite_number(value, maximum):
    return type(value) in (float, int) and 0 <= value <= maximum and math.isfinite(value)


def validate_reference_diagnostics(value):
    required = {'character', 'presentation', 'mood', 'frames', 'animationTime',
                'animation', 'visible', 'renderSize', 'frameTiming'}
    if not isinstance(value, dict) or value.keys() != required:
        raise ValueError('Invalid reference diagnostics fields')
    if (value['character'] not in CHARACTERS or value['presentation'] not in PRESENTATIONS
            or value['mood'] not in MOODS.values()):
        raise ValueError('Invalid reference diagnostics state')
    if (type(value['frames']) is not int or not 0 <= value['frames'] < 2**53
            or not _finite_number(value['animationTime'], 86400000)
            or type(value['animation']) is not bool or type(value['visible']) is not bool):
        raise ValueError('Invalid reference diagnostics dimensions or flags')
    size = value['renderSize']
    if not isinstance(size, list) or len(size) != 2 or any(type(n) is not int or not 1 <= n <= 16384 for n in size):
        raise ValueError('Invalid reference rendering size')
    timing = value['frameTiming']
    if timing is not None:
        if not isinstance(timing, dict) or timing.keys() != {'count', 'p50Ms', 'p95Ms', 'maxMs'}:
            raise ValueError('Invalid reference frame timing fields')
        samples = [timing[key] for key in ('p50Ms', 'p95Ms', 'maxMs')]
        if (type(timing['count']) is not int or not 1 <= timing['count'] <= 120
                or not all(_finite_number(v, 86400000) for v in samples) or samples != sorted(samples)):
            raise ValueError('Invalid reference frame timing values')
    return {**value, 'renderSize': list(size), 'frameTiming': None if timing is None else dict(timing)}


class ReferenceView(EmbeddedBrowserView):
    """The caller owns selection, native dialogs, and fallback for other characters."""

    view_label = 'Original ASCII'
    hide_until_ready = True
    entry_route = STAGE_PATH + 'index.html'
    content_security_policy = (
        "default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
        "connect-src 'self'; img-src 'self' data: blob:; font-src 'self' data:; "
        "frame-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"
    )
    export_security_policy = (
        "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
        "img-src data: blob:; font-src data:; base-uri 'none'; "
        "frame-ancestors 'self'; form-action 'none'"
    )
    _validate_diagnostics = staticmethod(validate_reference_diagnostics)

    def __init__(self, parent, asset_root, on_event, *, character='chiikawa'):
        if character not in CHARACTERS:
            raise ValueError('Unsupported original ASCII character')
        super().__init__(parent, asset_root, on_event)
        self.character = character
        self.export_page = f'reference/{character}/index.html'
        self.generation = secrets.token_hex(16)

    def _load_routes(self):
        # Source identity and package staging are owned by original_ascii.
        from .original_ascii import reference_routes
        staged = reference_routes(self.asset_root, character=self.character)
        routes = {name: staged[name] for name in (self.entry_route, STAGE_PATH + 'stage.js', self.export_page)}
        routes.update(theme_routes(STAGE_PATH))
        web = Path(__file__).with_name('three_d_web')
        for filename, route in (('reference_bridge.js', 'pocket-pi-bridge.js'),
                                ('reference_runtime.js', 'pocket-pi-reference-runtime.js')):
            routes[STAGE_PATH + route] = ('text/javascript; charset=utf-8', (web / filename).read_bytes())
        kind, wrapper = routes[self.entry_route]
        # Attach app controls to our wrapper only. Original export bytes
        # returned by A5 remain byte-for-byte identical to the reviewed ZIP.
        if wrapper.count(b'</body>') != 1:
            raise ValueError('Invalid original ASCII stage wrapper')
        script = (f'<script type="module" data-pocket-pi-character="{self.character}" '
                  'src="./pocket-pi-reference-runtime.js"></script>').encode('ascii')
        routes[self.entry_route] = (kind, wrapper.replace(b'</body>', script + b'</body>'))
        return routes

    def _resolve_route(self, method, route, query):
        if route == self.export_page:
            return route if method == 'GET' and query == 'export' else None
        if query or route in ('state', 'event', 'status'):
            return None
        if route in (STAGE_PATH + 'state', STAGE_PATH + 'event', STAGE_PATH + 'status'):
            return route.removeprefix(STAGE_PATH)
        return route

    def _csp(self, route):
        if route == self.export_page:
            return self.export_security_policy
        return self.content_security_policy

    def _visual_snapshot(self, snapshot):
        if snapshot.get('character') != self.character:
            raise ValueError('Original ASCII character changed; replace the current browser view')
        presentation = snapshot.get('presentation', 'companion')
        if presentation not in PRESENTATIONS:
            raise ValueError('Unknown original ASCII presentation')
        mood = 'sleep' if snapshot.get('sleeping') else MOODS.get(snapshot.get('mood'), 'idle')
        action = snapshot.get('action')
        action_id = snapshot.get('action_id')
        if action not in ('blink', 'touch', 'wave', 'hop', 'turn') or not _finite_number(action_id, 2**53-1):
            action = action_id = None
        return {
            'character': self.character, 'generation': self.generation, 'presentation': presentation, 'mood': mood,
            'theme': snapshot_theme(snapshot.get('theme')),
            'action': action, 'actionId': action_id, 'animation': bool(snapshot.get('animation')),
            'active': bool(snapshot.get('active')) and not snapshot.get('cleaning'),
            'cleaning': bool(snapshot.get('cleaning')),
        }

    def _set_snapshot(self, clean):
        previous = self._snapshot
        epoch = previous.get('inputEpoch', 0)
        if any(clean[key] != previous.get(key) for key in ('active', 'presentation')):
            epoch += 1
            while True:
                try:
                    self._events.get_nowait()
                except queue.Empty:
                    break
            self._diagnostics = None
        elif any(clean[key] != previous.get(key) for key in ('mood', 'animation', 'actionId')):
            self._diagnostics = None
        clean['inputEpoch'] = epoch
        super()._set_snapshot(clean)

    def _queue_event(self, event, data):
        with self._lock:
            if (not self._status_current(data) or not self._snapshot.get('active')
                    or type(data.get('epoch')) is not int
                    or data['epoch'] != self._snapshot.get('inputEpoch')):
                return False
            return super()._queue_event(event, data)

    def _status_current(self, data):
        return data.get('generation') == self.generation and bool(self._snapshot)

    def _after_hide(self):
        # Prefer any already focused native widget, such as a chat entry.
        # focus_set queues the canvas as Tk's focus without activating it
        # over another window or bypassing the window manager.
        try:
            focus = self.parent.focus_displayof()
        except KeyError:
            focus = None
        if focus is None:
            self.parent.focus_set()

    def _diagnostic_matches(self, diagnostic):
        return (super()._diagnostic_matches(diagnostic)
                and diagnostic['presentation'] == self._snapshot.get('presentation')
                and diagnostic['mood'] == self._snapshot.get('mood')
                and diagnostic['animation'] == self._snapshot.get('animation'))
