#!/usr/bin/env python3
r"""Capture the product Tk UI in a Pi Wayland session with disposable settings.

Run from a local desktop terminal on one unscaled output at (0,0).
An external copy can test any checkout via --source-root:
  python3 /tmp/capture_stage_session.py --source-root "$PWD" \
    --config software/config/hdmi-local-chat.json \
    --assets software/assets/private_characters --three-d-assets /private/volume-v3 \
    --ascii-cache /private/ascii-cache --mode 3d --output /private/stage-baseline
Repeat with the same inputs and a new --output on the candidate checkout.
Deployments without .git must contain SOURCE_COMMIT at --source-root.
Optional --osk requests the session keyboard; --osk-review-seconds lets an
operator switch English/Korean and inspect the input before the second capture.
Optional --ascii-video captures a timed Chiikawa ASCII WebP from the
live app. Its timeline follows the cache clip durations.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import io
import json
import math
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch


def window_size(value):
    try:
        width, height = map(int, value.lower().split('x'))
        if 320 <= width <= 7680 and 240 <= height <= 4320:
            return width, height
    except ValueError:
        pass
    raise argparse.ArgumentTypeError('expected WIDTHxHEIGHT (320x240 minimum)')


def sha256(path):
    if path is None or not path.is_file():
        return None
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def source_identity(root):
    """Read source provenance without accidentally consulting an enclosing checkout."""
    if (root / '.git').exists():
        commit = subprocess.check_output(
            ['git', 'rev-parse', 'HEAD'], cwd=root, text=True, timeout=5).strip()
        changed = bool(subprocess.check_output(
            ['git', '--no-optional-locks', 'status', '--porcelain', '-uno'],
            cwd=root, timeout=5))
        provenance = 'git'
    else:
        marker = root / 'SOURCE_COMMIT'
        try:
            with marker.open(encoding='ascii') as stream:
                raw = stream.read(129)
                if len(raw) > 128:
                    raise ValueError('SOURCE_COMMIT is too long')
                commit = raw.strip()
        except (OSError, UnicodeError) as error:
            raise ValueError('Source needs Git metadata or a readable SOURCE_COMMIT') from error
        changed = None
        provenance = 'SOURCE_COMMIT'
    if not re.fullmatch(r'[0-9a-fA-F]{40}', commit):
        raise ValueError(f'{provenance} must provide one 40-character hexadecimal SHA')
    return {'source': commit.lower(), 'tracked_changes': changed, 'source_provenance': provenance}


def output_size():
    raw = subprocess.check_output(['wlr-randr', '--json'], text=True, timeout=5)
    enabled = [item for item in json.loads(raw) if item.get('enabled')]
    if (len(enabled) != 1 or enabled[0].get('scale') != 1
            or enabled[0].get('transform') != 'normal'
            or enabled[0].get('position') != {'x': 0, 'y': 0}):
        raise RuntimeError('Capture requires one unscaled, unrotated output at (0,0)')
    mode = next((mode for mode in enabled[0]['modes'] if mode.get('current')), None)
    if mode is None:
        raise RuntimeError('Cannot determine active Wayland output bounds')
    return mode['width'], mode['height']


def box(widget):
    return [widget.winfo_rootx(), widget.winfo_rooty(), widget.winfo_width(), widget.winfo_height()]


def contains(outer, inner):
    x, y, w, h = outer
    ix, iy, iw, ih = inner
    return iw > 0 and ih > 0 and ix >= x and iy >= y and ix + iw <= x + w and iy + ih <= y + h


def resolve_ascii_clip(cache, character, states):
    """Follow renderer precedence: state first, then volume before legacy."""
    sources = (
        ('volume', getattr(cache, 'volume_states', {}), getattr(cache, 'volume_clips', {})),
        ('legacy', cache.states, cache.clips),
    )
    for state in states:
        for source, state_map, clips in sources:
            if source == 'volume' and character != 'chiikawa':
                continue
            name = state_map.get(character, {}).get(state)
            clip = clips.get(name) if isinstance(name, str) else None
            if clip and all(path.is_file() for path in clip[0]):
                return source, name, clip[1]
    return None


def clip_samples(ends, include_wrap=False):
    """Pick up to 25 representative frames, including the authored endpoints."""
    starts = [0, *ends[:-1]]
    stride = max(1, math.ceil((len(ends)-1) / 24))
    indices = sorted(set(range(0, len(ends), stride)) | {len(ends)-1})
    samples = [
        (starts[index], (starts[index] + ends[index]) / 2, index)
        for index in indices
    ]
    if include_wrap:
        samples.append((ends[-1], ends[-1] + ends[0] / 2, 0))
    return samples


class CaptureSession:
    def __init__(self, display, args, result, screen, image):
        self.display, self.app = display, display.app
        self.args, self.result, self.image = args, result, image
        self.root = display.root
        self.screen = [0, 0, *screen]
        self.started = time.monotonic()

    def pump(self, seconds, until=None):
        deadline = time.monotonic() + seconds
        while True:
            self.root.update()
            if self.display.error:
                raise self.display.error
            if until is not None and until():
                return True
            if time.monotonic() >= deadline:
                return until is None
            time.sleep(.01)

    def has_focus(self, window):
        try:
            focused = window.focus_displayof()
            while focused is not None:
                if focused == window:
                    return True
                focused = focused.master
            return False
        except KeyError:
            # A foreign X11 child (for example Chromium) has no Tk widget name.
            return False

    def focus_window(self, window, focus_widget=None):
        if not window.winfo_viewable():
            raise RuntimeError('Cannot focus an unmapped capture window')
        window.lift()
        (focus_widget if focus_widget is not None else window).focus_force()
        if not self.pump(2, lambda: self.has_focus(window)):
            raise RuntimeError('Capture window did not acquire Tk focus')

    def checked_region(self, window):
        region = box(window)
        if not window.winfo_viewable() or not contains(self.screen, region):
            raise RuntimeError(f'App capture bounds outside visible output: {region}')
        if not self.has_focus(window):
            raise RuntimeError('Capture window lost Tk focus')
        return region

    def read_frame(self, target=None, window=None):
        window = self.root if window is None else window
        region = self.checked_region(window)
        x, y, width, height = region
        geometry = f'{x},{y} {width}x{height}'
        data = subprocess.run(['grim', '-g', geometry, '-'], check=True, timeout=6,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout
        if self.checked_region(window) != region:
            raise RuntimeError('Capture window moved or resized during grim')
        with self.image.open(io.BytesIO(data)) as image:
            if image.format != 'PNG' or image.size != (width, height):
                raise RuntimeError(f'Unexpected grim image format or dimensions: {image.format} {image.size}')
            if target is not None:
                target.write_bytes(data)
                return region
            return region, image.convert('RGB')

    def diagnostics(self):
        view = getattr(self.display, 'three_d', None)
        return view.diagnostics if view and view.ready else None

    def settle_render(self):
        self.pump(.35)
        if self.app.settings.values['visual_mode'] != '3d':
            return
        def match():
            data = self.diagnostics() or {}
            canvas = self.display.canvas
            return (data.get('character') == self.app.state.character
                    and data.get('renderSize') == [canvas.winfo_width(), canvas.winfo_height()]
                    and data.get('animation') == self.app.settings.values['animation']
                    and data.get('visible') is True)
        if not self.pump(13, match):
            raise RuntimeError('3D viewer did not report current character, canvas size and animation state')
        view = self.display.three_d
        parent, _ = view._x._guard(view._x._tree, view._window)
        attrs = view._x._guard(view._x._attributes, view._window)
        if (parent != self.display.canvas.winfo_id() or attrs is None or attrs.map_state != 2
                or (attrs.x, attrs.y, attrs.width, attrs.height)
                != (0, 0, self.display.canvas.winfo_width(), self.display.canvas.winfo_height())):
            raise RuntimeError('Chromium is not mapped at the canvas bounds')

    def note(self, name, **data):
        self.result['steps'].append({'name': name, 't_s': round(time.monotonic()-self.started, 3), **data})

    def capture(self, name, *, window=None, focus_widget=None, **details):
        window = self.root if window is None else window
        self.focus_window(window, focus_widget)
        path = self.args.output / (name + '.png')
        region = self.read_frame(path, window)
        self.note(name, file=path.name, region=region, canvas=box(self.display.canvas),
                  window='root' if window is self.root else 'dialog', tk_focus_verified=True,
                  actual_mode=self.app.settings.values['visual_mode'],
                  character=self.app.state.character, mood=self.app.state.mood.value,
                  animation=self.app.settings.values['animation'],
                  diagnostics=self.diagnostics(), **details)
        return region

    def set_size(self, size):
        self.root.attributes('-fullscreen', size == tuple(self.screen[2:]))
        width, height = size
        self.root.geometry(f'{width}x{height}+0+0')
        self.pump(4, lambda: tuple(box(self.root)[2:]) == size)
        self.pump(.4)
        actual = box(self.root)
        self.note('window-size', requested=list(size), actual=actual,
                  exact=actual[2:] == list(size))
        if actual[2:] != list(size):
            self.result['partial'] = True

    def chat(self, label):
        self.display.open_chat()
        dialog = self.display.chat_dialog
        if not dialog or not self.pump(3, dialog.window.winfo_viewable):
            raise RuntimeError('Chat dialog did not open')
        self.pump(.3)
        self.capture(f'{label}-chat', window=dialog.window, focus_widget=dialog.input)
        if self.args.osk:
            self.capture_keyboard(dialog, label)
            if dialog.closed:
                self.display.open_chat()
                dialog = self.display.chat_dialog
                self.pump(.4)
        dialog.input.delete('1.0', 'end')
        dialog.input.insert('1.0', '화면 확인 / stage capture')
        dialog.send_button.invoke()
        if not self.pump(2, lambda: self.app.chat_status == 'error'):
            raise RuntimeError('Expected offline missing-key chat error')
        self.pump(.2)
        self.capture(f'{label}-ai-error', window=dialog.window, focus_widget=dialog.input,
                     error_fixture='missing OpenAI key, rejected before network',
                     chat_status=self.app.chat_status)
        dialog.close()
        self.pump(.3)
        self.display.open_ai_settings()
        ai = self.display.ai_settings_dialog
        if ai and self.pump(3, ai.window.winfo_viewable):
            self.pump(.25)
            self.capture(f'{label}-ai-settings', window=ai.window)
            ai.close()
            self.pump(.25)
        else:
            raise RuntimeError('AI settings dialog did not open')

    def capture_keyboard(self, dialog, label):
        self.root.attributes('-fullscreen', False)
        self.pump(.4)
        dialog.toggle_keyboard()
        finished = self.pump(5, lambda: not dialog.keyboard_busy)
        if not finished or not dialog.keyboard_visible:
            dialog.close()  # Cancels a still-pending OSK open and restores after completion.
            self.note(f'{label}-osk-unavailable', toggle_completed=finished)
            self.result['partial'] = True
            return
        try:
            self.pump(.7)
            self.keyboard_frame(dialog, label, 'opened')
            if self.args.osk_review_seconds:
                print('OSK review: use only test text to switch English/Korean and check input/send visibility.',
                      flush=True)
                self.pump(self.args.osk_review_seconds)
                self.keyboard_frame(dialog, label, 'operator-review')
        finally:
            if not dialog.closed:
                dialog.toggle_keyboard()
                self.pump(5, lambda: not dialog.keyboard_busy)
                self.pump(.4)
                if dialog.keyboard_visible:
                    self.note(f'{label}-osk-hide-unconfirmed')
                    self.result['partial'] = True

    def keyboard_frame(self, dialog, label, phase):
        input_box, button_box = box(dialog.input), box(dialog.send_button)
        dialog_box = box(dialog.window)
        self.capture(f'{label}-osk-{phase}', window=dialog.window, focus_widget=dialog.input,
                     text_input=input_box, send_button=button_box, osk_show_ack=True,
                     controls_in_crop=all(contains(dialog_box, b) for b in (input_box, button_box)),
                     controls_mapped=bool(dialog.input.winfo_viewable() and dialog.send_button.winfo_viewable()),
                     occlusion_and_language='review captured pixels or live display; Tk geometry is not occlusion proof')

    def capture_ascii_pose(self, sample_ms):
        # Keep the normal product rendering path and hold the painted frame
        # while the compositor capture completes, even on a slow Pi.
        display = self.display
        if display.after_id is not None:
            self.root.after_cancel(display.after_id)
            display.after_id = None
        now = time.monotonic()
        display.start = now - sample_ms / 1000
        if self.app.state.emotion != 'neutral':
            self.app.state.emotion_start = display.start
        display.update()
        self.root.after_cancel(display.after_id)
        display.after_id = None
        self.pump(.04)
        return self.read_frame()[1]

    def video(self):
        self.set_size(self.args.sizes[0])
        self.app.event('cancel')
        self.display.touch_ui.choose('chiikawa')
        self.app.settings.update(visual_mode='ascii', animation=True)
        self.app.apply_settings()
        self.pump(.6)
        cache = getattr(self.app.renderer, 'ascii_cache', None)
        if not cache or not cache.has_idle('chiikawa'):
            self.note('ascii-video-unavailable', reason='Chiikawa idle clip absent from ASCII cache')
            self.result['partial'] = True
            return
        self.focus_window(self.root)
        frames, offsets, captured_at, phases = [], [], [], []
        capture_started = time.monotonic()
        timeline_ms = 0
        original_start = self.display.start
        try:
            for action in ('idle', 'blink', 'touch', 'hop', 'turn'):
                self.app.event('cancel')
                phase = {'phase': action, 'start_ms': round(timeline_ms)}
                if action == 'touch':
                    self.app.event('touch')
                    keys = (self.app.state.emotion, 'touch')
                else:
                    keys = (action,)
                    if action != 'idle':
                        self.app.state.react(action, time.monotonic(), 1, priority=3, duration=180)
                clip = resolve_ascii_clip(cache, 'chiikawa', keys)
                if clip is None:
                    phases.append({**phase, 'status': 'no playable cache entry'})
                    self.result['partial'] = True
                    continue
                source, name, ends = clip
                samples = clip_samples(ends, include_wrap=action in ('hop', 'turn'))
                phase.update(mood=self.app.state.mood.value, emotion=self.app.state.emotion,
                             cache_clip=name, cache_source=source, clip_duration_ms=ends[-1],
                             source_frame_count=len(ends), sampled_frame_indices=[s[2] for s in samples])
                if self.app.state.emotion != 'neutral':
                    self.app.state.emotion_until = time.monotonic() + 180
                for offset, sample, _ in samples:
                    offsets.append(round(timeline_ms + offset))
                    frame = self.capture_ascii_pose(sample)
                    if frames and frame.size != frames[0].size:
                        raise RuntimeError('App resized during ASCII video')
                    frames.append(frame)
                    captured_at.append(round((time.monotonic()-capture_started)*1000))
                # Give the captured return to the starting pose a visible hold.
                timeline_ms += ends[-1] + (ends[0] if action in ('hop', 'turn') else 0)
                phase['end_ms'] = round(timeline_ms)
                phases.append(phase)
        finally:
            self.display.start = original_start
            self.app.event('cancel')
            if self.display.after_id is None and not self.display.closed:
                self.display.update()
        if frames:
            ends = offsets[1:] + [round(timeline_ms)]
            durations = [max(1, end-begin) for begin, end in zip(offsets, ends)]
            path = self.args.output/'chiikawa-ascii.webp'
            frames[0].save(path, save_all=True, append_images=frames[1:], duration=durations,
                           format='WEBP', lossless=True, loop=0)
            self.note('ascii-video', file=path.name, timecodes_ms=offsets, duration_ms=sum(durations),
                      capture_elapsed_ms=captured_at, phases=phases, injected_state=True,
                      timing='stepped clip time captured from the live window')

    def run(self):
        from pocket_pi.hdmi_ui import TouchUI
        self.root.update_idletasks()
        self.display.touch_ui = TouchUI(self.display)
        self.display.update()
        for index, size in enumerate(self.args.sizes):
            label = f'{size[0]}x{size[1]}'
            self.set_size(size)
            self.app.settings.update(animation=True)
            self.app.event('cancel')
            self.settle_render()
            self.capture(f'{label}-idle-on')
            self.app.settings.update(animation=False)
            self.settle_render()
            self.capture(f'{label}-idle-off')
            self.app.event('menu')
            self.pump(.4)
            self.capture(f'{label}-settings', menu=self.app.menu)
            self.app.event('cancel')
            if index == 0:
                self.chat(label)
        if self.args.ascii_video:
            self.video()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--source-root', type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument('--config', type=Path, required=True)
    parser.add_argument('--personas', type=Path)
    parser.add_argument('--assets', type=Path, required=True)
    parser.add_argument('--three-d-assets', type=Path)
    parser.add_argument('--ascii-cache', type=Path)
    parser.add_argument('--output', type=Path, required=True, help='New directory for private evidence')
    parser.add_argument('--mode', choices=('2d', 'ascii', '3d'), default='2d')
    parser.add_argument('--character', choices=('chiikawa','hachiware','usagi'),
                        default='chiikawa')
    parser.add_argument('--sizes', nargs='+', type=window_size, default=[(1280,800), (960,720), (800,600)])
    parser.add_argument('--osk', action='store_true', help='Open the session OS keyboard in the first chat stage')
    parser.add_argument('--osk-review-seconds', type=int, default=0)
    parser.add_argument('--ascii-video', action='store_true')
    args = parser.parse_args(argv)
    if not 0 <= args.osk_review_seconds <= 60 or (args.osk_review_seconds and not args.osk):
        parser.error('--osk-review-seconds requires --osk and a duration of 0..60')
    if args.mode == '3d' and not args.three_d_assets:
        parser.error('--mode 3d requires --three-d-assets')
    if not sys.platform.startswith('linux') or not all(shutil.which(x) for x in ('grim', 'wlr-randr')):
        parser.error('run in a Linux Wayland desktop with grim and wlr-randr')
    args.source_root = args.source_root.resolve(strict=True)
    for name in ('config','personas','assets','three_d_assets','ascii_cache'):
        value = getattr(args, name)
        if value is not None:
            setattr(args, name, value.expanduser().resolve(strict=True))
    sys.path.insert(0, str(args.source_root/'software'))
    from PIL import Image
    from pocket_pi.app import App, ROOT, load_json
    from pocket_pi.ascii_cache import DEFAULT_CACHE
    from pocket_pi.chat_provider import ChatProviderStore, DEFAULT_OPENAI_MODEL
    from pocket_pi.display import TkDisplay
    from pocket_pi.render import Renderer
    from pocket_pi.settings import Settings

    args.output.mkdir(mode=0o700, parents=False, exist_ok=False)
    args.output = args.output.resolve()
    personas = args.personas or ROOT/'config/personas.json'
    ascii_cache = args.ascii_cache or Path(DEFAULT_CACHE).expanduser()
    result = {
        'schema': 1, 'started_utc': datetime.now(timezone.utc).isoformat(), 'status': 'failed',
        'partial': False, 'platform': platform.machine(), 'python': platform.python_version(),
        'harness_sha256': sha256(Path(__file__)), 'config_sha256': sha256(args.config),
        'personas_sha256': sha256(personas), 'ascii_index_sha256': sha256(ascii_cache/'index.json'),
        'ascii_volume_index_sha256': sha256(ascii_cache/'chiikawa-volume.json'),
        'selected_glb_sha256': sha256(args.three_d_assets/(args.character+'.glb')) if args.three_d_assets else None,
        'settings': {'character': args.character, 'mode': args.mode, 'sizes': args.sizes},
        'devices': 'disabled', 'api': 'disabled; private store contains no key',
        'steps': [],
    }
    try:
        result.update(source_identity(args.source_root))
        screen = output_size()
        result['output_size'] = screen
        cfg = load_json(args.config)
        cfg.update(voice={'enabled': False}, text_chat={'enabled': False}, peripherals={})
        with tempfile.TemporaryDirectory(prefix='pocket-pi-stage-') as directory:
            private = Path(directory)
            store = ChatProviderStore(private/'chat-private')
            store.save('openai', DEFAULT_OPENAI_MODEL)
            settings = Settings(private/'settings.json')
            settings.update(character=args.character, visual_mode=args.mode, sleep_seconds=0)
            app = App(settings, cfg, load_json(personas), Renderer(args.assets, ascii_cache=ascii_cache),
                      hardware=None, chat_store=store)
            display = None
            try:
                display = TkDisplay(app, fullscreen=args.sizes[0] == screen, size=args.sizes[0],
                                    title='Pocket Pi stage capture', three_d_assets=args.three_d_assets)
                result['tk'] = str(display.root.tk.call('info', 'patchlevel'))
                network_disabled = RuntimeError('Network AI providers are disabled in this capture')
                with patch('pocket_pi.dialogue.OpenAIResponses', side_effect=network_disabled), \
                     patch('pocket_pi.dialogue.LocalLLM', side_effect=network_disabled):
                    CaptureSession(display, args, result, screen, Image).run()
            finally:
                if display is not None:
                    display.close()
                elif not app.closed:
                    app.close()
        result['status'] = 'partial' if result['partial'] else 'captured'
    except Exception as error:
        result['error'] = str(error)
        print(f'Capture stopped: {error}', file=sys.stderr)
    finally:
        result['ended_utc'] = datetime.now(timezone.utc).isoformat()
        (args.output/'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n',
                                              encoding='utf-8')
    print(f"{result['status']}: {args.output/'result.json'}", flush=True)
    return 1 if result['status'] == 'failed' else 0


if __name__ == '__main__':
    raise SystemExit(main())
