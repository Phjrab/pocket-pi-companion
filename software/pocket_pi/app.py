"""Desktop preview, deterministic export and explicit Pi hardware entry point."""
import argparse, json, queue, tempfile, threading, time, wave, array, sys
from pathlib import Path
from PIL import Image, ImageDraw
from .gestures import Gestures
from .state import Companion, Mood, CHARACTERS
from .settings import Settings
from .render import Renderer, font
from .voice import CancelToken, CommandRunner, WhisperASR, LocalLLM, CommandTTS

MENU_KEYS=('character','volume','brightness','animation','dialogue','pixel','reaction','emotion_demo')
ROOT=Path(__file__).resolve().parent

class App:
    def __init__(self, settings, config, personas, renderer, hardware=None):
        self.settings,self.config,self.personas,self.renderer,self.hw=settings,config,personas,renderer,hardware
        self.state=Companion(character=settings.values['character']);self.menu=False;self.selected=0
        self.events=queue.Queue(maxsize=32);self.token=None;self.thread=None;self.generation=0;self.closed=False
        self.gestures=Gestures();self.demo_index=0
        self.apply_settings()
    def apply_settings(self):
        self.state.character=self.settings.values['character'];self.renderer.pixel=self.settings.values['pixel']
        if self.hw:self.hw.brightness(self.settings.values['brightness'])
    def emit(self,event,value,generation):
        try:self.events.put_nowait((generation,event,value))
        except queue.Full:pass
    def cancel(self):
        self.generation+=1
        self.gestures.clear()
        if self.token:self.token.cancel()
        if self.hw:self.hw.speaker(False)
        self.state.event('cancel',time.monotonic())
    def talk(self):
        if not self.settings.values['dialogue']:
            self.state.message='Dialogue is disabled in settings';return
        if self.thread and self.thread.is_alive():
            self.state.message='Still finishing previous request';return
        self.generation+=1;gen=self.generation;self.token=CancelToken()
        self.state.event('listen',time.monotonic(),'Listening...')
        self.thread=threading.Thread(target=self.voice_turn,args=(gen,self.token,self.state.character),daemon=True);self.thread.start()
    def voice_turn(self,gen,token,character):
        try:
            cfg=self.config.get('voice',{})
            if not cfg.get('enabled'):
                # Explicit deterministic simulation, not AI/model/audio success.
                for stage,message in [('listen','DEMO: listening (no microphone)'),('think','DEMO: thinking (no LLM)'),('speak','Hello! This is a local UI demo.')]:
                    token.check();self.emit(stage,message,gen)
                    for _ in range(12):token.check();time.sleep(.05)
                self.emit('idle','Demo finished. Configure local models for speech.',gen);return
            with tempfile.TemporaryDirectory(prefix='pocket-dialogue-') as d:
                wav=Path(d)/'input.wav';out=Path(d)/'reply.wav';runner=CommandRunner()
                acfg=self.config.get('audio',{});seconds=int(acfg.get('record_seconds',5))
                if not 1<=seconds<=15:raise ValueError('record_seconds must be1..15')
                runner.run(['arecord','-q','-D',acfg.get('capture_device','default'),'-t','wav','-f','S16_LE','-r','16000','-c','1','-d',str(seconds),str(wav)],token,timeout=seconds+5,watched_files=[(wav,1_000_000)])
                self.emit('think','Transcribing locally...',gen)
                asr=WhisperASR(cfg['whisper_executable'],cfg['whisper_model'])
                text=asr.transcribe(wav,token)
                llm=LocalLLM(endpoint=cfg.get('llm_endpoint','http://127.0.0.1:8080/v1/chat/completions'),model=cfg.get('llm_model','local'),system_prompt=self.personas[character]['system_prompt'])
                reply=llm.reply(text,token)
                tts=CommandTTS(cfg['tts_command'],cfg['tts_voice']);tts.synthesize(reply,out,token)
                token.check();self.emit('speak',reply,gen)
                # Software PCM gain applies the persisted volume without guessing ALSA mixer names.
                scaled=Path(d)/'scaled.wav'
                with wave.open(str(out),'rb') as r:
                    params=r.getparams();data=r.readframes(r.getnframes())
                if params.sampwidth != 2:raise ValueError('Playback requires16-bit PCM WAV')
                with wave.open(str(scaled),'wb') as w:
                    w.setparams(params)
                    samples=array.array('h',data)
                    if sys.byteorder!='little':samples.byteswap()
                    gain=self.settings.values['volume']/100
                    samples=array.array('h',(int(x*gain) for x in samples))
                    if sys.byteorder!='little':samples.byteswap()
                    w.writeframes(samples.tobytes())
                # GPIO is owned by main loop; worker asks to enable before playback handshake.
                ready=threading.Event();self.emit('audio_on',ready,gen)
                deadline=time.monotonic()+3
                while not ready.wait(.05):
                    token.check()
                    if time.monotonic()>deadline:raise TimeoutError('Playback enable acknowledgement timed out')
                token.check()
                runner.run(['aplay','-q','-D',acfg.get('playback_device','default'),str(scaled)],token,timeout=90)
                self.emit('idle',reply,gen)
        except Exception as e:
            if gen==self.generation:self.emit('error',str(e)[:160],gen)
        finally:self.emit('audio_off',None,gen)
    def event(self,name,value=None):
        now=time.monotonic()
        if name in ('pointer_down','pointer_move','pointer_up'):
            for e,p in self.gestures.feed(name.split('_')[1],value,now):self.event(e,p)
            return
        if name in ('doubletap','longpress','pet'):
            if self.menu:return
            self.react(name,now);return
        if name=='menu':
            if self.menu:self.selected=(self.selected+1)%len(MENU_KEYS)
            else:self.menu=True
            return
        if name=='tap':
            x,y=value
            if self.menu:
                if y<35:self.menu=False
                elif 40<=y<208:self.selected=min(7,(y-40)//21);self.change()
            elif y<35:self.menu=True
            else:self.event('touch','Hello!')
            return
        if name=='next':
            if self.menu:self.selected=(self.selected+1)%len(MENU_KEYS)
            else:self.settings.update(character=CHARACTERS[(CHARACTERS.index(self.state.character)+1)%3]);self.apply_settings()
            return
        if name=='cancel':
            if self.menu:self.menu=False
            self.cancel();return
        if name=='listen':
            if self.menu:self.change()
            else:self.talk()
            return
        if name=='touch' and self.state.mood in (Mood.LISTEN,Mood.THINK,Mood.SPEAK,Mood.ERROR):return
        previous_mood=self.state.mood
        self.state.event(name,now,value)
        reactions=self.personas.get(self.state.character,{}).get('reactions',{})
        if name in reactions and self.state.mood=={'touch':Mood.TOUCH,'tilt':Mood.TILT,'light':Mood.DARK}.get(name) and (name!='light' or previous_mood!=Mood.DARK):
            self.state.message=reactions[name]
        if name=='touch':self.react('tap',now)
        elif name=='tilt' and abs(float(value))>25:self.react('tilt',now)
        elif name=='light' and self.state.mood==Mood.DARK and previous_mood!=Mood.DARK:self.react('dark',now)
    def react(self,gesture,now):
        defaults={'tap':'happy','doubletap':'surprised','longpress':'calm','pet':'happy','tilt':'surprised','dark':'sleepy'}
        mapping=self.personas.get(self.state.character,{}).get('emotion_map',{})
        emotion=mapping.get(gesture,defaults.get(gesture,'curious'))
        self.state.react(emotion,now,self.settings.values['reaction']/100,priority=2 if gesture in ('doubletap','pet','longpress') else 1,duration=4)
    def change(self):
        key=MENU_KEYS[self.selected]
        if key=='emotion_demo':
            moods=('happy','surprised','calm','sleepy','curious');self.menu=False
            self.state.react(moods[self.demo_index%5],time.monotonic(),self.settings.values['reaction']/100,priority=3,duration=5);self.demo_index+=1;return
        old=self.settings.values[key]
        if key=='character':new=CHARACTERS[(CHARACTERS.index(old)+1)%3]
        elif key in ('volume','brightness','reaction'):new=(old+10)%110
        else:new=not old
        self.settings.update(**{key:new});self.apply_settings()
    def tick(self):
        now=time.monotonic()
        while True:
            try:gen,event,value=self.events.get_nowait()
            except queue.Empty:break
            if gen!=self.generation:continue
            if event=='audio_on':
                if self.hw:self.hw.speaker(True)
                if value is not None:value.set()
            elif event in ('audio_off','idle'):
                if self.hw:self.hw.speaker(False)
                if event=='idle':self.state.mood=Mood.IDLE;self.state.message=value
            else:self.state.event(event,now,value)
        if self.hw:
            for e,v in self.hw.poll(now):self.event(e,v)
        for e,p in self.gestures.tick(now):self.event(e,p)
        self.state.tick(now)
    def frame(self,elapsed):
        im=self.renderer.draw(self.state,elapsed if self.settings.values['animation'] else 0)
        if self.menu:
            d=ImageDraw.Draw(im);d.rectangle((0,0,319,239),fill='#152235')
            d.text((14,12),'SETTINGS / tap title to close',font=font(14),fill='#d6edf7')
            for n,k in enumerate(MENU_KEYS):
                y=40+n*21
                if n==self.selected:d.rounded_rectangle((8,y,312,y+20),5,fill='#344e66')
                d.text((16,y+5),f'{k.upper():12} {self.settings.values.get(k,"RUN")}',font=font(12),fill='white')
            d.text((12,218),'MENU: next / PTT: change / BACK: close',font=font(10),fill='#a1c9de')
        return im
    def close(self):
        self.closed=True;self.cancel()
        if self.thread:self.thread.join(timeout=3)
        if self.hw:self.hw.close()

def load_json(path):return json.loads(Path(path).read_text(encoding='utf-8'))

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--mode',choices=['desktop','demo','pi'],default='desktop')
    p.add_argument('--config',default=str(ROOT/'config/example.json'))
    p.add_argument('--personas',default=str(ROOT/'config/personas.json'))
    p.add_argument('--settings',default='~/.config/pocket-pi/settings.json')
    p.add_argument('--assets',help='Local-only skin root: CHARACTER/STATE.png')
    p.add_argument('--output',default='demo-output')
    p.add_argument('--hardware-confirmed',action='store_true',help='Required after wiring/power checks; does not certify hardware')
    args=p.parse_args(argv);cfg=load_json(args.config);personas=load_json(args.personas)
    if args.mode=='pi' and not args.hardware_confirmed:p.error('Pi mode requires --hardware-confirmed after physical checks')
    hw=None
    try:
        if args.mode=='pi':
            from .hardware import PiHardware
            hw=PiHardware(cfg.get('hardware',{}))
        app=App(Settings(args.settings),cfg,personas,Renderer(args.assets),hw)
        if args.mode=='demo':
            output=Path(args.output);output.mkdir(parents=True,exist_ok=True);frames=[]
            for character in CHARACTERS:
                app.state.character=character
                for mood in Mood:
                    app.state.mood=mood;app.state.message='SIMULATED '+mood.value
                    im=app.frame(.5);im.save(output/f'{character}-{mood.value}.png');frames.append(im)
            app.menu=True;app.frame(0).save(output/'settings.png');app.menu=False
            app.state.character='usagi';app.state.mood=Mood.SPEAK
            anim=[]
            for character in CHARACTERS:
                app.state.character=character
                for i in range(40):
                    app.state.mood=(Mood.SPEAK if i<20 else Mood.TOUCH)
                    app.state.message='Original-source image / simulated state'
                    anim.append(app.frame(i/10))
            anim[0].save(output/'animation.gif',save_all=True,append_images=anim[1:],duration=100,loop=0)
            sheet=Image.new('RGB',(960,720),'#152235')
            for i,im in enumerate(frames[::3][:9]):sheet.paste(im,((i%3)*320,(i//3)*240))
            sheet.save(output/'contact-sheet.png');app.close();return
        if args.mode=='pi':
            start=time.monotonic()
            try:
                while True:app.tick();hw.show(app.frame(time.monotonic()-start));time.sleep(.1)
            finally:app.close()
        else:
            import tkinter as tk
            from PIL import ImageTk
            root=tk.Tk();root.title('Pocket Pi Companion • simulator');label=tk.Label(root);label.pack()
            start=time.monotonic()
            def update():
                if app.closed:return
                app.tick();frame=app.frame(time.monotonic()-start).resize((640,480),Image.Resampling.NEAREST)
                photo=ImageTk.PhotoImage(frame);label.configure(image=photo);label.image=photo;root.after(50,update)
            root.bind('<space>',lambda e:app.event('listen'));root.bind('<Tab>',lambda e:app.event('next'))
            root.bind('<Escape>',lambda e:app.event('cancel'));root.bind('m',lambda e:app.event('menu'))
            root.bind('t',lambda e:app.event('tilt',40));root.bind('d',lambda e:app.event('light',2));root.bind('l',lambda e:app.event('light',100))
            label.bind('<ButtonPress-1>',lambda e:app.event('pointer_down',(e.x//2,e.y//2)))
            label.bind('<B1-Motion>',lambda e:app.event('pointer_move',(e.x//2,e.y//2)))
            label.bind('<ButtonRelease-1>',lambda e:app.event('pointer_up',(e.x//2,e.y//2)))
            def close():app.close();root.destroy()
            root.protocol('WM_DELETE_WINDOW',close);update();root.mainloop()
    finally:
        if hw:hw.close()

if __name__=='__main__':main()
