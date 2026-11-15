#!/usr/bin/env python3
"""Live Pi 2D acceptance and delivered Tk frame cadence, no AI/audio/GPIO."""
import argparse
import json
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from tkinter.font import Font
    from pocket_pi.app import App, ROOT, load_json
    from pocket_pi.chat_provider import ChatProviderStore
    from pocket_pi.display import TkDisplay
    from pocket_pi.hdmi_ui import TouchUI
    from pocket_pi.render import Renderer
    from pocket_pi.settings import Settings
    from pocket_pi.state import CHARACTERS
    assets = ROOT.parent/'assets/private_characters'
    if not all((assets/character/'animation.json').is_file() for character in CHARACTERS):
        raise ValueError('Original five-character asset directory is incomplete')
    result = {'status': 'failed', 'input': 'Tk button invoke; physical touch needs separate user acceptance',
              'frames': [], 'checks': [], 'captures': []}
    display = None
    try:
        with tempfile.TemporaryDirectory(prefix='pocket-five-gui-') as directory:
            path = Path(directory)
            store = ChatProviderStore(path/'private')
            settings = Settings(path/'settings.json')
            settings.update(sleep_seconds=0)
            app = App(settings, load_json(ROOT/'config/hdmi-local-chat.json'),
                      load_json(ROOT/'config/personas.json'), Renderer(assets), chat_store=store)
            display = TkDisplay(app, fullscreen=True, size=(1280, 800), title='Pocket Pi five-character verification')
            root = display.root
            ui = display.touch_ui = TouchUI(display)
            timestamps = []
            update = display.update

            def measured_update():
                update()
                timestamps.append(time.monotonic())

            display.update = measured_update
            display.update()

            def pump(seconds=.3):
                end = time.monotonic() + seconds
                while time.monotonic() < end:
                    root.update()
                    if display.error:
                        raise display.error
                    time.sleep(.002)

            def check(name, passed, **details):
                result['checks'].append({'name': name, 'passed': bool(passed), **details})
                if not passed:
                    raise AssertionError(name)

            def buttons(widget):
                for child in widget.winfo_children():
                    if child.winfo_class() == 'Button':
                        yield child
                    yield from buttons(child)

            def visible_controls(label):
                for button in buttons(ui.panel):
                    x, y = button.winfo_rootx()-ui.panel.winfo_rootx(), button.winfo_rooty()-ui.panel.winfo_rooty()
                    w, h = button.winfo_width(), button.winfo_height()
                    check(label+': '+button.cget('text'), button.winfo_ismapped() and h >= 56 and x >= 0 and y >= 0
                          and x+w <= ui.panel.winfo_width() and y+h <= ui.panel.winfo_height(), box=[x,y,w,h])
                if not app.menu:
                    for character in CHARACTERS:
                        button = ui.buttons[character]
                        check(label+' label fits '+character,
                              Font(font=button.cget('font')).measure(button.cget('text'))+16 <= button.winfo_width())

            def capture(name):
                outputs = json.loads(subprocess.check_output(['wlr-randr', '--json'], text=True, timeout=5))
                enabled = [o for o in outputs if o.get('enabled')]
                check('capture coordinates', len(enabled) == 1 and enabled[0]['scale'] == 1
                      and enabled[0]['transform'] == 'normal' and enabled[0]['position'] == {'x':0, 'y':0})
                root.lift(); root.focus_force(); pump(.2)
                x,y,w,h = root.winfo_rootx(),root.winfo_rooty(),root.winfo_width(),root.winfo_height()
                check('capture bounds', root.focus_displayof() is not None and x >= 0 and y >= 0
                      and x+w <= root.winfo_screenwidth() and y+h <= root.winfo_screenheight())
                subprocess.run(['grim', '-g', f'{x},{y} {w}x{h}', str(args.output/(name+'.png'))], check=True, timeout=10)
                result['captures'].append(name+'.png')

            pump(1)
            for width,height in [(1280,800),(960,720)]:
                if width == 960:
                    root.attributes('-fullscreen', False)
                    root.geometry('960x720+0+0')
                    pump(1)
                check('actual window size', (root.winfo_width(),root.winfo_height()) == (width,height), size=[width,height])
                check('native UI active', ui.active)
                for character in CHARACTERS:
                    ui.buttons[character].invoke(); pump(.4)
                    check('chosen '+character, app.state.character == character)
                    restored = App(Settings(settings.path), {}, {}, Renderer(assets), chat_store=store)
                    try:
                        check('restored '+character, restored.state.character == character)
                    finally:
                        restored.close()
                    visible_controls(f'{width} {character}')
                    if width == 1280:
                        pump(1)
                        timestamps.clear(); started=time.monotonic(); pump(5)
                        intervals=[(b-a)*1000 for a,b in zip(timestamps,timestamps[1:])]
                        result['frames'].append({'character':character,'seconds':time.monotonic()-started,
                            'frames':len(timestamps),'fps':(len(timestamps)-1)/(timestamps[-1]-timestamps[0]),
                            'interval_p50_ms':statistics.median(intervals),
                            'interval_p95_ms':sorted(intervals)[int((len(intervals)-1)*.95)],
                            'note':'Tk delivered update cadence; includes intentional 50ms timer, not GPU capability'})
                        capture(character)
                app.event('menu'); pump()
                for page in range((len(app.menu_keys)+5)//6):
                    app.selected=page*6; pump()
                    visible_controls(f'{width} settings {page}')
                capture(f'settings-{width}')
                app.event('cancel'); pump()
                if width == 960:
                    capture('native-960x720')
            result['status'] = 'passed'
    except BaseException as exc:
        result['error'] = f'{type(exc).__name__}: {exc}'
    finally:
        if display is not None:
            display.close()
        (args.output/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'status':result['status'],'checks':len(result['checks']),'error':result.get('error')}))
    return 0 if result['status']=='passed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
