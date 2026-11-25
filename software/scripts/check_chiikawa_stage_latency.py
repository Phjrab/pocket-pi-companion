#!/usr/bin/env python3
"""Compare live and baked Chiikawa ASCII in Tk using one owned local llama-server."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import signal
import sys
import tempfile
import threading
import time

SOFTWARE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOFTWARE))
from pocket_pi.app import App
from pocket_pi.ascii_cache import AsciiCache
from pocket_pi.ascii_volume import CHIIKAWA_SHA256, FPS, STATES, ChiikawaScene, VolumeGlyphs
from pocket_pi.chat_provider import ChatProviderStore
from pocket_pi.display import TkDisplay
from pocket_pi.render import Renderer
from pocket_pi.settings import Settings

from check_chiikawa_ascii import verified_index


class StageArt:
    """Supply either source through the same product ASCII compositor."""

    def __init__(self, args, live):
        self.args = args
        self.live = live
        self.source = None
        self.init_ms = None

    def sample(self, character, mood, emotion, elapsed):
        if character != 'chiikawa':
            raise RuntimeError('Trial changed character')
        if self.source is None:
            start = time.monotonic()
            self.source = ((ChiikawaScene(self.args.model_glb), VolumeGlyphs(self.args.font))
                           if self.live else AsciiCache(self.args.cache))
            self.init_ms = 1000 * (time.monotonic() - start)
        if not self.live:
            frame, offset, volume = self.source.sample(character, mood, emotion, elapsed)
            if frame is None or not volume or offset:
                raise RuntimeError(f'Volumetric cache fell back during {mood}/{emotion}')
            return frame, offset, volume
        scene, glyphs = self.source
        action = STATES.get(emotion, STATES.get(mood, STATES['idle']))
        # Recompute every request. Match the 16 fps sample grid of the bake.
        t = int(max(0, elapsed) * FPS) % (3 * FPS) / FPS
        return glyphs.convert(scene.render(action, t)), False, True


def cadence(stamps, stats):
    intervals = [1000 * (b - a) for a, b in zip(stamps, stamps[1:])]
    span = stamps[-1] - stamps[0] if len(stamps) > 1 else 0
    return {'frames': len(stamps), 'fps': len(intervals) / span if span else None,
            'interval': stats(intervals)}


class StageTrial:
    def __init__(self, args, private, config, personas, mode, events, soak):
        self.args, self.mode, self.soak = args, mode, soak
        self.start = time.monotonic()
        self.resource_context = (None, None)
        self.events = events
        self.pending = self.watchdog = self.step = None
        self.view = None
        self.first_install = self.first_idle = None
        self.dialogue = None
        self.phases = []
        self.complete = False
        self.art = StageArt(args, mode == 'live')
        settings = Settings(private / f'{mode}-settings.json')
        settings.update(character='chiikawa', visual_mode='ascii', sleep_seconds=0)
        renderer = Renderer(ascii_cache=args.cache)
        renderer.ascii_cache = self.art
        self.app = App(settings, config, personas, renderer,
                       chat_store=ChatProviderStore(private / mode))
        self.timeout = config['text_chat']['timeout']
        self.phase('startup')

    def log(self, event, **info):
        self.soak.write_row(self.events, {'mode': self.mode, 'at_s': time.monotonic() - self.start,
                                          'event': event, **info})

    def phase(self, name):
        now = time.monotonic()
        if self.resource_context[0] is not None:
            self.finish_phase(now)
        self.resource_context = ({'id': len(self.phases) + 1, 'name': name, 'mode': self.mode}, None)
        self.phase_start = now
        self.installs, self.idles, self.renders = [], [], []

    def finish_phase(self, now):
        if self.resource_context[0] is None:
            return
        result = {'phase': self.resource_context[0], 'elapsed_s': now - self.phase_start,
                  'tk_canvas_install': cadence(self.installs, self.soak.interval_stats),
                  'tk_idle_ack': cadence(self.idles, self.soak.interval_stats),
                  'app_frame': self.soak.interval_stats(self.renders)}
        self.phases.append(result)
        self.log('phase', **result)
        self.resource_context = (None, None)

    def run(self):
        view = self.view = TkDisplay(self.app, size=self.args.size,
                                     title=f'Chiikawa ASCII benchmark ({self.mode})')
        self.log('tk_created', elapsed_s=time.monotonic() - self.start)
        root = view.root
        configure, frame, close = view.canvas.itemconfigure, self.app.frame, view.close

        def close_view():
            if not view.closed:
                for timer in (self.pending, self.watchdog, self.step):
                    if timer is not None:
                        root.after_cancel(timer)
                self.pending = self.watchdog = self.step = None
            close()

        view.close = close_view

        def timed_frame(*args, **kwargs):
            start = time.monotonic()
            result = frame(*args, **kwargs)
            self.renders.append(1000 * (time.monotonic() - start))
            return result

        def installed(tag, *args, **kwargs):
            result = configure(tag, *args, **kwargs)
            if tag == view.image_id and 'image' in kwargs:
                now = time.monotonic()
                self.installs.append(now)
                if self.first_install is None:
                    self.first_install = now - self.start
                    self.log('first_tk_install', elapsed_s=self.first_install, source_init_ms=self.art.init_ms)
                # The callback is queued after the Canvas image update. This
                # observes a mapped Tk canvas, not compositor/monitor scanout.
                if self.pending is None:
                    series = self.idles
                    self.pending = root.after_idle(self.ack, series)
            return result

        self.app.frame = timed_frame
        view.canvas.itemconfigure = installed
        self.watchdog = root.after(15000, self.require_first_idle)
        view.run()
        if not self.complete:
            raise RuntimeError('Tk closed before all phases completed')

    def require_first_idle(self):
        if self.first_idle is None:
            raise RuntimeError('No mapped Tk idle acknowledgement within 15 seconds of Tk creation')

    def ack(self, series):
        view = self.view
        self.pending = None
        if not view.canvas.winfo_viewable():
            return
        photo = view.photo
        if view.canvas.itemcget(view.image_id, 'image') != str(photo):
            raise RuntimeError('Canvas does not own the installed PhotoImage')
        now = time.monotonic()
        series.append(now)
        viewport = photo.width(), photo.height()
        if self.first_idle is not None:
            if viewport != self.viewport:
                raise RuntimeError('Viewport changed during measurement')
            return
        view.root.after_cancel(self.watchdog)
        self.watchdog = None
        self.first_idle = now - self.start
        self.viewport = viewport
        actual = view.root.winfo_width(), view.root.winfo_height()
        if actual != self.args.size or not view.touch_ui.active:
            raise RuntimeError(f'Expected native window {self.args.size}, got {actual}')
        self.log('first_mapped_tk_idle', elapsed_s=self.first_idle, window=actual, viewport=viewport)
        self.phase('warmup')
        self.later(round(1000 * self.args.warmup), self.idle)

    def later(self, delay, callback):
        def call():
            self.step = None
            callback()

        self.step = self.view.root.after(delay, call)

    def idle(self):
        self.phase('idle')
        self.later(round(1000 * self.args.idle), self.dialogue_start)

    def dialogue_start(self):
        view, app = self.view, self.app
        self.phase('dialog_open')
        view.open_chat()
        dialog = view.chat_dialog
        prompt = self.soak.QUESTIONS[0]
        dialog.input.insert('1.0', prompt)
        generation = app.generation
        self.phase('llm')
        submitted = time.monotonic()
        dialog.send_button.invoke()
        if app.generation == generation:
            raise RuntimeError('Native send did not submit: ' + app.chat_error)
        self.dialogue = {'accepted_s': time.monotonic() - submitted, 'thinking_widget_s': None,
                         'app_reply_s': None, 'reply_widget_s': None, 'worker_ended_s': None,
                         'first_token_s': None}

        def poll():
            elapsed = time.monotonic() - submitted
            row = self.dialogue
            if row['thinking_widget_s'] is None and '응답을 기다리는 중' in dialog.notice.cget('text'):
                row['thinking_widget_s'] = elapsed
            if app.chat_status == 'ready':
                if row['app_reply_s'] is None:
                    row['app_reply_s'] = elapsed
                if app.chat_reply and app.chat_reply in dialog.output.get('1.0', 'end-1c'):
                    if row['reply_widget_s'] is None:
                        row['reply_widget_s'] = elapsed
            worker_done = not app.thread.is_alive()
            if worker_done and row['worker_ended_s'] is None:
                row['worker_ended_s'] = elapsed
            if worker_done and (row['reply_widget_s'] is not None or app.chat_status in ('error', 'cancelled')):
                self.end_dialogue(dialog, app.chat_status)
            elif elapsed > self.timeout + 3:
                self.end_dialogue(dialog, 'observer_deadline')
                if not worker_done:
                    raise RuntimeError('Dialogue worker did not finish within the configured deadline')
            else:
                self.later(20, poll)

        poll()

    def end_dialogue(self, dialog, status):
        self.dialogue.update(status=status, error=self.app.chat_error or None)
        self.log('request', **self.dialogue)
        dialog.close()
        self.motion('hop')

    def motion(self, action):
        self.app.event('cancel')
        if not self.app.state.react(action, time.monotonic(), priority=3, duration=4):
            raise RuntimeError(f'App rejected the {action} motion')
        self.phase(action)
        callback = (lambda: self.motion('turn')) if action == 'hop' else self.done
        self.later(3000, callback)

    def done(self):
        self.finish_phase(time.monotonic())
        self.complete = True
        self.view.close()

    def close(self):
        self.finish_phase(time.monotonic())
        if self.view is not None:
            self.view.close()
        else:
            self.app.close()

    def report(self):
        return {'mode': self.mode, 'source_init_ms': self.art.init_ms,
                'first_tk_install_s': self.first_install, 'first_mapped_tk_idle_s': self.first_idle,
                'viewport': getattr(self, 'viewport', None), 'request': self.dialogue,
                'phases': self.phases, 'completed': self.complete}


def run_trial(args, private, config, personas, mode, events, soak, process):
    trial = StageTrial(args, private, config, personas, mode, events, soak)
    done = threading.Event()
    errors = []

    def sample():
        try:
            soak.sample_resources(trial, process, 1, args.output / f'resources-{mode}.jsonl', done)
        except Exception as exc:
            errors.append(f'Resource sampler: {exc}')

    sampler = threading.Thread(target=sample, name='stage-resources')
    sampler.start()
    try:
        trial.run()
        if trial.dialogue['reply_widget_s'] is None:
            errors.append('No local LLM reply reached the chat widget')
        for phase in trial.phases:
            if (phase['phase']['name'] in ('idle', 'hop', 'turn')
                    and phase['tk_idle_ack']['frames'] < 2):
                errors.append(f'Insufficient mapped Tk frames in {phase["phase"]["name"]}')
    except Exception as exc:
        errors.append(f'{type(exc).__name__}: {exc}')
    finally:
        done.set()
        sampler.join()
        trial.close()
    return {**trial.report(), 'errors': errors}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('cache', 'font', 'model-glb', 'server', 'model', 'output'):
        parser.add_argument('--' + name, required=True, type=Path)
    parser.add_argument('--size', nargs=2, metavar=('WIDTH', 'HEIGHT'), type=int, default=[1280, 800])
    parser.add_argument('--idle', type=float, default=5, help='Idle measurement duration in seconds')
    parser.add_argument('--warmup', type=float, default=2, help='Warmup after first Tk image, seconds')
    parser.add_argument('--order', choices=('live-first', 'baked-first'), default='live-first')
    args = parser.parse_args(argv)
    args.size = tuple(args.size)
    if (args.size[0] < 960 or args.size[1] < 720
            or not .5 <= args.idle <= 60 or not 0 <= args.warmup <= 30):
        parser.error('Use >=960x720, idle 0.5–60 seconds and warmup 0–30 seconds')
    if not (args.server.is_file() and os.access(args.server, os.X_OK)
            and args.model.is_file() and args.model.stat().st_size):
        parser.error('Provide an executable --server and a nonempty local --model')
    try:
        import soak_local_dialogue as soak
        with args.model_glb.open('rb') as source:
            model_sha256 = hashlib.file_digest(source, 'sha256').hexdigest()
        if model_sha256 != CHIIKAWA_SHA256:
            raise ValueError('Expected the Chiikawa Volume v3 master')
        _, font_sha256 = verified_index(args.cache, args.font, model_sha256)
        args.output.mkdir(mode=0o700, parents=True, exist_ok=False)
    except (ImportError, OSError, ValueError, KeyError) as exc:
        parser.error(str(exc))
    args.mock = False
    config = soak.load(SOFTWARE / 'pocket_pi/config/hdmi-local-chat.json')
    personas = soak.load(SOFTWARE / 'pocket_pi/config/personas.json')
    result = {'status': 'failed', 'backend': 'owned_local_model', 'size': args.size,
              'font_sha256': font_sha256, 'glb_sha256': model_sha256, 'order': args.order,
              'display_measurement': 'Tk Canvas installation and mapped after_idle acknowledgement',
              'physical_display_verified': False,
              'request_limits': {k: config['text_chat'][k] for k in ('timeout', 'max_tokens')},
              'trials': [], 'errors': []}
    order = ('live', 'baked') if args.order == 'live-first' else ('baked', 'live')
    started = time.monotonic()
    previous = signal.signal(signal.SIGTERM, signal.default_int_handler)
    print('Waiting for the owned local model server to become healthy…', file=sys.stderr, flush=True)
    try:
        with soak.backend(args, personas) as (endpoint, process), \
                tempfile.TemporaryDirectory(prefix='chiikawa-stage-') as private, \
                (args.output / 'events.jsonl').open('x', encoding='utf-8') as events:
            result['server_ready_s'] = time.monotonic() - started
            result['server_pid'] = process.pid
            print(f'Local server ready in {result["server_ready_s"]:.2f}s', file=sys.stderr, flush=True)
            config['text_chat']['endpoint'] = endpoint
            for mode in order:
                trial = run_trial(args, Path(private), config, personas, mode, events, soak, process)
                result['trials'].append(trial)
                if not trial['completed']:
                    break
            if len(result['trials']) == 2:
                if result['trials'][0]['viewport'] != result['trials'][1]['viewport']:
                    result['errors'].append('Live and baked viewports differ')
                if not result['errors'] and not any(t['errors'] for t in result['trials']):
                    result['status'] = 'passed'
    except (Exception, KeyboardInterrupt) as exc:
        result['errors'].append(f'{type(exc).__name__}: {exc}')
    finally:
        signal.signal(signal.SIGTERM, previous)
        result['wall_elapsed_s'] = time.monotonic() - started
        (args.output / 'summary.json').write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n')
    print(json.dumps(result, ensure_ascii=False))
    return int(result['status'] != 'passed')


if __name__ == '__main__':
    raise SystemExit(main())
