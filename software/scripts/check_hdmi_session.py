#!/usr/bin/env python3
"""Opt-in live Tk acceptance. Requires a real local graphical session."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time


def check_display_error(display):
    """Tk callback exceptions can occur even when both close flags are set."""
    if display is not None and display.error is not None:
        raise display.error


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--assets', required=True, type=Path, help='Original character asset directory')
    parser.add_argument('--output', required=True, type=Path, help='New output directory (must not exist)')
    parser.add_argument('--capture-grim', action='store_true', help='Opt in to grim capture restricted to the app root content')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    result = {'status': 'failed', 'input': 'synthetic Tk events and widget invokes, not physical touch confirmation',
              'environment': {k: os.environ.get(k) for k in ('DISPLAY', 'WAYLAND_DISPLAY', 'XDG_RUNTIME_DIR', 'XAUTHORITY')},
              'python': sys.version, 'steps': [], 'captures': []}
    display = app = None
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    try:
        from pocket_pi.app import App, ROOT, load_json
        from pocket_pi.display import TkDisplay
        from pocket_pi.peripherals import BreadboardHardware
        from pocket_pi.render import Renderer
        from pocket_pi.settings import Settings
        if not args.assets.is_dir():
            raise ValueError('Original assets directory does not exist')
        with tempfile.TemporaryDirectory(prefix='pocket-pi-gui-settings-') as temporary:
            app = App(Settings(Path(temporary) / 'settings.json'),
                      {'peripherals': {}, 'voice': {'enabled': False}},
                      load_json(ROOT / 'config/personas.json'), Renderer(args.assets), BreadboardHardware({}))
            display = TkDisplay(app, size=(1000, 600), title='Pocket Pi GUI acceptance')
            root, canvas = display.root, display.canvas
            from pocket_pi.hdmi_ui import TouchUI
            display.touch_ui = TouchUI(display)
            display.update()

            def settle():
                deadline = time.monotonic() + .6
                while time.monotonic() < deadline:
                    root.update()
                    if display.error:
                        raise display.error
                    time.sleep(.02)

            def check(name, condition, **details):
                result['steps'].append({'name': name, 'passed': bool(condition), **details})
                if not condition:
                    raise AssertionError(name)

            def click(x, y, closing=False):
                viewport = display.viewport
                px, py = viewport.x + int(x * viewport.width / 320), viewport.y + int(y * viewport.height / 240)
                canvas.event_generate('<ButtonPress-1>', x=px, y=py)
                canvas.event_generate('<ButtonRelease-1>', x=px, y=py)
                if not closing:
                    settle()

            def capture(name):
                if not args.capture_grim:
                    return
                record = {'name': name, 'status': 'failed'}
                result['captures'].append(record)
                try:
                    if not shutil.which('grim'):
                        raise RuntimeError('grim is not installed')
                    # X11/Tk and compositor coordinates can differ with scaling.
                    # Refuse capture unless output scale/transform are verified.
                    if not shutil.which('wlr-randr'):
                        raise RuntimeError('wlr-randr is required to verify capture coordinates')
                    outputs = json.loads(subprocess.check_output(['wlr-randr', '--json'], text=True, timeout=5))
                    enabled = [o for o in outputs if o.get('enabled')]
                    if len(enabled) != 1 or enabled[0].get('scale') != 1 or enabled[0].get('transform') != 'normal' or enabled[0].get('position') != {'x': 0, 'y': 0}:
                        raise RuntimeError('Capture requires one unscaled, unrotated output at origin')
                    root.lift()
                    settle()
                    root.focus_force()
                    settle()
                    if root.focus_displayof() is None:
                        raise RuntimeError('App focus could not be confirmed')
                    x, y, w, h = root.winfo_rootx(), root.winfo_rooty(), root.winfo_width(), root.winfo_height()
                    if x < 0 or y < 0 or x+w > root.winfo_screenwidth() or y+h > root.winfo_screenheight():
                        raise RuntimeError('Root content is outside screen bounds')
                    region = f'{x},{y} {w}x{h}'
                    subprocess.run(['grim', '-g', region, str(args.output / f'{name}.png')], check=True, timeout=10, capture_output=True)
                    record.update(status='captured', region=region)
                except Exception as exc:
                    record['error'] = str(exc)
                    raise RuntimeError('Requested app-root-region capture failed: ' + str(exc)) from exc

            settle()
            v = display.viewport
            check('1000x600 letterbox', (canvas.winfo_width(), canvas.winfo_height()) == (1000, 600) and (v.x, v.y, v.width, v.height) == (100, 0, 800, 600),
                  canvas=[canvas.winfo_width(), canvas.winfo_height()], viewport=vars(v))
            capture('initial')
            root.focus_force()
            root.event_generate('<KeyPress-m>')
            settle()
            check('menu opens', app.menu)
            capture('menu')
            before = app.state.character
            click(160, 50)
            check('character menu input', app.state.character != before, before=before, after=app.state.character)
            click(60, 18)
            check('menu closes', not app.menu)
            root.event_generate('<F11>')
            settle()
            check('F11 fullscreen', bool(root.attributes('-fullscreen')))
            ui = display.touch_ui
            check('fullscreen root matches screen',
                  (root.winfo_width(), root.winfo_height()) == (root.winfo_screenwidth(), root.winfo_screenheight()),
                  root=[root.winfo_width(), root.winfo_height()], screen=[root.winfo_screenwidth(), root.winfo_screenheight()])
            check('native wide active', ui.active)
            from pocket_pi.display import Viewport
            from pocket_pi.hdmi_ui import layout
            geometry = layout(root.winfo_width(), root.winfo_height())
            check('scene letterbox', display.viewport == Viewport.fit(*geometry['scene'][2:]),
                  viewport=vars(display.viewport), scene=list(geometry['scene']))

            def descendants(widget):
                for child in widget.winfo_children():
                    yield child
                    yield from descendants(child)

            def native_button(text, closing=False):
                buttons = [w for w in descendants(root) if w.winfo_class() == 'Button' and w.winfo_ismapped() and w.cget('text') == text]
                check('native button available: ' + text, len(buttons) == 1)
                buttons[0].invoke()
                if not closing:
                    settle()

            def boundaries(name):
                frames = {'header': ui.header, 'panel': ui.panel, 'caption': ui.caption, 'scene': canvas}
                boxes = {}
                for key, widget in frames.items():
                    x, y, w, h = widget.winfo_x(), widget.winfo_y(), widget.winfo_width(), widget.winfo_height()
                    boxes[key] = [x, y, w, h]
                    check(name + ' frame ' + key, (x,y,w,h) == layout(root.winfo_width(), root.winfo_height())[key]
                          and x >= 0 and y >= 0 and x+w <= root.winfo_width() and y+h <= root.winfo_height())
                buttons = [w for w in descendants(root) if w.winfo_class() == 'Button' and w.winfo_ismapped()]
                from tkinter.font import Font
                details = []
                for button in buttons:
                    x, y = button.winfo_rootx()-root.winfo_rootx(), button.winfo_rooty()-root.winfo_rooty()
                    w, h = button.winfo_width(), button.winfo_height()
                    size = abs(Font(root=root, font=button.cget('font')).actual('size'))
                    details.append({'text': button.cget('text'), 'box': [x,y,w,h], 'font_size': size})
                    check(name + ' button bounds/height/font: ' + button.cget('text'),
                          h >= 56 and size >= 16 and x >= 0 and y >= 0 and x+w <= root.winfo_width() and y+h <= root.winfo_height())
                result['steps'].append({'name': name + ' geometry', 'passed': True, 'frames': boxes, 'buttons': details})

            boundaries('native home')
            capture('fullscreen-native')
            before = app.state.character
            chosen = next(key for key in ui.buttons if key != before)
            ui.buttons[chosen].invoke()
            settle()
            check('native character selection', app.state.character == chosen, before=before, after=app.state.character)
            native_button('설정 열기')
            check('native menu opens', app.menu)
            pages = (len(app.menu_keys)+5)//6
            for page in range(pages):
                check('native settings page ' + str(page), ui.settings_page == page)
                boundaries('settings page ' + str(page))
                capture('native-settings-' + str(page))
                if page + 1 < pages:
                    native_button('다음 설정  →')
            native_button('설정 닫기')
            check('native menu closes', not app.menu)
            root.event_generate('<Escape>')
            settle()
            check('Escape exits fullscreen', not bool(root.attributes('-fullscreen')))
            root.geometry('1000x600')
            settle()
            check('large to compact resize', not ui.active and (canvas.winfo_width(), canvas.winfo_height()) == (1000,600)
                  and display.viewport == Viewport.fit(1000,600))
            capture('compact-resized')
            root.event_generate('<F11>')
            settle()
            check('native wide restored', ui.active)
            native_button('설정 열기')
            # The native menu retains its last page across open/close.
            for _ in range(pages):
                if 'windowed' in ui.buttons:
                    break
                native_button('다음 설정  →')
            check('native WINDOWED available', 'windowed' in ui.buttons)
            ui.buttons['windowed'].invoke()
            settle()
            check('native WINDOWED exits fullscreen', not bool(root.attributes('-fullscreen')))
            root.event_generate('<F11>')
            settle()
            check('native QUIT available', ui.active and 'quit_app' in ui.buttons)
            ui.buttons['quit_app'].invoke()
            # The Tk root has been destroyed: do not pump events after QUIT.
            check_display_error(display)
            check('close cleanup', display.closed and app.closed)
            result['status'] = 'passed'
    except Exception as exc:
        result['error'] = f'{type(exc).__name__}: {exc}'
    finally:
        try:
            if display is not None:
                display.close()
            elif app is not None:
                app.close()
            check_display_error(display)
        except Exception as exc:
            result['cleanup_error'] = str(exc)
            result['status'] = 'failed'
        (args.output / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))
    return 0 if result['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
