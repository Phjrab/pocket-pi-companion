#!/usr/bin/env python3
"""Exercise the real side-chat UI with disposable settings and a delayed local reply."""
import argparse
import ctypes
import hashlib
import io
import json
import multiprocessing
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageChops, ImageGrab

SOFTWARE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOFTWARE))
from pocket_pi.app import App, ROOT, load_json
from pocket_pi.chat_provider import ChatProviderStore
from pocket_pi.display import TkDisplay
from pocket_pi.hdmi_ui import TouchUI
from pocket_pi.render import Renderer
from pocket_pi.settings import Settings
from pocket_pi.voice import LocalLLM


def require(condition, description):
    if not condition:
        raise AssertionError(description)


def box(widget):
    x, y = widget.winfo_rootx(), widget.winfo_rooty()
    return x, y, x + widget.winfo_width(), y + widget.winfo_height()


def capture(bounds, method):
    if method == 'x11':
        return ImageGrab.grab(bbox=bounds, xdisplay=os.environ['DISPLAY']).convert('RGB')
    x, y, right, bottom = bounds
    data = subprocess.check_output(['grim', '-g', f'{x},{y} {right-x}x{bottom-y}', '-'],
                                   timeout=5, stderr=subprocess.PIPE)
    with Image.open(io.BytesIO(data)) as image:
        require(image.size == (right-x, bottom-y), 'Compositor scale differs from Tk')
        return image.convert('RGB')


def resources(root):
    def count_widgets(w):
        return 1 + sum(count_widgets(child) for child in w.winfo_children())

    return {'widgets': count_widgets(root), 'timers': len(root.tk.call('after', 'info')),
            'commands': len(root.tk.call('info', 'commands'))}


def exercise(args, mode, report):
    release = threading.Event()
    entered = threading.Event()
    history = report['steps']
    samples = report['samples']
    def delayed_reply(_provider, prompt, token):
        entered.set()
        if not release.wait(60):
            raise TimeoutError('Synthetic provider deadline')
        return '같이 산책하자.'

    with tempfile.TemporaryDirectory(prefix='side-chat-') as tmp, patch.object(LocalLLM, 'reply', delayed_reply):
        private = Path(tmp)
        settings = Settings(private/'settings.json')
        settings.update(character='chiikawa', visual_mode=mode, sleep_seconds=0, dialogue=True, animation=True)
        cfg = {'text_chat': {'enabled': True, 'endpoint': 'http://127.0.0.1:1/v1/chat/completions',
                             'timeout': 60, 'max_tokens': 64}}
        app = App(settings, cfg, load_json(ROOT/'config/personas.json'), Renderer(args.assets),
                  chat_store=ChatProviderStore(private/'provider'))
        display = TkDisplay(app, size=(1000, 680), original_ascii_assets=args.original_ascii_assets,
                            three_d_assets=args.three_d_assets, title='Pocket Pi side-chat check')
        root = display.root
        view = process = listener = None

        def pump(seconds=.25, until=None):
            end = time.monotonic() + seconds
            while True:
                root.update()
                if display.error:
                    raise display.error
                if until and until():
                    return
                if time.monotonic() >= end:
                    if until:
                        raise TimeoutError('Condition deadline: ' + display.visual_notice)
                    return
                time.sleep(.012)

        def current_view():
            return display.original_ascii if mode == 'ascii' else display.three_d

        def native_state(*, after_transition=False):
            # ReferenceView invalidates its metrics on presentation/mood changes.
            # Only the metrics can lag. Identity and mapping must hold on every poll.
            observed = {}

            def read():
                require(view is current_view() and view._window == window and view.ready and view._visible,
                        'Original native view replaced or hidden')
                attr = view._x._guard(view._x._attributes, window)
                view._x.verify_parent(window, display.canvas.winfo_id())
                require(attr.map_state == 2, 'Native window unmapped')
                diag = view.diagnostics
                if not diag or not diag['visible'] or not diag['animation']:
                    return False
                observed.update(window=window, map_state=attr.map_state, size=[attr.width, attr.height], **diag)
                return True

            if after_transition:
                pump(4, read)
            else:
                require(read(), 'No recent visible animation diagnostics during stable sampling')
            return observed

        try:
            root.geometry('1000x680+0+0')
            root.update_idletasks()
            root.focus_force()
            display.touch_ui = TouchUI(display)
            display.update()
            if mode != '2d':
                pump(16, lambda: (current_view() and current_view().ready and current_view().diagnostics)
                     or display.failed_reference_character or settings.values['visual_mode'] != mode)
                view = current_view()
                require(view and view.ready, 'Requested renderer failed: ' + display.visual_notice)
                process, window = view._process, view._window
                listener = view._server.server_address
            pump()
            display.touch_ui.conversation()
            pump()
            panel = display.chat_dialog
            require(panel and root.focus_get() == panel.input, 'Input lacks initial focus')
            panel.input.insert('1.0', '오늘 같이 산책할까?')
            panel.send_button.invoke()
            pump(4, entered.is_set)
            require(app.chat_status == 'thinking', 'Expected an in-flight turn')
            draft = '다음 질문\n아직 쓰는 중'
            panel.input.insert('1.0', '다음 질문')
            panel.input.event_generate('<Shift-Return>')
            panel.input.insert('insert', '아직 쓰는 중')
            require(panel.input.get('1.0', 'end-1c') == draft, 'Shift+Return did not insert a newline')
            generation = app.generation
            panel.close()
            pump()
            require(app.generation == generation and app.chat_status == 'thinking', 'Folding cancels the request')
            require(not app.chat_panel_open, 'Panel still marked open after folding')
            if view:
                native_state(after_transition=True)
            display.open_chat()
            pump()
            panel = display.chat_dialog
            require(app.chat_panel_open and panel.input.get('1.0', 'end-1c') == draft, 'Draft lost on reopen')
            require(root.focus_get() == panel.input, 'Input lacks focus after reopen')
            history.append('fold and reopen while generating, draft and focus preserved')

            for width, height in ((640, 480), (1000, 680)):
                root.geometry(f'{width}x{height}')
                pump(.5)
                actual = [root.winfo_width(), root.winfo_height()]
                report.setdefault('sizes', []).append(actual)
                require(actual == [width, height], 'Requested window size unavailable')
                left, top, right, bottom = box(root)
                for w in (panel.input, panel.send_button, display.canvas):
                    x, y, x2, y2 = box(w)
                    require(w.winfo_ismapped() and left <= x < x2 <= right and top <= y < y2 <= bottom,
                            'Control or stage outside resized window')
                stage = box(display.canvas)
                pane = box(panel.window)
                require(stage[2] <= pane[0] or pane[2] <= stage[0]
                        or stage[3] <= pane[1] or pane[3] <= stage[1], 'Panel overlaps the character stage')
                if view:
                    native_state(after_transition=True)
                require(left >= 0 and top >= 0 and right <= root.winfo_screenwidth()
                        and bottom <= root.winfo_screenheight(), 'App window clipped on display')
                focus_started = time.monotonic()
                focus_observations = []
                def input_focused():
                    focused = str(root.focus_get())
                    if not focus_observations or focused != focus_observations[-1]['widget']:
                        focus_observations.append({'widget': focused, 't': round(time.monotonic()-focus_started, 3)})
                    return root.focus_get() == panel.input
                report.setdefault('resize_focus', []).append({
                    'size': actual, 'pointer': list(root.winfo_pointerxy()), 'changes': focus_observations})
                if not input_focused():
                    try:
                        pump(1, input_focused)
                    except TimeoutError:
                        if view:
                            xid, revert = ctypes.c_ulong(), ctypes.c_int()
                            get_focus = view._x.x.XGetInputFocus
                            get_focus.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong),
                                                  ctypes.POINTER(ctypes.c_int)]
                            get_focus(view._x.d, ctypes.byref(xid), ctypes.byref(revert))
                            report['lost_focus'] = {'x11_focus': xid.value, 'revert_to': revert.value,
                                                    'canvas': display.canvas.winfo_id(), 'browser': window}
                        raise AssertionError(f'Input focus lost after resizing to {width}x{height}') from None
                capture(box(root), args.capture).save(args.output / f'{mode}-{width}x{height}.png')
            history.append('panel and stage bounds at both window sizes')

            # Fixed crop inside the central face/body region. Do not include captions,
            # controls, root decorations, caret, or window resizing in the timeseries.
            x, y, right, bottom = stage
            w, h = right-x, bottom-y
            roi = (x+w//4, y+h//4, right-w//4, bottom-h//4)
            require(min(roi) >= 0 and roi[2] <= root.winfo_screenwidth()
                    and roi[3] <= root.winfo_screenheight(), 'Capture outside display')
            report['roi'] = roi
            previous = None
            started = time.monotonic()
            while True:
                require(box(display.canvas) == stage and root.focus_get() == panel.input
                        and app.chat_status == 'thinking', 'Stage, focus, or request changed during observation')
                state = native_state() if view else {}
                frame = capture(roi, args.capture)
                elapsed = time.monotonic() - started
                difference = None if previous is None else ImageChops.difference(frame, previous).getbbox()
                sample = {'t': round(elapsed, 3), 'sha256': hashlib.sha256(frame.tobytes()).hexdigest(),
                          'changed_box': difference, 'native': state,
                          'tk_image': display.canvas.itemcget(display.image_id, 'image')}
                samples.append(sample)
                frame.save(args.output / f'{mode}-{len(samples):02}.png')
                previous = frame
                if elapsed - samples[0]['t'] >= 10:
                    break
                pump(.65)
            require(len(samples) >= 6, 'Capture sampling too sparse')
            # Motion must recur throughout the interval, not just at panel creation.
            for segment in (samples[:len(samples)//2], samples[len(samples)//2:]):
                require(len({s['sha256'] for s in segment}) >= 2, 'Character region frozen')
                if view:
                    require(segment[-1]['native']['frames'] > segment[0]['native']['frames'],
                            'Native frame counter frozen')
            history.append('character region moves throughout a 10-second generation')
            panel.cancel_button.invoke()
            release.set()
            pump(4, lambda: not app.thread.is_alive())
            pump()
            require(app.chat_status == 'cancelled' and not app.chat_reply and not app.memories['chiikawa'].snapshot(),
                    'Late reply committed after explicit cancellation')
            panel.input.delete('1.0', 'end')
            release.clear()
            entered.clear()
            panel.input.insert('1.0', '다시 같이 산책할까?')
            panel.send_button.invoke()
            pump(4, entered.is_set)
            panel.close()
            pump()
            require(app.chat_status == 'thinking', 'Retry cancelled on fold')
            release.set()
            pump(4, lambda: app.chat_status == 'ready')
            display.open_chat()
            pump()
            require(app.chat_reply in display.chat_dialog.output.get('1.0', 'end'), 'Hidden completion lost in UI')
            require(app.memories['chiikawa'].snapshot() and app.chat_reply, 'Retry failed to commit')
            history.append('explicit cancellation drops late reply and retry succeeds')
            counts = []
            for _ in range(5):
                display.chat_dialog.close()
                pump()
                display.open_chat()
                pump()
                counts.append(resources(root))
                if view:
                    native_state(after_transition=True)
            report['open_cycle_resources'] = counts
            require(all(max(c[k] for c in counts) - min(c[k] for c in counts) <= 1
                        for k in counts[0]), 'Widget, timer, or command counts grew across cycles')
            history.append('five open/fold cycles without resource accumulation')
            display.chat_dialog.close()
            pump()
            app.event('touch')
            pump(.2)
            require(app.state.mood.value == 'touch', 'Touch reaction missing')
            settings.update(sleep_seconds=30)
            app.last_input = time.monotonic() - 31
            pump()
            require(app.sleeping, 'Idle timeout did not trigger sleep')
            app.event('cancel')
            pump()
            require(not app.sleeping, 'Wake action failed')
            if view:
                native_state(after_transition=True)
            history.append('touch, idle timeout and wake with original renderer retained')
        finally:
            release.set()
            display.close()
            if view:
                end = time.monotonic() + 6
                while time.monotonic() < end and not view.shutdown_complete:
                    time.sleep(.05)
                if listener is not None:
                    with socket.socket() as probe:
                        probe.settimeout(.5)
                        report['listener_closed'] = probe.connect_ex(listener) != 0
                report['renderer_shutdown'] = (view.shutdown_complete and (process is None or process.poll() is not None)
                                               and report.get('listener_closed', True))
            if app.thread:
                app.thread.join(3)
            report['worker_stopped'] = not (app.thread and app.thread.is_alive())
        require(report.get('renderer_shutdown', True) and report['worker_stopped'], 'Shutdown incomplete')


def run_mode(args, mode, result_path):
    report = {'steps': [], 'samples': [], 'passed': False}
    try:
        exercise(args, mode, report)
    except Exception as error:
        report['error'] = f'{type(error).__name__}: {error}'
    else:
        report['passed'] = True
    result_path.write_text(json.dumps(report, ensure_ascii=False), encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--assets', type=Path, default=SOFTWARE/'assets/private_characters')
    parser.add_argument('--three-d-assets', type=Path)
    parser.add_argument('--original-ascii-assets', type=Path)
    parser.add_argument('--modes', nargs='+', choices=('2d', 'ascii', '3d'), default=['2d', 'ascii', '3d'])
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--capture', choices=('x11', 'grim'), default='x11')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    if args.capture == 'grim':
        outputs = json.loads(subprocess.check_output(['wlr-randr', '--json'], timeout=5))
        active = [o for o in outputs if o.get('enabled')]
        require(len(active) == 1 and active[0]['scale'] == 1 and active[0]['transform'] == 'normal'
                and active[0]['position'] == {'x': 0, 'y': 0}, 'Requires single unscaled upright output at origin')
    results = {}
    # Each mode starts a real Tk application. A fresh interpreter matches a normal
    # app launch and prevents a worker from finalizing the previous mode's Tcl state.
    context = multiprocessing.get_context('spawn')
    with tempfile.TemporaryDirectory(prefix='side-chat-results-') as temporary:
        for mode in args.modes:
            result_path = Path(temporary) / (mode + '.json')
            process = context.Process(target=run_mode, args=(args, mode, result_path))
            process.start()
            process.join()
            if process.exitcode == 0 and result_path.exists():
                report = json.loads(result_path.read_text(encoding='utf-8'))
            else:
                report = {'passed': False, 'error': f'GUI process exited with code {process.exitcode}'}
            process.close()
            results[mode] = report
            (args.output/'result.json').write_text(json.dumps(results, ensure_ascii=False, indent=2) + '\n')
            print(mode, 'PASS' if report['passed'] else report['error'], flush=True)
    return 0 if all(r['passed'] for r in results.values()) else 1


if __name__ == '__main__':
    raise SystemExit(main())
