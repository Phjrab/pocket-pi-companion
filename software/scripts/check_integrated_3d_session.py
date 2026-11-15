#!/usr/bin/env python3
"""Opt-in Pi acceptance with disposable settings and synthetic local dialogue only."""
import argparse
import ctypes
import ctypes.util
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('assets', 'three-d-assets', 'config', 'output'):
        parser.add_argument('--'+name, type=Path, required=True)
    parser.add_argument('--skip-llm', action='store_true')
    parser.add_argument('--server', type=Path)
    parser.add_argument('--model', type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from pocket_pi.app import App, ROOT, load_json
    from pocket_pi.chat_provider import ChatProviderStore
    from pocket_pi.display import TkDisplay
    from pocket_pi.hdmi_ui import TouchUI
    from pocket_pi.render import Renderer
    from pocket_pi.settings import Settings
    from pocket_pi.state import CHARACTERS
    result = {'status':'failed', 'checks':[], 'rendering':[], 'llm':[], 'captures':[],
              'input':'Tk controls and XTest mouse injection; not user physical touch',
              'audio':'not tested', 'sensors':'disabled', 'api':'no external API requests'}
    display = None
    owned_processes = []
    model_process = None
    launcher = None

    def check(name, condition, **details):
        result['checks'].append({'name':name, 'passed':bool(condition), **details})
        if not condition: raise AssertionError(name)

    def capture(name):
        path=args.output/(name+'.png')
        subprocess.run(['grim',str(path)],check=True,timeout=10,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
        result['captures'].append(path.name)

    try:
        if not args.skip_llm:
            if not args.server or not args.model:
                raise ValueError('--server and --model are required for isolated LLM acceptance')
            spec=importlib.util.spec_from_file_location('local_chat_launcher',Path(__file__).with_name('run_local_chat.py'))
            launcher=importlib.util.module_from_spec(spec);spec.loader.exec_module(launcher)
            args.settings=args.output/'unused-settings.json'
            launcher.validate(args);launcher.require_free_port()
            model_process=subprocess.Popen([str(args.server),'-m',str(args.model),'--host','127.0.0.1','--port','18080',
                '--alias','local','-ngl','0','-t','3','-tb','3','-c','2048','-np','1','--jinja',
                '--chat-template-kwargs','{"enable_thinking":false}','--no-webui'],stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                env=dict(os.environ,HF_HUB_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1'))
            launcher.ready(model_process)
        with tempfile.TemporaryDirectory(prefix='pocket-3d-acceptance-') as directory:
            private=Path(directory)
            store=ChatProviderStore(private/'chat-private')
            settings=Settings(private/'settings.json');settings.update(sleep_seconds=0)
            def create():
                app=App(Settings(settings.path),load_json(args.config),load_json(ROOT/'config/personas.json'),Renderer(args.assets),chat_store=store)
                view=TkDisplay(app,fullscreen=True,size=(1280,800),title='Pocket Pi 3D acceptance',three_d_assets=args.three_d_assets)
                view.root.update_idletasks();view.touch_ui=TouchUI(view);view.update()
                return view
            display=create();app=display.app

            def pump(seconds=.3, until=None):
                end=time.monotonic()+seconds
                while time.monotonic()<end:
                    display.root.update()
                    if display.error:raise display.error
                    if until and until():return True
                    time.sleep(.003)
                return bool(until and until())
            def diagnostic():
                return (display.three_d.diagnostics if display.three_d else None) or {}
            def ready(character=None):
                return bool(display.three_d and display.three_d.ready and diagnostic().get('character')==(character or app.state.character)
                            and diagnostic().get('renderSize')==[display.canvas.winfo_width(),display.canvas.winfo_height()])
            def embedding(label, visible=True):
                view=display.three_d;x=view._x
                parent,_=x._guard(x._tree,view._window)
                attrs=x._guard(x._attributes,view._window)
                check(label+' actual canvas child',parent==display.canvas.winfo_id(),window=view._window,parent=parent,canvas=display.canvas.winfo_id())
                check(label+' actual bounds',attrs.x==0 and attrs.y==0 and attrs.width==display.canvas.winfo_width() and attrs.height==display.canvas.winfo_height(),
                      bounds=[attrs.x,attrs.y,attrs.width,attrs.height],canvas_size=[display.canvas.winfo_width(),display.canvas.winfo_height()])
                check(label+' actual mapping',(attrs.map_state==2)==visible,map_state=attrs.map_state)
            def wait_ready():
                check('3D ready',pump(15,ready),notice=display.visual_notice)
                embedding('ready')
                process=display.three_d._process
                if process not in owned_processes:owned_processes.append(process)
            def switch():
                app.menu=True;app.selected=app.menu_keys.index('visual_mode')
                display.touch_ui.refresh(display.root.winfo_width(),display.root.winfo_height())
                display.touch_ui.buttons['visual_mode'].invoke();pump(.1)
                app.event('cancel')

            pump(1);check('legacy starts in 2D',app.settings.values['visual_mode']=='2d')
            switch();wait_ready();capture('initial-3d')
            for character in CHARACTERS:
                display.touch_ui.choose(character);wait_ready();pump(2)
                before=diagnostic();pump(2);after=diagnostic()
                check('rendering '+character,after.get('frames',0)>before.get('frames',0),diagnostics=after)
                result['rendering'].append(after);capture(character)
            app.settings.update(animation=False);pump(2)
            check('animation off zero pose',diagnostic().get('animation') is False and diagnostic().get('animationTime')==0,diagnostics=diagnostic())
            app.settings.update(animation=True);pump(2)
            check('animation resumes',diagnostic().get('animation') is True and diagnostic().get('animationTime',0)>0)
            for motion in ('wave','hop'):
                app.settings.update(three_d_favorites={app.state.character:motion});app.event('cancel');app.event('favorite')
                check(motion+' clip',pump(3,lambda:diagnostic().get('clip')==motion.title()),diagnostics=diagnostic())
                capture(motion)
            app.event('cancel');app.settings.update(sleep_seconds=30);app.last_input=time.monotonic()-31
            check('sleep clip',pump(3,lambda:diagnostic().get('clip')=='Sleep'))
            view=display.three_d
            xlib=view._x.x;connection=view._x.d
            xtst=ctypes.CDLL(ctypes.util.find_library('Xtst'))
            xtst.XTestFakeMotionEvent.argtypes=[ctypes.c_void_p,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_ulong]
            xtst.XTestFakeButtonEvent.argtypes=[ctypes.c_void_p,ctypes.c_uint,ctypes.c_int,ctypes.c_ulong]
            x=display.canvas.winfo_rootx()+display.canvas.winfo_width()//2
            y=display.canvas.winfo_rooty()+display.canvas.winfo_height()//2
            xtst.XTestFakeMotionEvent(connection,-1,x,y,0);xtst.XTestFakeButtonEvent(connection,1,1,0);xtst.XTestFakeButtonEvent(connection,1,0,0);xlib.XFlush(connection)
            check('browser pointer wakes app',pump(3,lambda:not app.sleeping))
            app.settings.update(sleep_seconds=0)
            for width,height in ((960,720),(800,600),(1280,800)):
                display.root.attributes('-fullscreen',False);display.root.geometry(f'{width}x{height}+0+0');pump(2)
                check('window size',display.root.winfo_width()==width and display.root.winfo_height()==height,size=[width,height])
                check('3D resize',pump(3,ready),diagnostics=diagnostic());embedding('resize')
                app.event('menu');pump(.4)
                check('compact menu hides child' if width==800 else 'native menu keeps child',display.three_d._visible==(width!=800))
                embedding('menu',visible=width!=800)
                capture(f'menu-{width}');app.event('cancel');pump(.4)
            display.root.attributes('-fullscreen',True);pump(1)
            app.start_clean(time.monotonic());pump(.4)
            check('cleaning uses 2D',not display.three_d._visible and app.clean_until>0)
            app.event('cancel');pump(2);check('cleaning cancel restores 3D',display.three_d._visible)
            if not args.skip_llm:
                for character in CHARACTERS:
                    display.touch_ui.choose(character);wait_ready();pump(.5)
                    start=time.monotonic();before=diagnostic().get('frames',0)
                    check('local submit '+character,app.submit_text('안녕! 오늘 함께 할 작은 일 한 가지를 짧게 말해줘.'))
                    samples=[];last=0
                    while app.chat_status=='thinking' and time.monotonic()-start<95:
                        pump(.1)
                        d=diagnostic()
                        if d and d.get('frames')!=last:samples.append(d);last=d.get('frames')
                    elapsed=time.monotonic()-start
                    row={'character':character,'seconds':round(elapsed,3),'status':app.chat_status,
                         'render_samples':samples,'reply':app.chat_reply,'error':app.chat_error}
                    result['llm'].append(row)
                    check('local response '+character,app.chat_status=='ready' and bool(app.chat_reply),seconds=row['seconds'],error=app.chat_error)
                    check('3D continues during LLM '+character,any(d.get('frames',0)>before and d.get('fps',0)>0 for d in samples))
                app.event('cancel');display.open_chat();pump(.5)
                dialog=display.chat_dialog;dialog.input.insert('1.0','테스트 입력');dialog.input.focus_set();pump(.2)
                check('native input focus',dialog.window.focus_get() is dialog.input)
                dialog.toggle_keyboard();pump(6,lambda:not dialog.keyboard_busy);pump(.7)
                check('keyboard visible',dialog.keyboard_visible)
                check('input and send inside dialog',all(w.winfo_rooty()+w.winfo_height()<=dialog.window.winfo_rooty()+dialog.window.winfo_height() for w in (dialog.input,dialog.send_button)))
                capture('chat-keyboard-3d');dialog.toggle_keyboard();pump(6,lambda:not dialog.keyboard_busy);dialog.close();pump(.5)
                app.event('cancel');before=app.memories[app.state.character].snapshot()
                check('cancel request submitted',app.submit_text('다른 작은 일을 알려줘.'));pump(.15);start=time.monotonic();app.cancel()
                check('request cancelled promptly',pump(2,lambda:not app.thread.is_alive()),seconds=time.monotonic()-start)
                pump(.2);check('cancelled reply not committed',app.memories[app.state.character].snapshot()==before)
                app.config['text_chat']['timeout']=.05
                check('deadline request submitted',app.submit_text('새로운 질문입니다. 짧게 답해주세요.'))
                check('deadline reported',pump(2,lambda:app.chat_status=='error'),status=app.chat_status)
                app.config['text_chat']['timeout']=90;app.event('cancel')
            saved_character=app.state.character;display.close();display=create();app=display.app;wait_ready()
            check('restart restores mode and character',app.settings.values['visual_mode']=='3d' and app.state.character==saved_character)
            for index in range(3):
                switch();pump(.3);check('2D switch closes view',display.three_d is None)
                switch();wait_ready()
            failed_process=display.three_d._process;failed_process.terminate()
            check('browser crash falls back',pump(5,lambda:app.settings.values['visual_mode']=='2d'),notice=display.visual_notice)
            switch();wait_ready();capture('recovered-3d')
            result['status']='passed'
    except BaseException as exc:
        result['error']=f'{type(exc).__name__}: {exc}'
        if display and not display.closed:
            try:capture('failure')
            except Exception:pass
    finally:
        if display:display.close()
        if model_process is not None:launcher.stop(model_process)
        for process in owned_processes:
            try:process.wait(timeout=4)
            except subprocess.TimeoutExpired:result['status']='failed';result['error']='owned Chromium remained after close'
        result['browser_cleanup']=all(p.poll() is not None for p in owned_processes)
        (args.output/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'status':result['status'],'checks':len(result['checks']),'error':result.get('error')},ensure_ascii=False))
    return int(result['status']!='passed')


if __name__=='__main__':raise SystemExit(main())
