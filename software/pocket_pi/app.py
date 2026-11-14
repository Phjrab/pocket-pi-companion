"""Desktop preview, deterministic export and explicit Pi hardware entry point."""
import argparse, json, queue, tempfile, threading, time, wave, array, sys
from pathlib import Path
from PIL import Image, ImageDraw
from .memory import ConversationMemory
from .intents import animation_intent
from .gestures import Gestures
from .state import Companion, Mood, CHARACTERS
from .settings import Settings
from .render import Renderer, font
from .voice import CancelToken, CommandRunner, WhisperASR, LocalLLM, CommandTTS

MENU_KEYS=('character','volume','brightness','animation','dialogue','pixel','reaction','emotion_demo','sleep_seconds','favorite_select','favorite_play','screen_clean','clear_memory')
ROOT=Path(__file__).resolve().parent

class App:
    def __init__(self, settings, config, personas, renderer, hardware=None):
        self.settings,self.config,self.personas,self.renderer,self.hw=settings,config,personas,renderer,hardware
        self.state=Companion(character=settings.values['character']);self.menu=False;self.selected=0
        self.events=queue.Queue(maxsize=32);self.token=None;self.thread=None;self.generation=0;self.closed=False
        self.memories={character:ConversationMemory() for character in CHARACTERS}
        self.memory_generation=-1
        self.gestures=Gestures();self.demo_index=0
        self.intent_generation=-1;self.last_reaction={};self.last_input=time.monotonic();self.sleeping=False;self.clean_until=0;self.ignore_pointer=False
        self.apply_settings()
    def apply_settings(self):
        if self.state.character!=self.settings.values['character']:
            self.cancel();self.clean_until=0;self.sleeping=False;self.gestures.clear()
        self.state.character=self.settings.values['character'];self.renderer.pixel=self.settings.values['pixel']
        if self.hw:self.hw.brightness(self.settings.values['brightness'])
    def emit(self,event,value,generation):
        try:self.events.put_nowait((generation,event,value))
        except queue.Full:pass
    def cancel(self):
        self.generation+=1
        self.gestures.clear();self.last_reaction.clear()
        if self.token:self.token.cancel()
        if self.hw:self.hw.speaker(False)
        self.state.event('cancel',time.monotonic())
    def talk(self):
        if self.closed:return
        if not self.settings.values['dialogue']:
            self.state.message='Dialogue is disabled in settings';return
        if self.thread and self.thread.is_alive():
            self.state.message='Still finishing previous request';return
        self.drain_voice_events(time.monotonic())
        self.generation+=1;gen=self.generation;self.token=CancelToken()
        self.state.event('listen',time.monotonic(),'Listening...')
        self.thread=threading.Thread(target=self.voice_turn,args=(gen,self.token,self.state.character,self.memories[self.state.character].snapshot()),daemon=True);self.thread.start()
    def voice_turn(self,gen,token,character,history=()):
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
                if animation_intent(text) and character=='speaki' and 'cleaning' in self.available_motions(character):
                    token.check();self.emit('user_intent',(character,text),gen);return
                llm=LocalLLM(endpoint=cfg.get('llm_endpoint','http://127.0.0.1:8080/v1/chat/completions'),model=cfg.get('llm_model','local'),system_prompt=self.personas[character]['system_prompt'],history=history)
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
                token.check();self.emit('completed_turn',(character,text,reply),gen)
                self.emit('idle',reply,gen)
        except Exception as e:
            if gen==self.generation:self.emit('error',str(e)[:160],gen)
        finally:self.emit('audio_off',None,gen)
    def event(self,name,value=None):
        now=time.monotonic()
        touch_event=name in ('pointer_down','pointer_move','pointer_up','tap','touch','doubletap','longpress','pet')
        explicit=touch_event or name in ('menu','next','cancel','listen','favorite','clean','user_text')
        if self.clean_until:
            if name=='cancel':self.clean_until=0;self.gestures.clear();self.last_input=now;self.state.event('cancel',now)
            return
        if self.ignore_pointer:
            if name=='pointer_up':self.ignore_pointer=False
            if touch_event:return
        if self.sleeping:
            if explicit:
                self.sleeping=False;self.state.event('cancel',now);self.last_input=now;self.gestures.clear()
                self.ignore_pointer=name=='pointer_down'
            return
        if explicit:self.last_input=now
        if name=='user_text':
            self.handle_text(value,now);return
        if name=='favorite':self.play_favorite(now);return
        if name=='clean':self.start_clean(now);return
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
                if y<35:
                    if x>240:self.selected=((self.selected//8+1)*8)%len(MENU_KEYS)
                    else:self.menu=False
                elif 40<=y<40+min(8,len(MENU_KEYS)-(self.selected//8)*8)*21:
                    self.selected=(self.selected//8)*8+(y-40)//21;self.change()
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
    def handle_text(self,text,now):
        intent=animation_intent(text)
        if intent=='cleaning' and self.state.character=='speaki' and intent in self.available_motions():
            if now-self.last_reaction.get(intent,-1e9)<1:return False
            accepted=self.state.react(intent,now,1,priority=3,duration=2.91)
            if accepted:self.last_reaction[intent]=now
            return accepted
        return False
    def react(self,gesture,now):
        if now-self.last_reaction.get(gesture,-1e9)<1:return False
        defaults={'tap':'happy','doubletap':'surprised','longpress':'calm','pet':'happy','tilt':'surprised','dark':'sleepy'}
        mapping=self.personas.get(self.state.character,{}).get('emotion_map',{})
        emotion=mapping.get(gesture,defaults.get(gesture,'curious'))
        accepted=self.state.react(emotion,now,self.settings.values['reaction']/100,priority=2 if gesture in ('doubletap','pet','longpress') else 1,duration=4)
        if accepted:self.last_reaction[gesture]=now
        return accepted
    def available_motions(self,character=None):
        if not self.renderer.assets:return []
        path=self.renderer.assets/(character or self.state.character)/'animation.json'
        try:
            if not path.resolve().is_relative_to(self.renderer.assets):return []
            states=json.loads(path.read_text()).get('states',{})
            result=[]
            for name,spec in states.items():
                frames=spec.get('frames',[])
                if frames and all((path.parent/f).resolve().is_relative_to(self.renderer.assets) and (path.parent/f).is_file() for f in frames):result.append(name)
            return sorted(result)
        except (OSError,ValueError,TypeError,AttributeError):return []
    def play_favorite(self,now):
        motions=self.available_motions();favorite=self.settings.values['favorites'].get(self.state.character)
        if favorite not in motions:favorite='idle' if 'idle' in motions else (motions[0] if motions else None)
        if favorite:self.state.react(favorite,now,self.settings.values['reaction']/100,priority=3,duration=6)
        else:self.state.message='사용 가능한 모션이 없습니다.'
        self.menu=False
    def start_clean(self,now):
        self.cancel();self.menu=False;self.clean_until=now+15;self.gestures.clear()
        if 'cleaning' in self.available_motions():self.state.react('cleaning',now,1,priority=3,duration=15)
    def change(self):
        key=MENU_KEYS[self.selected]
        if key=='clear_memory':
            self.cancel();self.memories[self.state.character].clear()
            self.state.message='현재 캐릭터의 대화 기억을 지웠습니다.';self.menu=False;return
        if key=='favorite_play':self.play_favorite(time.monotonic());return
        if key=='screen_clean':self.start_clean(time.monotonic());return
        if key=='favorite_select':
            motions=self.available_motions()
            if motions:
                favorites=dict(self.settings.values['favorites']);old=favorites.get(self.state.character)
                favorites[self.state.character]=motions[(motions.index(old)+1)%len(motions)] if old in motions else motions[0]
                self.settings.update(favorites=favorites)
            return
        if key=='sleep_seconds':
            values=(0,30,60,120,300);self.settings.update(sleep_seconds=values[(values.index(self.settings.values[key])+1)%len(values)]);return
        if key=='emotion_demo':
            moods=('happy','surprised','calm','sleepy','curious');self.menu=False
            self.state.react(moods[self.demo_index%5],time.monotonic(),self.settings.values['reaction']/100,priority=3,duration=5);self.demo_index+=1;return
        if key=='brightness' and getattr(self.hw,'hdmi',False):return
        old=self.settings.values[key]
        if key=='character':new=CHARACTERS[(CHARACTERS.index(old)+1)%3]
        elif key in ('volume','brightness','reaction'):new=(old+10)%110
        else:new=not old
        self.settings.update(**{key:new});self.apply_settings()
    def drain_voice_events(self,now):
        while True:
            try:gen,event,value=self.events.get_nowait()
            except queue.Empty:break
            if gen!=self.generation:continue
            if event=='completed_turn':
                character,text,reply=value
                if not self.closed and character==self.state.character and self.memory_generation!=gen:
                    self.memory_generation=gen
                    self.memories[character].remember(text,reply)
            elif event=='user_intent':
                character,text=value
                if character!=self.state.character or self.intent_generation==gen:continue
                self.intent_generation=gen
                self.state.event('cancel',now);self.handle_text(text,now)
            elif event=='audio_on':
                if self.hw:self.hw.speaker(True)
                if value is not None:value.set()
            elif event in ('audio_off','idle'):
                if self.hw:self.hw.speaker(False)
                if event=='idle':self.state.mood=Mood.IDLE;self.state.message=value
            else:self.state.event(event,now,value)
    def tick(self):
        now=time.monotonic()
        self.drain_voice_events(now)
        if self.hw:
            for e,v in self.hw.poll(now):self.event(e,v)
        for e,p in self.gestures.tick(now):self.event(e,p)
        if self.clean_until and now>=self.clean_until:
            self.clean_until=0;self.gestures.clear();self.state.event('cancel',now);self.last_input=now
        timeout=self.settings.values['sleep_seconds']
        if timeout and not self.sleeping and not self.clean_until and not self.menu and self.state.mood not in (Mood.LISTEN,Mood.THINK,Mood.SPEAK,Mood.ERROR) and now-self.last_input>=timeout:
            self.sleeping=True;self.gestures.clear();self.state.react('sleepy',now,.4,priority=4,duration=10**9)
        self.state.tick(now)
    def frame(self,elapsed):
        animation_time=max(0,time.monotonic()-self.state.emotion_start) if self.state.emotion!='neutral' else elapsed
        im=self.renderer.draw(self.state,animation_time if self.settings.values['animation'] else 0,bottom_reserved=40 if self.clean_until else 0)
        if self.menu:
            d=ImageDraw.Draw(im);d.rectangle((0,0,319,239),fill='#152235')
            d.text((14,12),'SETTINGS / close         >',font=font(14),fill='#d6edf7')
            for n in range((self.selected//8)*8,min(len(MENU_KEYS),(self.selected//8+1)*8)):
                k=MENU_KEYS[n];y=40+(n%8)*21
                if n==self.selected:d.rounded_rectangle((8,y,312,y+20),5,fill='#344e66')
                value=self.settings.values['favorites'].get(self.state.character,'NONE') if k=='favorite_select' else self.settings.values.get(k,'RUN')
                if k=='brightness' and getattr(self.hw,'hdmi',False):value='MONITOR CONTROL'
                d.text((16,y+5),f'{k.upper():12} {value}',font=font(12),fill='white')
            d.text((12,218),'MENU: next / PTT: change / BACK: close',font=font(10),fill='#a1c9de')
        if self.clean_until:
            d=ImageDraw.Draw(im);d.rectangle((0,204,319,239),fill='#24344a')
            d.text((12,210),f'청소 모드 {max(0,int(self.clean_until-time.monotonic())+1)}초 / BACK·ESC 취소',font=font(12),fill='white')
        return im
    def close(self):
        self.closed=True;self.cancel()
        for memory in self.memories.values():memory.clear()
        if self.thread:self.thread.join(timeout=3)
        if self.hw:self.hw.close()

def load_json(path):return json.loads(Path(path).read_text(encoding='utf-8'))

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--mode',choices=['desktop','demo','pi','hdmi'],default='desktop')
    p.add_argument('--config',default=str(ROOT/'config/example.json'))
    p.add_argument('--personas',default=str(ROOT/'config/personas.json'))
    p.add_argument('--settings',default='~/.config/pocket-pi/settings.json')
    p.add_argument('--assets',help='Local-only skin root: CHARACTER/STATE.png')
    p.add_argument('--output',default='demo-output')
    p.add_argument('--fullscreen',action='store_true',help='Start desktop/HDMI fullscreen; F11 toggles, Escape exits fullscreen')
    p.add_argument('--window-size',default='640x480',help='Initial desktop/HDMI window WIDTHxHEIGHT')
    p.add_argument('--hardware-confirmed',action='store_true',help='Required after wiring/power checks; does not certify hardware')
    args=p.parse_args(argv);cfg=load_json(args.config);personas=load_json(args.personas)
    if args.mode=='pi' and not args.hardware_confirmed:p.error('Pi mode requires --hardware-confirmed after physical checks')
    from .peripherals import validate_peripherals, peripherals_enabled
    peripheral_cfg=cfg.get('peripherals',{})
    try:
        validate_peripherals(peripheral_cfg)
        size=tuple(int(n) for n in args.window_size.lower().split('x'))
        if len(size)!=2 or not (320<=size[0]<=7680 and 240<=size[1]<=4320):
            raise ValueError('window-size must be WIDTHxHEIGHT in 320x240..7680x4320')
    except (ValueError,TypeError) as exc:p.error(str(exc))
    enabled=peripherals_enabled(peripheral_cfg)
    if enabled and args.mode!='hdmi':p.error('peripherals are supported only in --mode hdmi')
    if enabled and not args.hardware_confirmed:p.error('Enabled peripherals require --hardware-confirmed after physical checks')
    if args.mode in ('demo','pi') and (args.fullscreen or args.window_size!='640x480'):
        p.error('Window options require desktop or hdmi mode')
    hw=None;app=None
    try:
        if args.mode=='pi':
            from .hardware import PiHardware
            hw=PiHardware(cfg.get('hardware',{}))
        elif args.mode=='hdmi':
            from .peripherals import BreadboardHardware
            hw=BreadboardHardware(peripheral_cfg)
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
            from .display import TkDisplay
            try:
                display=TkDisplay(app,args.fullscreen,size,
                    'Pocket Pi Companion • HDMI' if args.mode=='hdmi' else 'Pocket Pi Companion • desktop')
            except Exception as exc:
                raise RuntimeError('Cannot open graphical window. Run in the Pi local desktop session; '
                                   'SSH login alone does not select the physical HDMI display. '
                                   f'Original error: {exc}') from exc
            display.run()
    finally:
        if app and not app.closed:app.close()
        elif hw:hw.close()

if __name__=='__main__':main()

