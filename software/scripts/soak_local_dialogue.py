#!/usr/bin/env python3
"""Run synthetic dialogue cycles against the real Tk UI with temporary state."""
import argparse
from contextlib import contextmanager
import http.server
import json
import math
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from weakref import WeakMethod, ref

from run_local_chat import ENDPOINT, HOST, PORT, ready, require_free_port, stop

SOFTWARE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOFTWARE))
from pocket_pi.app import App
from pocket_pi.chat_provider import ChatProviderStore
from pocket_pi.display import TkDisplay
from pocket_pi.hdmi_ui import TouchUI
from pocket_pi.render import Renderer
from pocket_pi.settings import Settings
from pocket_pi.state import CHARACTERS

MODES = ('2d', 'ascii', '3d')
PROFILES = {'smoke': None, '30m': 1800, '2h': 7200}
TERMINAL_CHAT = frozenset(('ready', 'error', 'cancelled'))
QUESTIONS = (
    '오늘 같이 할 수 있는 작은 일 하나를 한국어 한 문장으로 말해 줘.',
    '가벼운 놀이 하나를 말해 줘.',
    '조금 지친 친구에게 한국어 한 문장으로 응원해 줘.',
)


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def source_revision(path, explicit=None):
    try:
        archived = path.read_text(encoding='ascii').strip().lower()
    except FileNotFoundError:
        archived = None
    explicit = explicit.lower() if explicit is not None else None
    for value in (archived, explicit):
        if value is not None and not re.fullmatch(r'[0-9a-f]{40}', value):
            raise ValueError('Source commit must be a 40-digit Git SHA')
    if archived and explicit and archived != explicit:
        raise ValueError('--source-commit differs from SOURCE_COMMIT')
    return explicit or archived


def write_row(output, row):
    output.write(json.dumps(row, ensure_ascii=False) + '\n')
    output.flush()


@contextmanager
def backend(args, personas):
    if not args.mock:
        require_free_port()
        command = [str(args.server.resolve()), '-m', str(args.model.resolve()),
                   '--host', HOST, '--port', str(PORT), '--alias', 'local',
                   '-ngl', '0', '-t', '3', '-tb', '3', '-c', '2048', '-np', '1', '--jinja',
                   '--chat-template-kwargs', '{"enable_thinking":false}', '--no-webui']
        environment = {name: os.environ[name] for name in (
            'PATH', 'LANG', 'LC_ALL', 'LC_CTYPE', 'LD_LIBRARY_PATH', 'DYLD_LIBRARY_PATH',
        ) if name in os.environ}
        environment.update(HF_HUB_OFFLINE='1', HF_HUB_DISABLE_TELEMETRY='1')
        process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL, shell=False, env=environment)
        try:
            ready(process)
            yield ENDPOINT, process
        finally:
            stop(process)
        return

    stopping = threading.Event()

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_POST(self):
            if self.path != '/v1/chat/completions':
                self.send_error(404)
                return
            length = int(self.headers.get('Content-Length', 0))
            if not 0 < length <= 65536:
                self.send_error(400)
                return
            request = json.loads(self.rfile.read(length))
            usagi = request['messages'][0]['content'] == personas['usagi']['system_prompt']
            reply = '야하! (가볍게 기지개를 켜 보자!)' if usagi else '가볍게 기지개를 켜 봐요!'
            if stopping.wait(.5):
                return
            body = json.dumps({'choices': [{'finish_reason': 'stop', 'message': {'content': reply}}]}).encode()
            try:
                self.send_response(200)
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass  # The cancellation exercise deliberately closes the client.

    with http.server.ThreadingHTTPServer((HOST, 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, kwargs={'poll_interval': .05})
        thread.start()
        try:
            yield f'http://{HOST}:{server.server_port}/v1/chat/completions', None
        finally:
            stopping.set()
            server.shutdown()
            thread.join()


def proc_snapshot(proc=Path('/proc')):
    """Linux CPU counters, start times and resident pages, grouped by parent PID."""
    procs = {}
    try:
        cpu = (proc / 'stat').read_text().splitlines()[0].split()
        counters = list(map(int, cpu[1:9]))
        if cpu[0] != 'cpu' or len(counters) != 8:
            return None, {}
        for path in proc.iterdir():
            if not path.name.isdecimal():
                continue
            try:
                fields = (path / 'stat').read_text().rsplit(')', 1)[1].split()
                procs[int(path.name)] = (int(fields[1]), int(fields[19]),
                                         int(fields[11]) + int(fields[12]), int(fields[21]))
            except (OSError, ValueError, IndexError):
                continue  # A process can exit during the scan.
        return (sum(counters), counters[3] + counters[4]), procs
    except (OSError, ValueError, IndexError):
        return None, {}


def process_usage(current, previous, pid, seconds, *, children=False):
    if pid not in current:
        return None
    pids = {pid}
    if children:
        while True:
            new = {p for p, record in current.items() if record[0] in pids} - pids
            if not new:
                break
            pids.update(new)
    unchanged = {p for p in pids if p in previous and previous[p][1] == current[p][1]}
    cpu = None
    if seconds > 0 and pid in unchanged:
        ticks = sum(current[p][2] - previous[p][2] for p in unchanged)
        cpu = 100 * ticks / os.sysconf('SC_CLK_TCK') / seconds
    return {'cpu_percent': cpu, 'rss_kib': sum(current[p][3] for p in pids) * os.sysconf('SC_PAGE_SIZE') // 1024,
            'processes': len(pids), 'cpu_processes_compared': len(unchanged)}


def temperature_celsius():
    try:
        return int(Path('/sys/class/thermal/thermal_zone0/temp').read_text()) / 1000
    except (OSError, ValueError):
        return None


def throttle_flags(command):
    if not command:
        return None
    try:
        result = subprocess.run([command, 'get_throttled'], timeout=1, check=True,
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, text=True)
        label, flags = result.stdout.strip().split('=', 1)
        return hex(int(flags, 16)) if label == 'throttled' else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def sample_resources(trial, model, period, output, done):
    previous_phase, previous_cpu, previous_procs, previous_at = None, None, {}, time.monotonic()
    vcgencmd = shutil.which('vcgencmd')
    with output.open('x', encoding='utf-8') as stream:
        while not done.is_set():
            at = time.monotonic()
            phase, browser_pid = trial.resource_context
            cpu, procs = proc_snapshot()
            elapsed = at - previous_at
            host_cpu = None
            if cpu is not None and previous_cpu is not None and cpu[0] > previous_cpu[0]:
                host_cpu = 100 * (1 - (cpu[1] - previous_cpu[1]) / (cpu[0] - previous_cpu[0]))
            write_row(stream, {
                'at_s': at - trial.start, 'window_s': elapsed if previous_phase is not None else None,
                'phase': phase, 'same_phase_as_previous': phase == previous_phase,
                'host_cpu_percent': host_cpu,
                'app': process_usage(procs, previous_procs, os.getpid(), elapsed),
                'llm': process_usage(procs, previous_procs, model.pid if model else None, elapsed),
                'chromium_tree': process_usage(procs, previous_procs, browser_pid, elapsed, children=True),
                'thermal_zone0_celsius': temperature_celsius(), 'throttled': throttle_flags(vcgencmd),
            })
            previous_phase, previous_cpu, previous_procs, previous_at = phase, cpu, procs, at
            done.wait(max(0, period - (time.monotonic() - at)))


def interval_stats(values):
    if not values:
        return None
    ordered = sorted(values)
    return {'count': len(ordered), 'p50_ms': ordered[math.ceil(len(ordered) * .50) - 1],
            'p95_ms': ordered[math.ceil(len(ordered) * .95) - 1], 'max_ms': ordered[-1]}


class Frames:
    def __init__(self, started):
        self.started = started
        self.tk_previous = self.web_previous = None
        self.tk_intervals = []
        self.web_windows = []

    def tk_frame(self, at):
        if self.tk_previous is not None:
            self.tk_intervals.append(1000 * (at - self.tk_previous))
        self.tk_previous = at

    def browser(self, view, at):
        diag = view.diagnostics if view is not None and view.ready else None
        if not diag or not diag.get('visible'):
            self.web_previous = None
            return
        count = diag['frames']
        stamp = getattr(view, '_diagnostics_at', None) or at
        if stamp < self.started:
            return
        if self.web_previous is not None:
            prior_stamp, prior_count = self.web_previous
            if count == prior_count:
                return
            if count > prior_count and stamp > prior_stamp:
                window = {'frames': count - prior_count, 'window_ms': 1000 * (stamp - prior_stamp)}
                if diag.get('frameTiming'):
                    window['completion_gap_ms'] = dict(diag['frameTiming'])
                self.web_windows.append(window)
        self.web_previous = stamp, count

    def report(self):
        frames = sum(row['frames'] for row in self.web_windows)
        average = sum(row['window_ms'] for row in self.web_windows) / frames if frames else None
        return {'tk_image_install_interval': interval_stats(self.tk_intervals),
                'web_report_windows': self.web_windows, 'web_mean_ms_per_render': average,
                'web_individual_render_intervals': None}


def terminal_visible(app, dialog, output):
    """Recognize the terminal state rendered by ChatDialog.poll."""
    if dialog.closed or str(dialog.send_button.cget('state')) == 'disabled':
        return False
    if app.chat_status == 'ready':
        return bool(app.chat_reply) and app.chat_prompt in output and output.endswith(app.chat_reply)
    if app.chat_status == 'error':
        return output.endswith('요청 실패\n' + app.chat_error)
    if app.chat_status == 'cancelled':
        return output.endswith('요청을 취소했습니다.')
    return False


def observe_canvas_images(canvas, image_id, trial):
    """Measure actual image installs without creating a Tk ownership cycle."""
    configure = WeakMethod(canvas.itemconfigure)
    owner = ref(trial)

    def image_configure(tag, *args, **kwargs):
        result = configure()(tag, *args, **kwargs)
        current = owner()
        if current is not None and current.frames is not None and tag == image_id and 'image' in kwargs:
            current.frames.tk_frame(time.monotonic())
        return result

    canvas.itemconfigure = image_configure


def restart_probe(settings_path):
    """Build a fresh App and Tk root to inspect persisted state, without starting inference or browsers."""
    app = App(Settings(settings_path), {'voice': {'enabled': False}},
              load(SOFTWARE / 'pocket_pi/config/personas.json'), Renderer(),
              chat_store=ChatProviderStore(settings_path.parent / 'provider'))
    display = None
    try:
        display = TkDisplay(app, title='Pocket Pi synthetic restart verification')
        display.root.update_idletasks()
        print(json.dumps({'pid': os.getpid(), 'mode': app.settings.values['visual_mode'],
                          'character': app.state.character,
                          'memories_empty': all(not memory.snapshot() for memory in app.memories.values())}))
    finally:
        if display is not None:
            display.close()
        else:
            app.close()
    return 0


def verify_restart(settings_path, mode, character, prior_memory):
    result = subprocess.run([sys.executable, str(Path(__file__).resolve()), '--_restart-probe', str(settings_path)],
                            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=20)
    if result.returncode:
        raise RuntimeError('Fresh app restart verification failed: ' + result.stderr.strip()[-1200:])
    restored = json.loads(result.stdout)
    restored['prior_memory_present'] = prior_memory
    restored['passed'] = (restored['pid'] != os.getpid() and restored['mode'] == mode
                          and restored['character'] == character and restored['memories_empty'] and prior_memory)
    return restored


class ProfileEnded(Exception):
    pass


class Trial:
    def __init__(self, args, private, config, personas, output):
        self.args, self.config, self.personas, self.output = args, config, personas, output
        self.characters = tuple(character for character in self.personas if character in CHARACTERS)
        if not self.characters:
            raise ValueError('No configured personas in the product registry')
        self.settings_path = private / 'settings.json'
        Settings(self.settings_path).update(sleep_seconds=0)
        self.store = ChatProviderStore(private / 'provider')
        self.start = time.monotonic()
        duration = PROFILES[args.profile]
        self.deadline = self.start + duration if duration else float('inf')
        self.resource_context = ({'id': 0, 'mode': None, 'name': 'startup'}, None)
        self.phase_id = 0
        self.frames = None
        self.view = None
        self.browsers = []
        self.cycles = 0

    def log(self, event, **details):
        write_row(self.output, {'at_s': time.monotonic() - self.start, 'event': event, **details})

    def open(self):
        app = App(Settings(self.settings_path), self.config, self.personas,
                  Renderer(self.args.assets, ascii_cache=self.args.ascii_cache),
                  chat_store=self.store)
        try:
            self.view = TkDisplay(app, size=(1280, 800), title='Pocket Pi synthetic dialogue soak',
                                  fullscreen=True, three_d_assets=self.args.three_d_assets,
                                  original_ascii_assets=getattr(self.args, 'original_ascii_assets', None))
        except BaseException:
            app.close()
            raise
        view = self.view
        observe_canvas_images(view.canvas, view.image_id, self)
        view.root.update_idletasks()
        view.touch_ui = TouchUI(view)
        view.update()

    @property
    def app(self):
        return self.view.app

    def observe(self):
        view = self.view
        browser = view.three_d or view.original_ascii
        process = getattr(browser, '_process', None)
        if process is not None and process not in self.browsers:
            self.browsers.append(process)
        phase, pid = self.resource_context
        if (process.pid if process else None) != pid:
            self.resource_context = (phase, process.pid if process else None)
        if self.frames is not None:
            if self.app.settings.values.get('visual_mode') != phase['mode']:
                raise RuntimeError(view.visual_notice or 'Visual mode changed during a measured phase')
            if browser:
                self.frames.browser(browser, time.monotonic())

    def pump(self, seconds, until=None):
        """Pump real Tk callbacks with a bounded observer cadence."""
        until_time = time.monotonic() + seconds
        while True:
            if time.monotonic() >= self.deadline:
                raise ProfileEnded
            if self.view.error:
                raise self.view.error
            if self.view.closed:
                raise RuntimeError('Tk window closed during the trial')
            self.view.root.update()
            self.observe()
            if until and until():
                return True
            remaining = until_time - time.monotonic()
            if remaining <= 0:
                return until is None
            time.sleep(min(.01, remaining))

    @contextmanager
    def phase(self, name, mode):
        self.phase_id += 1
        phase = {'id': self.phase_id, 'name': name, 'mode': mode}
        self.resource_context = (phase, self.resource_context[1])
        started = time.monotonic()
        self.frames = Frames(started)
        try:
            yield
        finally:
            self.log('phase', phase=phase, elapsed_s=time.monotonic() - started, **self.frames.report())
            self.frames = None
            self.resource_context = ({'id': self.phase_id, 'name': 'transition', 'mode': mode},
                                     self.resource_context[1])

    def switch(self, mode, character):
        self.app.event('cancel')
        self.view.touch_ui.choose(character)
        for _ in MODES:
            if self.app.settings.values.get('visual_mode') == mode:
                break
            self.view.toggle_visual_mode()
        native_reference = self.view.reference_target()
        if mode == '3d' or native_reference:
            def visible():
                browser = self.view.original_ascii if native_reference else self.view.three_d
                diag = browser.diagnostics if browser is not None and browser.ready else None
                if self.app.settings.values.get('visual_mode') != mode:
                    raise RuntimeError(self.view.visual_notice or 'Browser fell back to another mode')
                return bool(diag and diag.get('character') == character and diag.get('visible'))
            if not self.pump(15, visible):
                raise RuntimeError('No visible browser render diagnostics for selected character')
        else:
            self.pump(.2)
        if self.app.settings.values.get('visual_mode') != mode or self.app.state.character != character:
            raise RuntimeError('Product mode or character differs from the requested selection')
        if mode == 'ascii' and not native_reference:
            cache = self.app.renderer.ascii_cache
            if cache is None or not cache.has_idle(character):
                raise RuntimeError('ASCII idle asset is unavailable for ' + character)
        self.log('selected', mode=mode, character=character, original_web=native_reference)

    def send(self, dialog, prompt, *, cancel=False):
        app = self.app
        row = {'mode': app.settings.values['visual_mode'], 'character': app.state.character,
               'prompt': prompt, 'cancel_requested': cancel, 'first_feedback_s': None,
               'reply_s': None, 'reply_widget_s': None, 'completion_s': None,
               'terminal_widget_s': None, 'first_token_s': None, 'passed': False}

        def worker_idle():
            return app.thread is None or not app.thread.is_alive()

        def can_send():
            if dialog.closed or not worker_idle() or str(dialog.send_button.cget('state')) == 'disabled':
                return False
            return app.chat_status == 'idle' or terminal_visible(
                app, dialog, dialog.output.get('1.0', 'end-1c'),
            )

        try:
            if not can_send() and not self.pump(3, can_send):
                row.update(status='submit_blocked', error='Native send control did not become ready')
                return False
            pre_history = app.memories[app.state.character].snapshot()
            pre_notice = dialog.notice.cget('text')
            previous_output = dialog.output.get('1.0', 'end-1c')
            generation = app.generation
            started = time.monotonic()
            dialog.input.delete('1.0', 'end')
            dialog.input.insert('1.0', prompt)
            dialog.send_button.invoke()
            if app.generation == generation:
                row.update(status='submit_rejected', error=app.chat_error or 'Native send control did not submit')
                return False
            if dialog.notice.cget('text') != pre_notice:
                row['first_feedback_s'] = time.monotonic() - started

            cancel_at = None

            def observe_request():
                nonlocal cancel_at
                now = time.monotonic()
                status = app.chat_status
                output = dialog.output.get('1.0', 'end-1c')
                if row['first_feedback_s'] is None and status == 'thinking' and (
                        dialog.notice.cget('text') != pre_notice or output != previous_output):
                    row['first_feedback_s'] = now - started
                if cancel and cancel_at is None and status == 'thinking' and now - started >= .15:
                    cancel_at = now
                    dialog.cancel()
                    row['cancel_command_s'] = now - started
                    return False
                if status == 'ready' and row['reply_s'] is None:
                    row['reply_s'] = now - started
                    row['reply'] = app.chat_reply
                if status not in TERMINAL_CHAT:
                    return False
                if cancel and cancel_at is None:
                    row['cancel_unavailable'] = 'request had already finished'
                if row['completion_s'] is None and worker_idle():
                    row['completion_s'] = now - started
                    if cancel_at is not None:
                        row['cancel_worker_and_terminal_s'] = now - cancel_at
                if row['terminal_widget_s'] is None and terminal_visible(app, dialog, output):
                    row['terminal_widget_s'] = now - started
                    if status == 'ready':
                        row['reply_widget_s'] = row['terminal_widget_s']
                    if status == 'cancelled' and cancel_at is not None:
                        row['cancel_feedback_s'] = now - cancel_at
                return row['completion_s'] is not None and row['terminal_widget_s'] is not None

            completed = self.pump(self.config['text_chat']['timeout'] + 3, observe_request)
            row['status'] = app.chat_status
            if app.chat_error:
                row['error'] = app.chat_error
            if not completed:
                row['wait_error'] = 'Request or terminal widget did not settle before the deadline'
            if cancel_at is not None:
                row['memory_preserved'] = app.memories[app.state.character].snapshot() == pre_history
                outcome = row['status'] == 'cancelled' and row['memory_preserved'] and not app.chat_reply
            else:
                outcome = not cancel and row['status'] == 'ready' and bool(app.chat_reply)
            row['passed'] = completed and outcome and row['first_feedback_s'] is not None
            return row['passed']
        except ProfileEnded:
            row['status'] = 'profile_deadline'
            raise
        finally:
            self.log('request', **row)

    def exercise(self, mode, character):
        self.switch(mode, character)
        with self.phase('idle', mode):
            self.pump(3 if self.args.profile == 'smoke' else 12)
        with self.phase('stage_llm', mode):
            # Measure the exposed stage while the normal app worker is generating.
            start = time.monotonic()
            if not self.app.submit_text('한국어로 짧게 인사해 줘.'):
                raise RuntimeError('Visible-stage local submission was rejected')
            complete = self.pump(self.config['text_chat']['timeout'] + 5,
                                 lambda: self.app.chat_status != 'thinking' and not self.app.thread.is_alive())
            self.log('visible_stage_request', character=character, mode=mode, status=self.app.chat_status,
                     elapsed_s=time.monotonic() - start, completed=complete)
            if not complete or self.app.chat_status != 'ready':
                self.failed_requests += 1
        self.view.open_chat()
        dialog = self.view.chat_dialog
        for index, prompt in enumerate(QUESTIONS):
            with self.phase(('llm', 'llm_cancel', 'llm_retry')[index], mode):
                if not self.send(dialog, prompt, cancel=index == 1):
                    self.failed_requests += 1
            if self.app.thread is not None and self.app.thread.is_alive():
                raise RuntimeError('Dialogue worker outlived its request deadline')
        dialog.close()

    def run(self):
        self.failed_requests = 0
        self.open()
        try:
            while True:
                for index, mode in enumerate(self.args.modes):
                    character = self.characters[(self.cycles + index) % len(self.characters)]
                    self.exercise(mode, character)
                self.cycles += 1
                self.log('cycle_completed', count=self.cycles)
                if self.args.profile == 'smoke':
                    break
        except ProfileEnded:
            self.log('profile_deadline_reached')
        return self.cycles > 0 and self.failed_requests == 0

    def close(self):
        view, self.view = self.view, None
        try:
            if view is not None:
                view.close()
        finally:
            for process in self.browsers:
                process.wait(timeout=5)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) == 2 and argv[0] == '--_restart-probe':
        return restart_probe(Path(argv[1]))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', choices=PROFILES, required=True)
    parser.add_argument('--output', type=Path, required=True, help='New output directory')
    parser.add_argument('--source-commit', help='40-digit SHA when SOURCE_COMMIT is absent')
    parser.add_argument('--modes', choices=MODES, nargs='+', default=MODES)
    parser.add_argument('--mock', action='store_true', help='Use a local synthetic HTTP fixture for the short smoke')
    parser.add_argument('--verify-restart', action='store_true',
                        help='Verify preferences and volatile memory in a fresh process after the measured run')
    for flag in ('assets', 'ascii-cache', 'three-d-assets', 'original-ascii-assets', 'server', 'model'):
        parser.add_argument('--' + flag, type=Path)
    args = parser.parse_args(argv)
    if args.mock and (args.profile != 'smoke' or args.server or args.model):
        parser.error('--mock requires smoke and no model or server arguments')
    if not args.mock and not (args.server and args.server.is_file() and os.access(args.server, os.X_OK)
                              and args.model and args.model.is_file() and args.model.stat().st_size):
        parser.error('Provide an existing executable --server and nonempty --model')
    for mode, path in [('2d', args.assets), ('ascii', args.ascii_cache), ('3d', args.three_d_assets)]:
        if mode in args.modes and not (mode == '2d' and args.mock and path is None):
            if path is None or not path.is_dir() or (mode == 'ascii' and not (path / 'index.json').is_file()):
                parser.error(f'{mode} requires an existing asset path')
    try:
        commit = source_revision(SOFTWARE.parent / 'SOURCE_COMMIT', args.source_commit)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    args.output.mkdir(mode=0o700, parents=True, exist_ok=False)
    personas = load(SOFTWARE / 'pocket_pi/config/personas.json')
    config = load(SOFTWARE / 'pocket_pi/config/hdmi-local-chat.json')
    config['peripherals'] = {}
    config['voice'] = {'enabled': False}
    result = {'status': 'failed', 'profile': args.profile, 'duration_target_s': PROFILES[args.profile],
              'modes': args.modes, 'backend': 'loopback_mock' if args.mock else 'owned_local_model',
              'platform': sys.platform, 'source_commit': commit, 'cycles': 0, 'elapsed_s': None,
              'errors': [], 'request_limits': {key: config['text_chat'][key] for key in ('model', 'timeout', 'max_tokens')}}
    prior_term = signal.signal(signal.SIGTERM, signal.default_int_handler)
    try:
        with backend(args, personas) as (endpoint, model), \
                tempfile.TemporaryDirectory(prefix='pocket-soak-') as temporary, \
                (args.output / 'events.jsonl').open('x', encoding='utf-8') as events:
            config['text_chat'] = {**config['text_chat'], 'endpoint': endpoint}
            trial = Trial(args, Path(temporary), config, personas, events)
            result['characters'] = trial.characters
            done = threading.Event()
            sampler_errors = []

            def sample():
                try:
                    sample_resources(trial, model, 2, args.output / 'resources.jsonl', done)
                except Exception as exc:
                    sampler_errors.append(str(exc))

            sampler = threading.Thread(target=sample, name='soak-resources')
            sampler.start()
            restart_args = None
            try:
                if trial.run():
                    result['status'] = 'passed'
                    if args.verify_restart:
                        app = trial.app
                        restart_args = (trial.settings_path, app.settings.values['visual_mode'],
                                        app.state.character, any(memory.snapshot() for memory in app.memories.values()))
                        del app
            finally:
                result['elapsed_s'] = time.monotonic() - trial.start
                result['cycles'] = trial.cycles
                target = PROFILES[args.profile]
                result['duration_reached'] = result['elapsed_s'] >= target if target is not None else None
                result['failed_requests'] = trial.failed_requests
                done.set()
                sampler.join()
                result['errors'].extend(sampler_errors)
                trial.close()
            if restart_args is not None:
                result['restart_verification'] = verify_restart(*restart_args)
                if not result['restart_verification']['passed']:
                    raise RuntimeError('Restart failed to verify persisted preferences and volatile memory')
    except (Exception, KeyboardInterrupt) as exc:
        result['errors'].append(f'{type(exc).__name__}: {exc}')
    finally:
        signal.signal(signal.SIGTERM, prior_term)
        if result['errors']:
            result['status'] = 'failed'
        (args.output / 'summary.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(result, ensure_ascii=False))
    return int(result['status'] != 'passed')


if __name__ == '__main__':
    raise SystemExit(main())
