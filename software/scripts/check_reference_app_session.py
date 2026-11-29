#!/usr/bin/env python3
"""Exercise the product Tk + Chromium reference display on a Pi desktop.

Run from the local desktop with the normal Pocket Pi app closed. Use a new
private output directory. This harness opens its own windows, injects XTest
input and kills only a Chromium process that it started. It never edits the
provided assets or uses the real settings, provider store or API key.

Example:
  PYTHONPATH=software python software/scripts/check_reference_app_session.py \
    --characters chiikawa --original-ascii-assets /private/reference \
    --assets software/assets/private_characters --three-d-assets /private/volume-v3 \
    --ascii-cache /private/ascii-cache --output /private/new-result

Use --characters chiikawa hachiware usagi for the three-character release.
--local-config opts into a synthetic request to the configured local service.
--video records a short product-window WebP if the compositor can capture it.
Original pixel evidence uses websocket-client against the test browser's held
loopback debug endpoint, plus grim and a single unscaled Wayland output.
Run both harnesses from the release under test. For older revisions, use the
harness from that revision with --source-root pointing to that same release.
"""
import argparse
from contextlib import contextmanager
import ctypes
import ctypes.util
from datetime import datetime, timezone
import hashlib
import http.client
import json
import os
from pathlib import Path
import platform
import socket
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import urlsplit
from urllib.parse import urljoin

from reference_capture_evidence import (
    EvidenceError, ReferenceCapture, attach, compare_pixels,
    original_script_hashes, reference_capture_coverage, window_focus,
)

APP_TITLE = 'Pocket Pi Reference Acceptance'
REFERENCES = ('chiikawa', 'hachiware', 'usagi')
LEGACY_REMOVED = ('speaki', 'kurimanju')  # Migration fixtures only.
# Frame ranges from the reviewed original runtime. These are export-frame
# indices, not predicted FPS or evidence of a frame actually presented.
ORIGINAL_MOTION_RANGES = {'blink': (84, 105), 'hop': (224, 249), 'turn': (132, 216)}


def startup_reason(error):
    detail = str(error).lower()
    if 'devnull' in detail and 'attribute' in detail:
        return 'inspection launcher is missing its stdio constant'
    if 'x11' in detail or 'xwayland' in detail:
        return 'X11 display or embedding error'
    if 'timed out' in detail:
        return 'startup timed out'
    if 'chromium' in detail:
        return 'Chromium unavailable or exited'
    if any(word in detail for word in ('asset', 'zip', 'file', 'source')):
        return 'missing or invalid local source'
    return 'browser startup failed'


def window_size(value):
    try:
        width, height = map(int, value.lower().split('x'))
        if 320 <= width <= 7680 and 240 <= height <= 4320:
            return width, height
    except ValueError:
        pass
    raise argparse.ArgumentTypeError('expected WIDTHxHEIGHT (320x240 minimum)')


def bounded_integer(low, high):
    def parse(value):
        number = int(value)
        if not low <= number <= high:
            raise argparse.ArgumentTypeError(f'expected integer in {low}..{high}')
        return number
    return parse


def parser():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--source-root', type=Path, default=Path(__file__).resolve().parents[2])
    for name in ('original-ascii-assets', 'assets', 'output'):
        cli.add_argument('--' + name, type=Path, required=True)
    for name in ('three-d-assets', 'ascii-cache', 'local-config'):
        cli.add_argument('--' + name, type=Path)
    cli.add_argument('--characters', nargs='+', choices=REFERENCES, default=['chiikawa'])
    cli.add_argument('--size', type=window_size, default=(960, 720))
    cli.add_argument('--video', action='store_true')
    cli.add_argument('--no-capture', action='store_true', help='Run functional checks without compositor images')
    cli.add_argument('--right-panels-only', action='store_true',
                     help='Run the right panel, character selection, favorite and modal scenarios')
    cli.add_argument('--restarts', type=bounded_integer(2, 20), default=3,
                     help='Number of healthy product start/exit cycles')
    cli.add_argument('--measure-seconds', type=bounded_integer(0, 120), default=0,
                     help='Sample each character/mode for N seconds, after two seconds of settling (0 disables)')
    cli.add_argument('--llm-pid', type=bounded_integer(1, 2**31-1),
                     help='Sample this existing local model process read-only')
    cli.add_argument('--compare', type=Path, help='An earlier result.json from the same measured workload')
    return cli


def digest(data):
    return hashlib.sha256(data).hexdigest()


def tcp_closed(port):
    try:
        with socket.create_connection(('127.0.0.1', port), timeout=.15):
            return False
    except ConnectionRefusedError:
        return True
    except OSError:
        return False


def proc_profile_users(profile):
    argument = os.fsencode('--user-data-dir=' + profile)
    users = []
    for entry in Path('/proc').iterdir():
        if entry.name.isdecimal():
            try:
                if argument in (entry / 'cmdline').read_bytes().split(b'\0'):
                    users.append(int(entry.name))
            except (FileNotFoundError, ProcessLookupError, PermissionError):
                continue
    return users


def summarize_usage(samples):
    """Compare only CPU windows wholly in the phase and keep RSS scope explicit."""
    result = {}
    for field in ('app', 'chromium_tree', 'llm'):
        cpu = [row[field]['cpu_percent'] for row in samples if row.get('same_phase_as_previous')
               and row.get(field) and row[field]['cpu_percent'] is not None]
        rss = [row[field]['rss_kib'] for row in samples if row.get(field)]
        result[field] = {'cpu_median_percent': statistics.median(cpu) if cpu else None,
                         'cpu_windows': len(cpu), 'peak_rss_kib': max(rss, default=None)}
    return result


def compare_measurements(candidate, baseline):
    """Pair only matching workload, geometry and sampling lengths."""
    def key(row):
        return (row['character'], row['mode'], row['workload'], row['target_s'], tuple(row['canvas_size']))

    if baseline.get('measurement_protocol') != candidate.get('measurement_protocol'):
        return {'status': 'unverified', 'reason': 'Different measurement protocols'}
    if baseline.get('measurement_environment') != candidate.get('measurement_environment'):
        return {'status': 'unverified', 'reason': 'Different OS, machine, device model or session metadata'}
    older = {key(row): row for row in baseline.get('measurements', [])}
    rows = []
    for current in candidate['measurements']:
        previous = older.get(key(current))
        if previous is None:
            continue
        deltas = {}
        for component, metrics in current.get('resources', {}).items():
            other = previous.get('resources', {}).get(component)
            if not other:
                continue
            deltas[component] = {metric: metrics[metric] - other[metric]
                                 for metric in ('cpu_median_percent', 'peak_rss_kib')
                                 if metrics[metric] is not None and other[metric] is not None}
        rows.append({'character': current['character'], 'mode': current['mode'],
                     'canvas_size': current['canvas_size'], 'resource_delta': deltas,
                     'baseline_cadence': previous['cadence'], 'candidate_cadence': current['cadence']})
    if not rows:
        return {'status': 'unverified', 'reason': 'No matched character, mode, workload, duration and canvas'}
    return {'status': 'matched', 'baseline_source': baseline.get('source'), 'pairs': rows,
            'limits': 'Run order, cache warmth, clocks and background activity can change these measurements.'}


def capture_error_kind(error):
    """Report a bounded reason without recording command arguments or paths."""
    if isinstance(error, FileNotFoundError):
        return 'capture_tool_missing'
    if isinstance(error, subprocess.TimeoutExpired):
        return 'capture_tool_timeout'
    if isinstance(error, subprocess.CalledProcessError):
        return 'capture_tool_failed'
    detail = str(error)
    for marker, kind in (
        ('bounds outside visible output', 'outside_output'),
        ('unmapped capture window', 'window_unmapped'),
        ('acquire Tk focus', 'focus_not_acquired'),
        ('lost Tk focus', 'focus_lost'),
        ('focus or identity changed during grim', 'focus_changed'),
        ('focus was not checked around grim', 'focus_not_observed'),
        ('moved or resized during grim', 'window_moved'),
        ('Unexpected grim image', 'unexpected_image'),
        ('one unscaled, unrotated output', 'unsupported_output_layout'),
        ('active Wayland output', 'output_unavailable'),
    ):
        if marker in detail:
            return kind
    return type(error).__name__


class Input:
    def __init__(self, x11):
        self.connection, self.xlib = x11.d, x11.x
        library = ctypes.util.find_library('Xtst')
        if not library:
            raise RuntimeError('Install the XTest library for input checks')
        self.xtst = ctypes.CDLL(library)
        pointer, integer, unsigned, ulong = ctypes.c_void_p, ctypes.c_int, ctypes.c_uint, ctypes.c_ulong
        self.xtst.XTestFakeMotionEvent.argtypes = [pointer, integer, integer, integer, ulong]
        self.xtst.XTestFakeButtonEvent.argtypes = [pointer, unsigned, integer, ulong]
        self.xtst.XTestFakeKeyEvent.argtypes = [pointer, unsigned, integer, ulong]
        self.xlib.XStringToKeysym.argtypes = [ctypes.c_char_p]
        self.xlib.XStringToKeysym.restype = ulong
        self.xlib.XKeysymToKeycode.argtypes = [pointer, ulong]
        self.xlib.XKeysymToKeycode.restype = ctypes.c_ubyte

    def click(self, x, y):
        self.xtst.XTestFakeMotionEvent(self.connection, -1, x, y, 0)
        for pressed in (1, 0):
            self.xtst.XTestFakeButtonEvent(self.connection, 1, pressed, 0)
        self.xlib.XFlush(self.connection)

    def key(self, name, modifier=None):
        def send(key, pressed):
            sym = self.xlib.XStringToKeysym(key.encode('ascii'))
            code = self.xlib.XKeysymToKeycode(self.connection, sym)
            if not code:
                raise ValueError(f'No X11 keycode for {key}')
            self.xtst.XTestFakeKeyEvent(self.connection, code, pressed, 0)
        if modifier:
            send(modifier, 1)
        send(name, 1)
        send(name, 0)
        if modifier:
            send(modifier, 0)
        self.xlib.XFlush(self.connection)


class Acceptance:
    def __init__(self, args, result, scratch, capture_support):
        from PIL import Image
        from pocket_pi import app as app_module
        from pocket_pi.app import App, ROOT, load_json
        from pocket_pi.chat_provider import ChatProviderStore
        from pocket_pi.display import TkDisplay
        from pocket_pi.hdmi_ui import TouchUI
        from pocket_pi.render import Renderer
        from pocket_pi.settings import Settings
        from pocket_pi.three_d import X11

        self.args, self.result, self.scratch = args, result, scratch
        self.capture_support = capture_support
        self.Image = Image
        self.Display, self.Ui, self.X11 = TkDisplay, TouchUI, X11
        self.App, self.Settings, self.Renderer = App, Settings, Renderer
        self.original_favorites = hasattr(app_module, 'ORIGINAL_ASCII_MOTIONS')
        self.store = ChatProviderStore(scratch / 'provider')
        self.personas = load_json(ROOT / 'config/personas.json')
        local = load_json(args.local_config)['text_chat'] if args.local_config else {
            'enabled': True, 'endpoint': 'http://127.0.0.1:1/v1/chat/completions',
            'model': 'local', 'max_tokens': 96, 'timeout': 90,
        }
        self.config = {'text_chat': local, 'peripherals': {}, 'voice': {'enabled': False}}
        self.display = None
        self.views = {}
        self.x_observations = []
        self.capture_screen = None
        self.capture_focus = {}
        self.resource_trial = SimpleNamespace(start=time.monotonic(), resource_context=('functional', None))

    def record(self, name, outcome, **details):
        self.result['checks'].append({'name': name, 'status': outcome, **details})

    def check(self, name, condition, *, required=False, **details):
        self.record(name, 'passed' if condition else 'failed', **details)
        if not condition and required:
            raise AssertionError(name)
        return condition

    def pending(self, name, reason, **details):
        self.record(name, 'unverified', reason=reason, **details)

    @contextmanager
    def sampling(self):
        if not self.args.measure_seconds:
            yield
            return
        from soak_local_dialogue import sample_resources

        stop = threading.Event()
        output = self.args.output / 'resources.jsonl'
        failures = []
        model = SimpleNamespace(pid=self.args.llm_pid) if self.args.llm_pid else None

        def collect():
            try:
                sample_resources(self.resource_trial, model, 1, output, stop)
            except Exception as exc:
                failures.append(type(exc).__name__)

        worker = threading.Thread(target=collect, name='reference-acceptance-metrics', daemon=True)
        worker.start()
        try:
            yield
        finally:
            stop.set()
            worker.join(timeout=3)
            if failures or worker.is_alive() or not output.is_file():
                self.pending('Linux resource samples', 'Sampler did not finish')
            else:
                self.result['resources_file'] = output.name
                by_phase = {}
                with output.open(encoding='utf-8') as stream:
                    for line in stream:
                        row = json.loads(line)
                        by_phase.setdefault(row['phase'], []).append(row)
                for measurement in self.result['measurements']:
                    rows = by_phase.get(measurement['phase'], [])
                    measurement['resources'] = summarize_usage(rows)
                    measurement['resource_samples'] = len(rows)

    def resource_phase(self, phase, view=None):
        process = self.views.get(view, {}).get('process')
        self.resource_trial.resource_context = (phase, process.pid if process else None)

    def create(self, settings_path=None):
        settings = self.Settings(settings_path or self.scratch / 'settings.json')
        if settings_path is None:
            settings.update(character=self.args.characters[0], visual_mode='2d', sleep_seconds=0, animation=True)
        renderer = self.Renderer(self.args.assets, ascii_cache=self.args.ascii_cache)
        app = self.App(settings, self.config, self.personas, renderer, chat_store=self.store)
        display = self.Display(app, size=self.args.size, title=APP_TITLE,
                               three_d_assets=self.args.three_d_assets,
                               original_ascii_assets=self.args.original_ascii_assets)
        self.display = display
        self.app, self.root = app, display.root
        self.root.update_idletasks()
        display.touch_ui = self.Ui(display)
        display.update()
        self.pump(.2)

    def remember(self):
        d = self.display
        for attr in ('original_ascii', 'three_d', 'retiring_browser'):
            v = getattr(d, attr, None)
            if v is None:
                continue
            with v._lock:
                resources = self.views.setdefault(v, {})
                if v._process is not None:
                    resources['process'] = v._process
                if v._server is not None:
                    resources['port'] = v._server.server_port
                if v._profile is not None:
                    resources['profile'] = v._profile.name

    def pump(self, seconds, until=None):
        deadline = time.monotonic() + seconds
        while True:
            self.remember()
            if not self.display.closed:
                self.root.update()
                if self.display.error is not None:
                    raise RuntimeError('Product Tk callback failed') from self.display.error
            self.remember()
            if until is not None and until():
                return True
            if time.monotonic() >= deadline:
                return until is None
            time.sleep(.012)

    def mode(self, name):
        self.display.touch_ui.dismiss()
        for _ in range(3):
            if self.app.settings.values['visual_mode'] == name:
                break
            self.display.toggle_visual_mode()
        self.check(f'selected display mode {name}', self.app.settings.values['visual_mode'] == name, required=True)

    def choose(self, name):
        self.display.touch_ui.choose(name)
        self.check(f'selected character {name}', self.app.state.character == name, required=True)

    def child(self, view):
        if view is None or not view._window or not view._x:
            return None
        x11 = view._x
        parent, _ = x11._guard(x11._tree, view._window)
        attrs = x11._guard(x11._attributes, view._window)
        return {'window': view._window, 'parent': parent, 'map_state': attrs.map_state,
                'bounds': [attrs.x, attrs.y, attrs.width, attrs.height]}

    def ready(self, attr='original_ascii', *, new=False):
        def visible():
            v = getattr(self.display, attr)
            if not v or not v.ready or not v._visible:
                return False
            if attr == 'original_ascii':
                return (v._web_ready and self.display.reference_presenting
                        and v._snapshot.get('character') == self.app.state.character)
            d = v.diagnostics or {}
            return d.get('character') == self.app.state.character and d.get('visible') is True
        shown = self.pump(16, visible)
        problems = []
        if not shown:
            active_view = getattr(self.display, attr, None)
            inspected = list(self.views)
            if active_view is not None and active_view not in self.views:
                inspected.append(active_view)
            for browser in inspected:
                if browser.error:
                    # Never include raw Chromium arguments, token URLs or profile paths.
                    problems.append({'view': browser.view_label,
                                     'reason': startup_reason(browser.error)})
        self.check(f'{attr} web frame for {self.app.state.character}', shown,
                   required=True, startup_errors=problems)
        view = getattr(self.display, attr)
        self.embedding(view, True)
        diagnostic = view.diagnostics or {}
        self.result['frames'].append({key: diagnostic[key] for key in
            ('character', 'animation', 'animationTime', 'frames', 'frameTiming', 'renderSize', 'clip')
            if key in diagnostic})
        if new:
            lifecycle = [event for owner, event in self.x_observations if owner is view]
            hidden = next((i for i, event in enumerate(lifecycle)
                           if event['event'] == 'hide' and event['map_state'] == 0), None)
            shown = next((i for i, event in enumerate(lifecycle) if event['event'] == 'show'), None)
            self.check('X11 embed is hidden before first verified show',
                       shown is not None and hidden is not None and hidden < shown
                       and lifecycle[shown]['web_ready'] and lifecycle[shown]['map_state'] == 2,
                       observations=lifecycle)
        return view

    def reference_has_failed(self):
        # The 1-character checkpoint used a bool; the three-character product
        # tracks failure per selected character.
        d = self.display
        if hasattr(d, 'failed_reference_character'):
            return d.failed_reference_character == self.app.state.character
        if hasattr(d, 'reference_failed'):
            return bool(d.reference_failed)
        raise AssertionError('Display has no recognized reference failure indicator')

    def measure_idle(self):
        if not self.args.measure_seconds:
            self.pending('matched frame and resource sampling', '--measure-seconds not supplied')
            return
        from soak_local_dialogue import interval_stats

        for mode in ('2d', 'ascii', '3d'):
            if mode == '3d' and not self.args.three_d_assets:
                self.pending('3D measurements', '--three-d-assets not supplied')
                continue
            self.mode(mode)
            for character in self.args.characters:
                self.choose(character)
                view = self.ready('original_ascii' if mode == 'ascii' else 'three_d') if mode != '2d' else None
                if view is None:
                    self.check('2D sample uses Tk only', self.pump(12, self.display.browser_slot_available)
                               and self.display.original_ascii is None and self.display.three_d is None,
                               required=True)
                self.app.event('cancel')
                self.pump(2)
                phase = f'idle:{character}:{mode}'
                canvas = self.display.canvas
                size = [canvas.winfo_width(), canvas.winfo_height()]
                start = time.monotonic()
                self.resource_phase(phase, view)
                draws, windows = [], {}
                configure = canvas.itemconfigure

                def configure_and_observe(item, *args, **kwargs):
                    result = configure(item, *args, **kwargs)
                    if item == self.display.image_id and 'image' in kwargs:
                        draws.append(time.monotonic())
                    return result

                try:
                    with patch.object(canvas, 'itemconfigure', configure_and_observe):
                        while time.monotonic() - start < self.args.measure_seconds:
                            self.pump(.1)
                            if view is not None:
                                data = view.diagnostics or {}
                                timing = data.get('frameTiming')
                                if (timing and data.get('visible') and data.get('character') == character
                                        and view._diagnostics_at >= start):
                                    windows[data['frames']] = dict(timing)
                    if view is not None:
                        self.embedding(view, True)
                    gaps = [(after - before) * 1000 for before, after in zip(draws, draws[1:])]
                    self.result['measurements'].append({
                        'phase': phase, 'character': character, 'mode': mode, 'workload': 'idle-no-input',
                        'target_s': self.args.measure_seconds, 'elapsed_s': round(time.monotonic() - start, 3),
                        'canvas_size': size, 'cadence': {'tk_image_updates': len(draws),
                            'tk_image_intervals': interval_stats(gaps), 'browser_windows': list(windows.values())},
                    })
                    if view is not None and not windows:
                        self.pending(phase + ' browser cadence', 'No bounded timing window emitted; static pose may produce few draws')
                finally:
                    self.resource_phase('functional')

    def embedding(self, view, visible):
        state = self.child(view)
        canvas = self.display.canvas
        target = [0, 0, canvas.winfo_width(), canvas.winfo_height()]
        mapped = state is not None and state['map_state'] == (2 if visible else 0)
        self.check(f'X11 canvas child {"mapped" if visible else "hidden"}',
                   mapped and state['parent'] == canvas.winfo_id() and (not visible or state['bounds'] == target),
                   required=visible, x11=state, canvas=target)
        if visible:
            displayed = [v for v in (self.display.original_ascii, self.display.three_d) if v and v._visible]
            retired = [v for v, resources in self.views.items() if v is not view and
                       resources.get('process') and resources['process'].poll() is None]
            self.check('only one owned browser active', displayed == [view] and not retired)

    @contextmanager
    def observe_x11(self):
        def wrap(name):
            normal = getattr(self.X11, name)
            def observed(x11, window, *args):
                result = normal(x11, window, *args)
                self.remember()
                for view in self.views:
                    if view._x is x11 and view._window == window:
                        state = self.child(view)
                        self.x_observations.append((view, {'event': name, **state, 'web_ready': view._web_ready}))
                        break
                return result
            return observed
        with patch.object(self.X11, 'hide', wrap('hide')), patch.object(self.X11, 'show', wrap('show')):
            yield

    @contextmanager
    def browser_inspection(self):
        if self.args.no_capture and not self.original_favorites:
            yield
            return
        from pocket_pi import three_d

        launcher = subprocess.Popen

        def inspectable(command, *args, **kwargs):
            if any(item.startswith('--app=http://127.0.0.1:') for item in command):
                command = [*command, '--remote-debugging-address=127.0.0.1', '--remote-debugging-port=0']
            return launcher(command, *args, **kwargs)

        # Change only the browser launch in this disposable test process.
        proxy = SimpleNamespace(**vars(subprocess))
        proxy.Popen = inspectable
        with patch.object(three_d, 'subprocess', proxy):
            yield

    def reference_capture_session(self, view):
        if self.capture_screen is None:
            self.capture_screen = self.capture_support.output_size()
        session = self.capture_support.CaptureSession(self.display, self.args, {'steps': []},
                                                      self.capture_screen, self.Image)
        return ReferenceCapture(session, self.root, lambda: window_focus(
            view._x, self.root, self.display.canvas, view._window, APP_TITLE), self.capture_focus)

    def fresh_reference_draw(self, view):
        character = self.app.state.character
        expected = view._snapshot.get('presentation')
        initial = (view.diagnostics or {}).get('frames', 0)
        started = time.monotonic()

        def fresh():
            state = view.diagnostics or {}
            return (view._diagnostics_at >= started and state.get('character') == character
                    and state.get('presentation') == expected and state.get('visible') is True
                    and state.get('frames', 0) >= 2 and state['frames'] > initial)

        # The normal companion pose is static until a touch. Exercise the
        # product state transition without diverting the window's focus.
        self.app.event('touch', 'Acceptance capture')
        if not self.pump(5, fresh):
            raise EvidenceError('No fresh visible draw for the selected character and presentation')
        return {k: view.diagnostics[k] for k in ('character', 'presentation', 'frames')}

    def proved_frame(self, view, session, browser):
        expected_bounds = self.capture_support.box(self.display.canvas)
        expected_character = self.app.state.character
        expected_presentation = view._snapshot.get('presentation')
        before = self.child(view)
        if (before is None or before['parent'] != self.display.canvas.winfo_id()
                or before['map_state'] != 2 or before['bounds'] != [0, 0, *expected_bounds[2:]]):
            raise EvidenceError('Chromium is not mapped as the current canvas child')
        prior = browser.sample()
        if (prior['character'] != expected_character or prior['presentation'] != expected_presentation
                or not prior['visible'] or prior['sourceDraws'] < 2
                or prior['viewport'] != expected_bounds[2:] or prior['background'] != 'rgb(6, 7, 11)'):
            raise EvidenceError('Browser document does not show the expected original stage')
        browser_image = browser.screenshot()
        region, image = session.read_frame()
        if self.child(view) != before or self.capture_support.box(self.display.canvas) != expected_bounds:
            raise EvidenceError('Mapped child moved during composition capture')
        after = browser.sample()
        if (prior['sourceFrame'], prior['sourceDraws']) != (after['sourceFrame'], after['sourceDraws']):
            raise EvidenceError('Original frame changed during comparison')
        if not self.capture_support.contains(region, expected_bounds):
            raise EvidenceError('Canvas bounds outside verified app capture')
        x, y = expected_bounds[0] - region[0], expected_bounds[1] - region[1]
        width, height = expected_bounds[2:]
        child_image = image.crop((x, y, x+width, y+height))
        metrics = compare_pixels(browser_image, child_image)
        return image, {'region': region, 'canvas': expected_bounds, 'x11': before, 'browser': prior,
                       'pixel_comparison': metrics, 'focus': dict(session.observations)}

    @contextmanager
    def reference_evidence(self, view, *, fresh):
        self.capture_focus = {}
        address = self.owned_address(view)
        character = self.app.state.character
        member = f'{character}/index.html'
        expected = self.result['original_sha256'][member]
        source_url = urljoin(address.geturl(), f'../reference/{member}?export')
        profile = self.views[view]['profile']
        with attach(profile, address.geturl()) as browser:
            draws = self.fresh_reference_draw(view) if fresh else None
            # Wait for the authored touch to finish so the two screenshots
            # bracket the same exact, stable source frame.
            if fresh:
                self.pump(1)
            status, raw = self.read_reference_source(view, member)
            source = digest(raw)
            if status != 200 or source != expected:
                raise EvidenceError('Served inner HTML differs from the verified ZIP')
            loaded = browser.loaded_scripts(source_url, original_script_hashes(raw))
            session = self.reference_capture_session(view)
            yield session, browser, {'original_html_sha256': source, 'fresh_visible_diagnostic': draws, **loaded}

    def capture_reference(self, label, view, *, fresh=True):
        settings = self.app.settings
        previous_animation = settings.values['animation']
        froze = False
        try:
            with self.reference_evidence(view, fresh=fresh) as (session, browser, evidence):
                if fresh and self.original_favorites and previous_animation:
                    # Current companion idle continuously loops. Use the app's
                    # real animation toggle for one stable source-frame pair.
                    settings.update(animation=False)
                    froze = True
                    deadline = time.monotonic() + 4
                    while time.monotonic() < deadline:
                        self.pump(.08)
                        if view._snapshot.get('animation') is False and browser.sample()['sourceFrame'] == 72:
                            break
                    else:
                        raise EvidenceError('Original fixed pose did not settle after disabling animation')
                    evidence['capture_pose'] = 'product animation off, original export frame 72'
                for attempt in range(3):
                    try:
                        image, details = self.proved_frame(view, session, browser)
                        if froze and details['browser']['sourceFrame'] != 72:
                            raise EvidenceError('Original frame changed during comparison')
                        break
                    except EvidenceError as error:
                        if str(error) != 'Original frame changed during comparison' or attempt == 2:
                            raise
                        self.pump(.35)
                matched = details['pixel_comparison']['matches']
                self.check(f'{label} contains composited original ASCII pixels', matched, **evidence, **details)
                if matched:
                    path = self.args.output / (label + '.png')
                    image.save(path)
                    self.result['captures'].append({'file': path.name, 'subject': 'verified app root', **evidence, **details})
                return (image, details) if matched else (None, None)
        except Exception as error:
            self.note_capture_failure(f'capture {label}', error, self.root, focus=self.capture_focus)
            return None, None
        finally:
            if froze:
                settings.update(animation=previous_animation)
                self.pump(.3)

    def note_capture_failure(self, label, error, window, *, focus=None):
        details = {'capture_error': str(error) if isinstance(error, EvidenceError) else capture_error_kind(error),
                   'output_size': self.capture_screen}
        try:
            details.update(window_bounds=self.capture_support.box(window),
                           window_viewable=bool(window.winfo_viewable()))
        except Exception:
            pass  # The window might have been destroyed during capture.
        if focus:
            details['focus'] = dict(focus)
        self.pending(label, 'Verified app-only capture unavailable', **details)

    def restore_windowed_size(self, before):
        # The compositor can initially clamp a requested height to fit below
        # its panel. Restore that actual size rather than the CLI request.
        width, height = before[2:]
        self.root.geometry(f'{width}x{height}')
        self.pump(2, lambda: self.capture_support.box(self.root)[2:] == [width, height])
        self.pump(.15)
        actual = self.capture_support.box(self.root)
        self.check('windowed size restored after fullscreen', actual[2:] == [width, height],
                   before=before, after=actual)

    def capture(self, label, window=None, focus=None):
        if self.args.no_capture:
            self.pending(f'capture {label}', '--no-capture')
            return
        if label.startswith('original-') or label == 'fullscreen':
            if not self.display.reference_presenting or self.display.original_ascii is None:
                self.pending(f'capture {label}', 'The current original browser is not presenting')
                return
            self.capture_reference(label, self.display.original_ascii)
            return
        target = window or self.root
        try:
            if self.capture_screen is None:
                self.capture_screen = self.capture_support.output_size()
            capture = self.capture_support.CaptureSession(self.display, self.args, {'steps': []}, self.capture_screen, self.Image)
            capture.focus_window(target, focus)
            path = self.args.output / (label + '.png')
            region = capture.read_frame(path, target)
            self.result['captures'].append({'file': path.name, 'region': region, 'subject': 'app dialog' if window else 'app root'})
        except Exception as error:
            self.note_capture_failure(f'capture {label}', error, target)

    def video(self):
        if not self.args.video or self.args.no_capture:
            return
        view = self.display.original_ascii
        try:
            frames, sampled_at, source_frames = [], [], []
            matched_frames = []
            with self.reference_evidence(view, fresh=True) as (session, browser, evidence):
                for i in range(12):
                    if i in (2, 7):
                        self.app.event('touch', 'Acceptance video')
                    try:
                        image, details = self.proved_frame(view, session, browser)
                    except EvidenceError as error:
                        if str(error) != 'Original frame changed during comparison':
                            raise
                        self.pump(.14)
                        continue
                    if details['pixel_comparison']['matches']:
                        image.thumbnail((960, 720))
                        frames.append(image)
                        sampled_at.append(time.monotonic())
                        source_frames.append(details['browser']['sourceFrame'])
                        matched_frames.append(details)
                    self.pump(.14)
            if len(set(source_frames)) < 2:
                self.pending('verified original app video', 'Fewer than two distinct matched compositor frames')
                return
            intervals = [max(1, round((b-a)*1000)) for a, b in zip(sampled_at, sampled_at[1:])] + [160]
            path = self.args.output / 'product-reference.webp'
            frames[0].save(path, save_all=True, append_images=frames[1:], duration=intervals, loop=0)
            self.result['captures'].append({'file': path.name, 'subject': 'verified app root', 'interval_ms': intervals,
                                            'matched_source_frames': source_frames, 'matched_frames': matched_frames,
                                            **evidence})
        except Exception as error:
            self.note_capture_failure('app video', error, self.root, focus=self.capture_focus)

    def static_capture(self, view):
        if self.args.no_capture:
            self.pending('static original frame capture', '--no-capture')
            return
        try:
            snapshots = []
            static_frames = []
            with self.reference_evidence(view, fresh=False) as (session, browser, evidence):
                for _ in range(2):
                    image, details = self.proved_frame(view, session, browser)
                    if not details['pixel_comparison']['matches'] or details['browser']['animation'] is not False:
                        break
                    snapshots.append((details['browser']['sourceFrame'], details['browser']['sourceDraws']))
                    static_frames.append(details)
                    self.pump(.55)
            stable = len(snapshots) == 2 and snapshots[0] == snapshots[1]
            self.check('animation off keeps verified original pixels without new draws', stable, **details)
            if stable:
                path = self.args.output / 'static-original.png'
                image.save(path)
                self.result['captures'].append({'file': path.name, 'subject': 'verified app root',
                                                'static_frames': static_frames, **evidence, **details})
        except Exception as error:
            self.note_capture_failure('static original frame capture', error, self.root, focus=self.capture_focus)

    def owned_address(self, view):
        # Use only the URL of this run's Chromium. Do not record its token.
        proc = self.views[view]['process']
        address = urlsplit(next(arg.partition('=')[2] for arg in proc.args if arg.startswith('--app=')))
        if address.scheme != 'http' or address.hostname != '127.0.0.1' or address.port != self.views[view]['port']:
            raise AssertionError('Not the owned loopback server')
        return address

    def post_browser(self, view, endpoint, payload):
        address = self.owned_address(view)
        path = address.path.rsplit('/', 1)[0] + '/' + endpoint
        conn = http.client.HTTPConnection(address.hostname, address.port, timeout=2)
        try:
            body = json.dumps(payload)
            conn.request('POST', path, body, {'Content-Type': 'application/json',
                                             'Origin': f'http://127.0.0.1:{address.port}'})
            response = conn.getresponse()
            response.read(4096)
            return response.status
        finally:
            conn.close()

    def stale(self, view, epoch):
        return self.post_browser(view, 'event', {'type': 'next', 'generation': view.generation, 'epoch': epoch})

    def read_reference_source(self, view, member):
        address = self.owned_address(view)
        prefix = address.path.split('/', 2)[1]
        conn = http.client.HTTPConnection(address.hostname, address.port, timeout=3)
        try:
            conn.request('GET', f'/{prefix}/reference/{member}?export')
            response = conn.getresponse()
            return response.status, response.read(1024 * 1024 + 1)
        finally:
            conn.close()

    def check_served_source(self, view, character):
        member = f'{character}/index.html'
        status, raw = self.read_reference_source(view, member)
        sha = digest(raw)
        self.check('actual browser host serves original ZIP bytes',
                   status == 200 and sha == self.result['original_sha256'][member],
                   character=character, served_sha256=sha)

    def click_button(self, device, button):
        self.check('motion control is mapped and enabled', bool(button.winfo_viewable())
                   and button.cget('state') != 'disabled', required=True)
        x, y, width, height = self.capture_support.box(button)
        device.click(x + width//2, y + height//2)

    def side_panel(self, sheet):
        ui = self.display.touch_ui
        if not (ui.active and ui.current_sheet() == sheet and ui.drawer.winfo_viewable()
                and self.display.reference_presenting):
            return None
        x, y, width, height = self.capture_support.box(ui.drawer)
        cx, cy, cw, ch = self.capture_support.box(self.display.canvas)
        rx, ry, rw, rh = self.capture_support.box(self.root)
        if not (rx <= cx < cx+cw <= x < x+width <= rx+rw and ry <= cy < cy+ch <= ry+rh
                and ry <= y < y+height <= ry+rh and max(cy, y) < min(cy+ch, y+height)):
            return None
        return {'panel': [x, y, width, height], 'canvas': [cx, cy, cw, ch]}

    def check_visible_panel(self, view, sheet):
        self.check(f'{sheet} is a mapped right-side panel',
                   self.pump(3, lambda: self.side_panel(sheet)), required=True,
                   geometry=self.side_panel(sheet))
        self.embedding(view, True)

    def native_panels(self, view, device):
        ui = self.display.touch_ui
        if not ui.active:
            if self.args.right_panels_only:
                raise AssertionError('Window is too small for right panel acceptance')
            self.pending('native settings and character panels', 'Run at a large window size to exercise the right panels')
            return view

        def progress(candidate, sheet):
            self.check_visible_panel(candidate, sheet)
            first = None

            def advanced():
                nonlocal first
                diagnostics = candidate.diagnostics or {}
                if not (self.side_panel(sheet) and self.display.original_ascii is candidate
                        and diagnostics.get('visible')):
                    return False
                count = diagnostics['frames']
                if first is None:
                    first = count
                return count > first

            self.check(f'{sheet} leaves original frames running',
                       self.pump(3, advanced), required=True)

        self.click_button(device, ui.primary['settings'])
        progress(view, 'settings')
        self.capture('settings-panel')
        self.click_button(device, ui.buttons['dismiss'])
        self.check('settings panel closes', self.pump(2, lambda: ui.current_sheet() is None), required=True)
        self.click_button(device, ui.primary['characters'])
        progress(view, 'characters')
        initial = self.app.state.character
        for character in (*[c for c in self.args.characters if c != initial], initial):
            previous = view
            changed = character != self.app.state.character
            self.click_button(device, ui.buttons[character])
            self.check('character button selects with panel retained',
                       self.pump(2, lambda: self.app.state.character == character
                                 and ui.current_sheet() == 'characters' and ui.drawer.winfo_viewable()),
                       required=True, character=character)
            view = self.ready(new=changed)
            self.check('character selection uses the correct renderer lifetime',
                       (view is not previous and previous.shutdown_complete) if changed else view is previous,
                       character=character)
            progress(view, 'characters')
            device = Input(view._x)
        self.capture('characters-panel')
        self.click_button(device, ui.buttons['dismiss'])
        self.check('character panel closes', self.pump(2, lambda: ui.current_sheet() is None), required=True)
        return view

    def motion_samples(self, view, browser, action, baseline, *, keep_panel):
        start, end = ORIGINAL_MOTION_RANGES[action]
        character = self.app.state.character
        samples = []
        last_draws = baseline
        reset_frame = None
        accepted_id = None
        deadline = time.monotonic() + 6
        while time.monotonic() < deadline:
            self.pump(.04)
            if keep_panel:
                self.check_motion_panel(view)
            snapshot = view._snapshot
            if (self.display.original_ascii is not view or not view._visible or not snapshot.get('active')
                    or snapshot.get('character') != character or snapshot.get('presentation') != 'companion'
                    or snapshot.get('action') != action or snapshot.get('actionId') is None):
                continue
            accepted_id = snapshot['actionId']
            report = browser.sample()
            frame, draws = report['sourceFrame'], report['sourceDraws']
            if (report['character'] != character or report['presentation'] != 'companion'
                    or report.get('animation') is not True or not report['visible'] or draws <= last_draws):
                continue
            last_draws = draws
            if start <= frame <= end:
                samples.append(frame)
            elif samples and 0 <= frame < start:
                reset_frame = frame
                break
        # Require newly drawn, increasing source frames in the selected track,
        # as well as the discontinuity back to the start of the idle loop.
        progressed = len(samples) >= 2 and all(a < b for a, b in zip(samples, samples[1:]))
        return accepted_id, samples, reset_frame, progressed and reset_frame is not None

    def check_motion_panel(self, view):
        child = self.child(view)
        if (self.side_panel('reactions') is None or self.display.original_ascii is not view
                or not child or child['map_state'] != 2 or child['parent'] != self.display.canvas.winfo_id()):
            self.check('reaction panel and renderer stay visible during favorite playback', False, required=True)

    def check_original_favorites(self, view):
        character = self.app.state.character
        if not self.original_favorites:
            self.pending(f'original favorites {character}', 'Checkpoint predates original JS favorite actions')
            return
        self.check('original motion list exposes blink, hop and turn',
                   self.app.available_motions() == list(ORIGINAL_MOTION_RANGES), required=True, character=character)
        address = self.owned_address(view)
        device = Input(view._x)
        ui = self.display.touch_ui
        native = bool(ui.active and ui.primary['reactions'].winfo_viewable())
        try:
            if native:
                self.click_button(device, ui.primary['reactions'])
                self.check_visible_panel(view, 'reactions')
                self.check('original reaction panel offers authored favorites only',
                           'favorite_select' in ui.buttons and 'favorite_play' in ui.buttons
                           and 'emotion_demo' not in ui.buttons, required=True)
            with attach(self.views[view]['profile'], address.geturl()) as browser:
                for action in ORIGINAL_MOTION_RANGES:
                    self.app.event('cancel')
                    self.pump(.2)
                    if native:
                        for _ in range(len(ORIGINAL_MOTION_RANGES)):
                            if self.app.settings.values['ascii_favorites'].get(character) == action:
                                break
                            self.click_button(device, ui.buttons['favorite_select'])
                            self.pump(.12)
                            self.check_motion_panel(view)
                        self.check('native selection saves the selected original favorite',
                                   self.app.settings.values['ascii_favorites'].get(character) == action,
                                   required=True, character=character, action=action)
                        baseline = browser.sample()['sourceDraws']
                        self.click_button(device, ui.buttons['favorite_play'])
                    else:
                        # Compact UI has no reaction drawer. Use a saved private
                        # setting and send the real app keyboard input instead.
                        settings = self.app.settings
                        settings.update(ascii_favorites={**settings.values['ascii_favorites'], character: action})
                        baseline = browser.sample()['sourceDraws']
                        x, y, w, h = self.capture_support.box(self.display.canvas)
                        device.click(x + w//2, y + h//2)
                        device.key('f')
                    ident, frames, returned, proof = self.motion_samples(
                        view, browser, action, baseline, keep_panel=native)
                    self.check('product favorite drives the original JS track and returns to idle',
                               proof, character=character, action=action,
                               input='XTest reaction buttons' if native else 'XTest f with saved favorite',
                               reaction_panel_retained=native,
                               action_id_observed=ident is not None, rendered_source_frames=frames,
                               first_returned_source_frame=returned)
                    self.embedding(self.ready(), True)
        except EvidenceError as error:
            self.pending(f'original favorites {character}', str(error))
        finally:
            if native and ui.current_sheet() == 'reactions':
                self.click_button(device, ui.buttons['dismiss'])
                self.check('reaction panel closes after sequential playback',
                           self.pump(2, lambda: ui.current_sheet() is None and not ui.drawer.winfo_viewable()),
                           required=True)

    def focus(self, widget):
        widget.focus_force()
        def focused():
            try:
                return widget.focus_displayof() is widget
            except KeyError:
                return False
        self.check('native Tk child owns keyboard focus', self.pump(2, focused))

    def chat(self, view, device):
        device.key('Return')
        self.check('browser Enter opens actual chat', self.pump(3, lambda: self.display.chat_dialog is not None), required=True)
        dialog = self.display.chat_dialog
        self.pump(.3)
        self.embedding(view, True)
        x, y, width, height = self.capture_support.box(dialog.input)
        device.click(x + width//2, y + height//2)
        self.pump(.15)
        self.focus(dialog.input)
        dialog.input.insert('1.0', '한글 테스트 ')
        dialog.input.mark_set('insert', 'end-1c')
        for key in ('m', 'f', 'c'):
            device.key(key)
        self.pump(.25)
        text = dialog.input.get('1.0', 'end-1c')
        self.check('text keystrokes remain in chat input', text == '한글 테스트 mfc'
                   and not self.app.menu and not self.app.clean_until, text=text,
                   settings_open=bool(self.app.menu), cleaning=bool(self.app.clean_until))
        self.capture('chat', focus=dialog.input)
        if self.args.local_config:
            dialog.input.delete('1.0', 'end')
            dialog.input.insert('1.0', '안녕! 짧게 인사해 줘.')
            start = time.monotonic()
            dialog.send_button.invoke()
            self.check('local prompt starts while chat owns focus', self.app.chat_status == 'thinking')
            self.embedding(view, True)
            self.check('synthetic local response completed', self.pump(95, lambda: self.app.chat_status == 'ready'),
                       elapsed_s=round(time.monotonic() - start, 3))
            dialog.input.insert('1.0', '이번 요청은 바로 취소할 거야.')
            before = self.app.memories[self.app.state.character].snapshot()
            dialog.send_button.invoke()
            dialog.cancel()
            self.check('cancel drains local request without committing memory',
                       self.pump(4, lambda: not self.app.thread or not self.app.thread.is_alive())
                       and self.app.memories[self.app.state.character].snapshot() == before)
        dialog.close()
        self.check('same reference remains after chat', self.ready() is view)

    def visible_dialogue(self, view):
        if not self.args.local_config:
            self.pending('local model overlap and cancellation', '--local-config not supplied')
            return
        self.app.event('cancel')
        start = time.monotonic()
        self.resource_phase('visible-local-dialogue', view)
        self.check('local request submitted with visible original',
                   self.app.submit_text('안녕! 짧게 인사해 줘.'), required=True)
        before = (view.diagnostics or {}).get('frames', 0)
        frames_seen = []
        while self.app.chat_status == 'thinking' and time.monotonic() - start < 95:
            self.pump(.1)
            data = view.diagnostics or {}
            if self.app.chat_status == 'thinking' and data.get('visible') is True and data.get('frames', 0) > before:
                frames_seen.append(data['frames'])
        self.resource_phase('functional')
        self.check('local request completed with original still embedded', self.app.chat_status == 'ready'
                   and self.display.original_ascii is view, elapsed_s=round(time.monotonic()-start, 3))
        self.embedding(view, True)
        if frames_seen:
            self.check('original completed visible draws during local generation', True,
                       first=frames_seen[0], last=frames_seen[-1])
        else:
            self.pending('draws during local generation', 'No fresh bounded browser diagnostic during the request')

    def dialogs(self, view, device):
        epoch = view._snapshot['inputEpoch']
        self.display.open_ai_settings()
        self.pump(.4)
        dialog = self.display.ai_settings_dialog
        self.embedding(view, False)
        self.check('old epoch input is rejected while AI settings hides the renderer',
                   self.stale(view, epoch) == 409, required=True)
        self.focus(dialog.model)
        self.capture('ai-settings', dialog.window, dialog.model)
        dialog.close()
        self.check('same reference resumes after AI settings', self.ready() is view)
        character = self.app.state.character
        self.check('old epoch cannot select another character after modal closes',
                   self.stale(view, epoch) == 409 and self.app.state.character == character)

        import tkinter as tk
        window = tk.Toplevel(self.root)
        window.title('Acceptance modal')
        window.transient(self.root)
        entry = tk.Entry(window)
        entry.pack(padx=12, pady=12)
        self.pump(.15)
        window.grab_set()
        self.focus(entry)
        self.pump(.3)
        self.embedding(view, False)
        window.destroy()
        self.check('same reference resumes after another modal', self.ready() is view)

    def invalid_assets(self):
        from pocket_pi.original_ascii import ZIP_LIMIT, ZIP_NAME, install

        # Build a fresh verified fixture, avoiding symlinks into the real assets.
        private = self.scratch / 'missing-private-assets'
        with (self.args.original_ascii_assets / ZIP_NAME).open('rb') as archive:
            install(private, archive.read(ZIP_LIMIT + 1))
        target = private / self.args.characters[0] / 'index.html'
        if not target.is_file():
            raise AssertionError('Prepared source lacks the original HTML')
        target.unlink()
        self.mode('2d')
        self.choose(self.args.characters[0])
        self.display.original_ascii_assets = private
        self.mode('ascii')
        self.check('missing private source reports fallback',
                   self.pump(14, self.reference_has_failed)
                   and self.app.state.character == self.args.characters[0]
                   and bool(self.display.visual_notice), required=True)
        self.capture('missing-source-fallback')
        if len(self.args.characters) > 1:
            other = self.args.characters[1]
            self.choose(other)
            healthy = self.ready(new=True)
            self.check_served_source(healthy, other)
            self.check('missing source affects only its own character', not self.reference_has_failed())
        self.mode('2d')
        self.choose(self.args.characters[0])
        self.display.original_ascii_assets = self.args.original_ascii_assets
        self.mode('ascii')
        self.ready(new=True)

    def migrations(self):
        from pocket_pi.chat_provider import DEFAULT_OPENAI_MODEL
        from pocket_pi.hdmi_ui import NAMES
        from pocket_pi.state import CHARACTERS

        if set(self.args.characters) != set(REFERENCES):
            self.pending('three-character roster and legacy preference migration', 'Run with all three --characters at final acceptance')
            return
        self.check('product and HDMI roster contain exactly the three originals',
                   set(CHARACTERS) == set(NAMES) == set(REFERENCES), required=True)
        # Private provider selection, without a key or any external request.
        self.store.save('openai', DEFAULT_OPENAI_MODEL)
        provider_path = self.store.directory / 'provider.json'
        before = provider_path.read_bytes()
        controls = {'visual_mode': 'ascii', 'volume': 37, 'animation': False, 'sleep_seconds': 60}
        maps = {'favorites': {c: 'idle' for c in REFERENCES},
                'ascii_favorites': {c: 'blink' for c in REFERENCES},
                'three_d_favorites': {c: 'wave' for c in REFERENCES}}
        for removed in LEGACY_REMOVED:
            path = self.scratch / ('legacy-' + removed + '.json')
            path.write_text(json.dumps({**controls, 'character': removed,
                                        **{key: {**values, **dict.fromkeys(LEGACY_REMOVED, 'wave')}
                                           for key, values in maps.items()}}), encoding='utf-8')
            for restart in (False, True):
                self.create(settings_path=path)
                values = self.app.settings.values
                self.check('legacy setting restores supported selection and preferences',
                           self.app.state.character == 'chiikawa'
                           and all(values.get(k) == v for k, v in {**controls, **maps}.items())
                           and self.app.chat_provider == 'openai' and provider_path.read_bytes() == before,
                           legacy_character=removed, restart=restart)
                if not restart:
                    # Save a normal supported setting to exercise the atomic write.
                    self.app.settings.update(volume=controls['volume'])
                self.display.close()
                self.pump(10, self.display.browser_slot_available)

    def loading_exit(self, close):
        from pocket_pi.reference_view import ReferenceView
        self.mode('2d')
        self.pump(12, self.display.browser_slot_available)
        if self.original_favorites:
            self.check('2D produced a raster before testing the pending original', self.pump(3, lambda:
                       bool(self.display.canvas.itemcget(self.display.image_id, 'image'))), required=True)
        entered, allow = threading.Event(), threading.Event()
        original = ReferenceView._load_routes

        def hold(view):
            entered.set()
            if not allow.wait(8):
                raise RuntimeError('Acceptance load gate expired')
            return original(view)

        with patch.object(ReferenceView, '_load_routes', hold):
            self.mode('ascii')
            try:
                self.check('real launch worker reached private asset loading', self.pump(4, entered.is_set), required=True)
                view = self.display.original_ascii
                self.check('pending original view is not visible', not view.ready and not view._visible)
                if self.original_favorites:
                    from pocket_pi.display import REFERENCE_LOADING
                    previous_image = self.display.canvas.itemcget(self.display.image_id, 'image')
                    self.check('pending original has a neutral stage and a loading notice',
                               not previous_image and self.display.photo is None
                               and self.display.visual_notice == REFERENCE_LOADING)
                    self.capture('pending-original-' + ('exit' if close else 'switch'))
                if close:
                    self.display.close()
                else:
                    self.mode('2d')
                    self.pump(.15)
            finally:
                allow.set()
            self.check('blocked launch cancels and disposes', self.pump(10, lambda: view.shutdown_complete)
                       and not view._visible and view._process is None, required=True)
        if not close:
            self.mode('ascii')
            self.ready(new=True)

    def rapid_switches(self):
        from pocket_pi.reference_view import ReferenceView

        characters = self.args.characters
        pairs = zip(characters, (*characters[1:], characters[0])) if len(characters) > 1 else [
            (characters[0], next(c for c in REFERENCES if c != characters[0]))]
        original = ReferenceView._load_routes
        for first, middle in pairs:
            self.choose(first)
            initial = self.ready()
            entered, proceed = threading.Event(), threading.Event()

            def gate(view):
                if getattr(view, 'character', None) == middle:
                    entered.set()
                    if not proceed.wait(8):
                        raise RuntimeError('Rapid-switch load gate expired')
                return original(view)

            with patch.object(ReferenceView, '_load_routes', gate):
                self.choose(middle)
                try:
                    if middle in characters:
                        self.check('middle character begins loading before returning to first',
                                   self.pump(5, entered.is_set), required=True, sequence=[first, middle, first])
                        intermediate = self.display.original_ascii
                        self.check('middle view has not published a frame', not intermediate.ready and not intermediate._visible)
                    else:
                        self.check('single-character checkpoint retired its selected renderer',
                                   self.pump(6, lambda: self.display.original_ascii is not initial))
                        intermediate = self.display.original_ascii
                    self.choose(first)
                    self.pump(.14)
                finally:
                    proceed.set()
                current = self.ready(new=True)
            self.check('rapid A→B→A retires earlier view generations', current is not initial and initial.shutdown_complete
                       and (intermediate is None or (current is not intermediate and intermediate.shutdown_complete)),
                       sequence=[first, middle, first])
            self.check('previous generation no longer accepts late status or input',
                       tcp_closed(self.views[initial]['port']))
            self.check('new generation rejects status from the prior live view',
                       self.post_browser(current, 'status', {'status': 'error', 'generation': initial.generation}) == 409
                       and current.error is None)
            self.check_served_source(current, first)

    def check_retired(self, view, **details):
        resources = self.views[view]
        process, port, profile = (resources.get(k) for k in ('process', 'port', 'profile'))
        users = proc_profile_users(profile) if profile is not None else []
        self.check('owned Chromium, server and profile cleaned', view.shutdown_complete and
                   (process is None or process.poll() is not None) and (port is None or tcp_closed(port))
                   and (profile is None or not Path(profile).exists()) and not users,
                   browser_pid=process.pid if process else None, residual_profile_pids=users, **details)

    def healthy_restarts(self):
        for cycle in range(1, self.args.restarts + 1):
            view = self.ready()
            self.display.close()
            self.pump(12, lambda: view.shutdown_complete)
            self.check_retired(view, restart_cycle=cycle)
            self.create()
            self.mode('ascii')
            self.ready(new=True)

    def cleanup(self):
        if self.display:
            self.remember()
            self.display.close()
        deadline = time.monotonic() + 12
        while any(not v.shutdown_complete for v in self.views) and time.monotonic() < deadline:
            time.sleep(.05)
        for view in self.views:
            self.check_retired(view)

    def run(self):
        self.create()
        with self.observe_x11(), self.browser_inspection():
            self.mode('ascii')
            for character in self.args.characters:
                self.choose(character)
                view = self.ready(new=True)
                self.check_served_source(view, character)
                self.capture('original-' + character)
                self.check_original_favorites(view)
            if self.args.right_panels_only:
                view = self.native_panels(view, Input(view._x))
                self.dialogs(view, Input(view._x))
                return
            self.rapid_switches()
            a = self.args.characters[0]
            self.choose(a)
            view = self.ready()
            self.video()

            input_device = Input(view._x)
            canvas = self.display.canvas
            cx, cy, w, h = canvas.winfo_rootx(), canvas.winfo_rooty(), canvas.winfo_width(), canvas.winfo_height()
            with patch.object(self.app, 'event', wraps=self.app.event) as seen:
                input_device.click(cx + w//2, cy + h//2)
                self.check('XTest center click reaches product pointer queue', self.pump(3, lambda: any(
                    call.args[0] == 'pointer_up' for call in seen.call_args_list)))
                seen.reset_mock()
                if w > h * 1080 / 1152 + 12:
                    input_device.click(cx + 2, cy + h//2)
                    self.pump(.45)
                    self.check('letterbox margin does not dispatch a character pointer', not any(
                        call.args[0].startswith('pointer_') for call in seen.call_args_list))
                else:
                    self.pending('letterbox margin', 'No measurable horizontal letterbox at this viewport')
                input_device.click(cx + w//2, cy + h//2)
                self.pump(.3)

            windowed_bounds = self.capture_support.box(self.root)
            input_device.key('F11')
            self.check('browser F11 reaches product fullscreen', self.pump(3, lambda: bool(self.root.attributes('-fullscreen'))))
            self.ready()
            self.capture('fullscreen')
            input_device.click(self.display.canvas.winfo_rootx()+self.display.canvas.winfo_width()//2,
                               self.display.canvas.winfo_rooty()+self.display.canvas.winfo_height()//2)
            self.pump(.25)
            input_device.key('Escape')
            self.check('browser Escape returns to windowed', self.pump(3, lambda: not self.root.attributes('-fullscreen')))
            self.restore_windowed_size(windowed_bounds)
            self.ready()

            self.chat(view, input_device)
            self.visible_dialogue(view)
            self.dialogs(view, input_device)
            view = self.native_panels(view, input_device)
            wrong = '0' * 32 if view.generation != '0' * 32 else '1' * 32
            self.check('live host refuses status for a different generation',
                       self.post_browser(view, 'status', {'status': 'error', 'generation': wrong}) in (409, 410)
                       and view.error is None)

            self.app.settings.update(animation=False)
            self.check('animation-off diagnostic acknowledgement', self.pump(4, lambda:
                       (view.diagnostics or {}).get('animation') is False))
            self.static_capture(view)
            self.pending('full original/embedded frame pixel parity and hidden render counters',
                         'Requires publisher export comparison and a browser-side counter; X11 unmapping is verified separately')
            self.app.settings.update(animation=True)
            self.ready()
            self.mode('2d')
            self.check('2D clears the original browser', self.pump(8, lambda: view.shutdown_complete), required=True)
            self.capture('2d')
            if self.args.three_d_assets:
                self.mode('3d')
                three = self.ready('three_d')
                self.capture('3d')
                self.mode('ascii')
                self.ready(new=True)
                self.check('3D-to-ASCII closes the previous process', three.shutdown_complete)
            else:
                self.pending('3D mode', '--three-d-assets not supplied')
                self.mode('ascii')
                self.ready(new=True)

            doomed = self.display.original_ascii
            process = self.views[doomed]['process']
            process.kill()
            self.check('owned browser SIGKILL shows reason and retains selected character',
                       self.pump(12, self.reference_has_failed) and bool(self.display.visual_notice)
                       and self.app.state.character == a, required=True)
            self.capture('browser-crash-fallback')
            self.mode('2d')
            self.mode('ascii')
            self.ready(new=True)
            self.invalid_assets()
            self.loading_exit(close=False)
            self.healthy_restarts()
            self.measure_idle()
            self.loading_exit(close=True)
            self.migrations()


def main(argv=None):
    args = parser().parse_args(argv)
    if len(set(args.characters)) != len(args.characters):
        parser().error('--characters must not contain duplicates')
    if args.measure_seconds and args.measure_seconds < 3:
        parser().error('--measure-seconds must be 0 or at least 3')
    if args.compare and not args.measure_seconds:
        parser().error('--compare requires --measure-seconds')
    if args.llm_pid and not (args.measure_seconds and args.local_config):
        parser().error('--llm-pid requires --local-config and --measure-seconds')
    if args.right_panels_only and (args.video or args.measure_seconds or args.local_config):
        parser().error('--right-panels-only cannot be combined with --video, --measure-seconds or --local-config')
    args.output.mkdir(parents=True, exist_ok=False, mode=0o700)
    result = {'status': 'failed', 'date_utc': datetime.now(timezone.utc).isoformat(), 'checks': [],
              'captures': [], 'frames': [], 'characters': args.characters, 'measurements': [],
              'harness_sha256': digest(Path(__file__).read_bytes()),
              'scope': 'right-panels' if args.right_panels_only else 'full',
              'input': 'XTest keyboard and mouse plus programmatic Korean input',
              'unverified': ['physical touchscreen and Korean IME composition', 'microphone, TTS and sensors',
                             'performance under sustained load and visible scanout cadence']}
    session = None
    try:
        root = args.source_root.resolve(strict=True)
        sys.path[:0] = [str(root / 'software'), str(root / 'software/scripts')]
        import capture_stage_session
        from pocket_pi.original_ascii import ZIP_NAME, verify
        result.update(capture_stage_session.source_identity(root))
        verified = verify(args.original_ascii_assets)
        result['original_sha256'] = {name: digest(data) for name, data in sorted(verified.items())}
        with (args.original_ascii_assets / ZIP_NAME).open('rb') as source:
            result['archive_sha256'] = hashlib.file_digest(source, 'sha256').hexdigest()
        for character in args.characters:
            if f'{character}/index.html' not in verified:
                raise ValueError(f'Requested original missing from verified bundle: {character}')
        if sys.platform != 'linux' or not os.environ.get('DISPLAY'):
            result['blocked'] = 'Linux X11/XWayland desktop session required'
        else:
            result['measurement_protocol'] = 'reference-idle-tk-install-and-browser-completion-v1'
            try:
                device = Path('/proc/device-tree/model').read_bytes().rstrip(b'\0').decode()
            except (OSError, UnicodeError):
                device = None
            result['measurement_environment'] = {
                'os': platform.system(), 'kernel': platform.release(), 'machine': platform.machine(),
                'device_model': device, 'desktop_session_type': os.environ.get('XDG_SESSION_TYPE'),
            }
            with tempfile.TemporaryDirectory(prefix='pocket-pi-reference-acceptance-') as folder:
                session = Acceptance(args, result, Path(folder), capture_stage_session)
                with session.sampling():
                    try:
                        session.run()
                    finally:
                        session.cleanup()
            result['status'] = 'failed' if any(item['status'] == 'failed' for item in result['checks']) else 'passed'
            if args.compare:
                with args.compare.open('rb') as previous:
                    baseline = previous.read(16 * 1024 * 1024 + 1)
                if len(baseline) > 16 * 1024 * 1024:
                    raise ValueError('Comparison result exceeds 16 MiB')
                result['comparison'] = compare_measurements(result, json.loads(baseline))
    except Exception as exc:
        # Paths or a tokenized Chromium URL in a nested exception are private.
        result['error'] = str(exc)[:180] if isinstance(exc, AssertionError) else type(exc).__name__
    finally:
        originals, coverage = reference_capture_coverage(result['captures'], args.characters, video=args.video)
        if args.right_panels_only:
            panels = {'settings-panel.png', 'characters-panel.png'}
            captured = {entry['file'] for entry in result['captures']}
            missing = sorted(set(originals['missing']) | (panels - captured))
            coverage = {'status': 'unverified' if missing else 'verified',
                        'verified': sorted(set(originals['verified']) | (panels & captured)),
                        'missing': missing}
        result['original_composition'] = originals
        result['reference_capture_coverage'] = coverage
        if result['status'] == 'passed' and not args.no_capture and coverage['missing']:
            result['status'] = 'incomplete'
        if session and session.original_favorites:
            expected_motions = {(c, a) for c in args.characters for a in ORIGINAL_MOTION_RANGES}
            done = {(row['character'], row['action']) for row in result['checks']
                    if row['name'] == 'product favorite drives the original JS track and returns to idle'
                    and row['status'] == 'passed'}
            result['original_motion_proof'] = {'status': 'verified' if expected_motions <= done else 'unverified',
                                               'verified': sorted(done), 'missing': sorted(expected_motions - done)}
            if expected_motions - done and result['status'] == 'passed':
                result['status'] = 'incomplete'
        (args.output / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({key: result[key] for key in ('status', 'blocked', 'error') if key in result}, ensure_ascii=False))
    return int(result['status'] != 'passed')


if __name__ == '__main__':
    raise SystemExit(main())
