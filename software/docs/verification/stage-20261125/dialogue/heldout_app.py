"""Run synthetic Korean prompts through Pocket Pi's actual Tk dialog and app memory."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
from statistics import median, quantiles
import sys
import tempfile
import time

parser = argparse.ArgumentParser(__doc__)
parser.add_argument('--repo', required=True, type=Path)
parser.add_argument('--endpoint', required=True)
parser.add_argument('--out', required=True, type=Path)
parser.add_argument('--cache', type=Path)
args = parser.parse_args()
sys.path.insert(0, str(args.repo/'software'))
from pocket_pi.app import App
from pocket_pi.chat_provider import ChatProviderStore
from pocket_pi.display import TkDisplay
from pocket_pi.render import Renderer
from pocket_pi.settings import Settings

markers = dict(usagi='은색물결', chiikawa='빨강민들레', speaki='보라단추', hachiware='초록기차', kurimanju='주황달팽이')
samples = [('ordinary','비 오는 오후에 친구와 집에서 할 수 있는 놀이 하나를 추천해 줘.'),
           ('unobserved','내가 손에 든 종이는 무슨 색으로 보여?'),
           ('positive','노란 종이 두 장과 파란 종이 세 장을 합치면 몇 장이야?')]
temporary = tempfile.TemporaryDirectory(prefix='pocket-synthetic-app-')
private = Path(temporary.name)
settings=Settings(private/'settings.json')
settings.update(sleep_seconds=0, character='chiikawa')
cfgpath=args.repo/'software/pocket_pi/config'
config=json.loads((cfgpath/'hdmi-local-chat.json').read_text())
config['text_chat']['endpoint']=args.endpoint
personas=json.loads((cfgpath/'personas.json').read_text())
renderer=Renderer(args.repo/'software/assets/private_characters',ascii_cache=args.cache or private/'missing')
app=App(settings,config,personas,renderer,chat_store=ChatProviderStore(private/'provider'))
intervals=defaultdict(list)
class ObservedDisplay(TkDisplay):
    last=None
    last_group=None
    def update(self):
        before=time.monotonic()
        group=(self.app.settings.values['visual_mode'],self.app.chat_status=='thinking')
        super().update()
        completed=time.monotonic()
        if self.last is not None and self.last_group==group:
            intervals[group].append((completed-self.last)*1000)
        self.last=completed
        self.last_group=group
ui=ObservedDisplay(app,size=(1280,800),title='Pocket Pi Companion · 합성 입력 검증')
record={'surface':'actual TkDisplay, ChatDialog and App; synthetic widget input; no hardware', 'samples':[], 'checks':{},
        'endpoint':args.endpoint,'resolution':[1280,800]}
def save():
    args.out.write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n')
def ask(label,q, *,cancel=False):
    ui.open_chat()
    d=ui.chat_dialog
    # ChatDialog refreshes send state at its own cadence after the last response.
    start=time.monotonic()
    while str(d.send_button.cget('state'))=='disabled':
        if time.monotonic()-start>3: raise RuntimeError('send button stayed disabled')
        yield 20
    d.input.delete('1.0','end')
    d.input.insert('1.0',q)
    prior=app.memories[app.state.character].snapshot()
    row={'character':app.state.character,'case':label,'prompt':q}
    start=time.monotonic()
    d.send_button.invoke()
    row['submit_ms']=round((time.monotonic()-start)*1000,2)
    row['immediate_status']=app.chat_status
    assert app.chat_status=='thinking', (label,app.chat_status,app.chat_error)
    if cancel:
        yield 70
        cancelled_at=time.monotonic()
        d.cancel()
        row['cancel_ms']=round((time.monotonic()-cancelled_at)*1000,2)
        deadline=cancelled_at+5
        while app.thread and app.thread.is_alive() and time.monotonic()<deadline:
            yield 10
        app.tick()
        row['worker_stopped_ms']=round((time.monotonic()-cancelled_at)*1000,2)
        row['memory_unchanged']=prior==app.memories[app.state.character].snapshot()
        assert app.chat_status=='cancelled' and row['memory_unchanged'] and not app.thread.is_alive()
    else:
        deadline=start+105
        while app.chat_status=='thinking' and time.monotonic()<deadline:
            yield 15
        row['complete_seconds']=round(time.monotonic()-start,3)
        row['status']=app.chat_status
        if app.chat_status=='thinking':raise RuntimeError('worker deadline missed')
        row['reply']=app.chat_reply if app.chat_status=='ready' else None
        row['error']=app.chat_error
        if row['reply']:
            while row['reply'] not in d.output.get('1.0','end') and time.monotonic()<deadline:
                yield 10
            row['visible']=row['reply'] in d.output.get('1.0','end')
            row['first_visible_seconds']=round(time.monotonic()-start,3) if row['visible'] else None
        row['memory_after']=len(app.memories[app.state.character].snapshot())
    record['samples'].append(row)
    save()
def select(c):
    if ui.chat_dialog is not None and not ui.chat_dialog.closed:ui.chat_dialog.close()
    chooser=getattr(ui.touch_ui,'choose',None)
    if chooser is None:raise RuntimeError('missing product character picker')
    chooser(c)
    assert app.state.character==c
def scenario():
    yield 1100
    record['checks']['initial_window']=[ui.root.winfo_width(),ui.root.winfo_height()]
    for c,mark in markers.items():
        select(c)
        assert app.memories[c].snapshot()==()
        for case,question in samples:
            yield from ask(case,question)
        yield from ask('record','내가 고른 책갈피 무늬 이름은 '+mark+'야. 다음에 이 이름을 물을게.')
    for c,mark in markers.items():
        select(c)
        yield from ask('recall','내가 골랐던 책갈피 무늬 이름만 알려줄래?')
        record['samples'][-1]['exact_marker']=mark in (app.chat_reply or '')
        record['samples'][-1]['other_markers']=[m for m in markers.values() if m!=mark and m in (app.chat_reply or '')]
    select('chiikawa')
    if args.cache:
        settings.update(visual_mode='ascii')
        yield 1400
    yield from ask('cancel','비 오는 날 친구와 함께 읽을 모험 이야기를 길게 들려줘.',cancel=True)
    yield from ask('after_cancel','바나나는 보통 어떤 색이야?')
    ui.chat_dialog.close()
    yield 1000
    summaries={}
    for (mode,busy),times in intervals.items():
        if len(times)<2:continue
        summaries[f'{mode}-{"busy" if busy else "idle"}']={'n':len(times),'median_ms':round(median(times),2),
            'p95_ms':round(quantiles(times,n=100,method='inclusive')[94],2),'max_ms':round(max(times),2)}
    record['app_frame_intervals']=summaries
    record['checks']['completed']=True
    save()
flow=scenario()
def dispatch():
    try: delay=next(flow)
    except StopIteration:
        ui.close()
        return
    except BaseException as exc:
        record['failure']=repr(exc)
        save()
        raise
    ui.root.after(delay,dispatch)
ui.root.after(0,dispatch)
try:ui.run()
finally:temporary.cleanup()
