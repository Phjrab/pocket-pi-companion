#!/usr/bin/env python3
"""Opt-in Pi GUI/local-model acceptance; never calls the OpenAI service.

Uses disposable settings and a synthetic credential. Only fixed test dialogue
and app-region captures are written to the explicitly new output directory.
"""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('server', 'model', 'config', 'assets', 'output'):
        parser.add_argument('--'+name, required=True, type=Path)
    parser.add_argument('--capture-grim', action='store_true')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from pocket_pi.app import App, ROOT, load_json
    from pocket_pi.chat_provider import ChatProviderStore
    from pocket_pi.display import TkDisplay
    from pocket_pi.hdmi_ui import TouchUI
    from pocket_pi.render import Renderer
    from pocket_pi.settings import Settings
    spec = importlib.util.spec_from_file_location('chat_launcher', Path(__file__).with_name('run_local_chat.py'))
    launcher = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(launcher)
    result = {'status': 'failed', 'input': 'synthetic Tk input, not physical touch',
              'openai': 'mocked: no external request', 'steps': [], 'captures': []}

    def check(name, condition, **details):
        result['steps'].append({'name': name, 'passed': bool(condition), **details})
        if not condition:
            raise AssertionError(name)

    with tempfile.TemporaryDirectory(prefix='pocket-chat-acceptance-') as temporary:
        private = Path(temporary)
        args.settings = private/'settings.json'
        args.fullscreen, args.window_size = True, '1280x800'
        store = ChatProviderStore(private/'chat-private')

        def exercise(_argv):
            app = display = None
            try:
                app = App(Settings(args.settings), load_json(args.config),
                          load_json(ROOT/'config/personas.json'), Renderer(args.assets), chat_store=store)
                app.settings.update(sleep_seconds=0)
                app.apply_settings()
                display = TkDisplay(app, fullscreen=True, size=(1280,800), title='Pocket Pi chat acceptance')
                root = display.root
                root.update_idletasks()
                display.touch_ui = TouchUI(display)
                display.update()

                def pump(seconds=.3, until=None):
                    end = time.monotonic()+seconds
                    while time.monotonic()<end:
                        root.update()
                        if display.error:
                            raise display.error
                        if until is not None and until():
                            return
                        time.sleep(.02)
                    if until is not None:
                        raise TimeoutError('GUI condition deadline')

                def capture(name, window):
                    if not args.capture_grim:
                        return
                    outputs = json.loads(subprocess.check_output(['wlr-randr','--json'], text=True, timeout=5))
                    enabled = [o for o in outputs if o.get('enabled')]
                    if len(enabled)!=1 or enabled[0].get('scale')!=1 or enabled[0].get('transform')!='normal' or enabled[0].get('position')!={'x':0,'y':0}:
                        raise RuntimeError('Capture requires one unscaled output at origin')
                    window.lift();window.focus_force();pump()
                    x,y,w,h = window.winfo_rootx(),window.winfo_rooty(),window.winfo_width(),window.winfo_height()
                    check(name+' capture inside display', x>=0 and y>=0 and x+w<=window.winfo_screenwidth() and y+h<=window.winfo_screenheight())
                    region=f'{x},{y} {w}x{h}'
                    subprocess.run(['grim','-g',region,str(args.output/(name+'.png'))],check=True,timeout=10,capture_output=True)
                    result['captures'].append({'name':name,'region':region})

                def controls_inside(dialog):
                    controls=[dialog.input, dialog.send_button] if hasattr(dialog,'send_button') else [dialog.model,dialog.key]
                    controls += [c for p in dialog.window.winfo_children() for c in p.winfo_children() if c.winfo_class()=='Button']
                    # OSK may overlay a Toplevel without resizing it. Root is
                    # constrained by the compositor's available work area.
                    bottom=min(dialog.window.winfo_rooty()+dialog.window.winfo_height(),
                               root.winfo_rooty()+root.winfo_height())
                    return all(w.winfo_ismapped() and w.winfo_rooty()>=dialog.window.winfo_rooty() and
                               w.winfo_rooty()+w.winfo_height()<=bottom
                               for w in controls)

                pump();display.open_chat();pump()
                dialog=display.chat_dialog
                check('local chat dialog', app.chat_provider=='local' and dialog.window.winfo_exists())
                start=time.monotonic()
                dialog.input.insert('1.0','안녕! 오늘 할 수 있는 작은 일 하나를 한국어로 짧게 추천해 줘.')
                dialog.send_button.invoke()
                check('nonblocking send', app.chat_status=='thinking' and time.monotonic()-start<1)
                pump(95,lambda:app.chat_status!='thinking')
                check('real local response',app.chat_status=='ready' and bool(app.chat_reply),seconds=round(time.monotonic()-start,3),reply=app.chat_reply)
                check('completed memory',len(app.memories[app.state.character].snapshot())==2)
                capture('local-reply',dialog.window)
                dialog.toggle_keyboard()
                pump(5,lambda:not dialog.keyboard_busy)
                pump(.8)
                check('session keyboard opened',dialog.keyboard_visible)
                check('chat and scene share the keyboard work area',
                      dialog.window.winfo_width() < root.winfo_width() and
                      display.canvas.winfo_rootx() + display.canvas.winfo_width() <= dialog.window.winfo_rootx(),
                      window=[dialog.window.winfo_rootx(),dialog.window.winfo_rooty(),dialog.window.winfo_width(),dialog.window.winfo_height()])
                check('chat controls visible with keyboard',controls_inside(dialog),window=[dialog.window.winfo_width(),dialog.window.winfo_height()])
                capture('chat-with-keyboard',dialog.window)
                dialog.toggle_keyboard();pump(5,lambda:not dialog.keyboard_busy);pump(.4)
                before=app.memories[app.state.character].snapshot()
                dialog.input.insert('1.0','이번에는 조금 더 자세히 알려줘.')
                dialog.send();dialog.cancel()
                pump(5,lambda:not app.thread.is_alive());pump()
                check('cancel discards local answer',app.chat_status=='cancelled' and app.memories[app.state.character].snapshot()==before)
                dialog.close()
                display.open_ai_settings();pump()
                form=display.ai_settings_dialog
                check('key masked',bool(form.key.cget('show')))
                form.select_provider('openai')
                form.key.insert(0,'synthetic-invalid-key-for-offline-test')
                form.save();pump()
                check('OpenAI selection and private key save',app.chat_provider=='openai' and app.api_key_registered)
                check('provider switch clears local history',not any(m.snapshot() for m in app.memories.values()))
                check('key input cleared after save',form.key.get()=='')
                check('private file permissions', (store.directory.stat().st_mode&0o777)==0o700 and all((p.stat().st_mode&0o777)==0o600 for p in store.directory.iterdir()))
                capture('openai-settings-no-key-visible',form.window)
                form.toggle_keyboard();pump(5,lambda:not form.keyboard_busy);pump(.8)
                check('settings uses compositor work area with keyboard',bool(form.window.attributes('-zoomed')) and
                      form.window.winfo_height()<root.winfo_screenheight()/2)
                check('settings controls visible with keyboard',controls_inside(form),window=[form.window.winfo_width(),form.window.winfo_height()])
                capture('settings-with-keyboard',form.window)
                form.toggle_keyboard();pump(5,lambda:not form.keyboard_busy);pump(.4)
                form.remove_key();pump()
                check('key removed',not app.api_key_registered and not (store.directory/'openai-key.json').exists())
                form.select_provider('local');form.save();pump();form.close()
                check('local provider restored',app.chat_provider=='local' and app.text_chat_enabled)
                display.close()
                check('app cleanup',app.closed and display.closed and display.error is None)
            finally:
                if display is not None:display.close()
                elif app is not None:app.close()

        try:
            with patch('pocket_pi.chat_provider.OpenAIResponses.reply',side_effect=AssertionError('External API forbidden in acceptance')) as cloud:
                launcher.run(args,exercise)
                check('no external API request',cloud.call_count==0)
            with socket.socket() as connection:
                connection.settimeout(1)
                check('owned model server stopped',connection.connect_ex(('127.0.0.1',18080))!=0)
            result['status']='passed'
        except Exception as exc:
            result['error']=type(exc).__name__+': '+str(exc)
    (args.output/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'status':result['status'],'checks':len(result['steps']),'error':result.get('error')}))
    return 0 if result['status']=='passed' else 1


if __name__=='__main__':
    raise SystemExit(main())
