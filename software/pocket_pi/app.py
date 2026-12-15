"""Desktop preview, deterministic export and explicit Pi hardware entry point."""
import argparse, json, queue, tempfile, threading, time, wave, array, sys
from pathlib import Path
from PIL import Image, ImageDraw
from . import dialogue
from .persona_speech import choose_expression
from collections import deque
from .memory import ConversationMemory
from .motions import EMOTION_LABELS, names as motion_names
from .chat_provider import ChatProviderStore, ProviderError, validate_selection, validate_key
from .gestures import Gestures
from .state import Companion, Mood, CHARACTERS
from .settings import Settings
from .themes import THEME_LABELS
from .render import Renderer, font
from .voice import CancelToken, CommandRunner, VoiceError, WhisperASR, CommandTTS, playback_device, validate_voice_config, validate_text_chat_config

MENU_KEYS=('character','volume','brightness','animation','dialogue','pixel','reaction','emotion_demo','sleep_seconds','favorite_select','favorite_play','screen_clean','clear_memory')
MENU_NEXT_RECT=(272,4,316,32)
# These three tracks are sliced from the creator's JavaScript animation.
ORIGINAL_ASCII_MOTIONS = ('blink', 'hop', 'turn')
ROOT=Path(__file__).resolve().parent


class App:
    def __init__(self, settings, config, personas, renderer, hardware=None, chat_store=None):
        self.settings,self.config,self.personas,self.renderer,self.hw=settings,config,personas,renderer,hardware
        self.state=Companion(character=settings.values['character']);self.menu=False;self.selected=0
        self.events=queue.Queue(maxsize=32);self.token=None;self.thread=None;self.generation=0;self.closed=False
        self.memories={character:ConversationMemory() for character in CHARACTERS}
        self.memory_generation=-1
        self.chat_panel_open = False
        self.control_panel_open = False
        self.sensor_replay = None
        self.replay_light_source = None
        self.expression_history = {character: deque(maxlen=4) for character in CHARACTERS}
        self._text_chat_enabled=validate_text_chat_config(config.get('text_chat',{}))
        self.chat_status='idle';self.chat_prompt='';self.chat_reply='';self.chat_error=''
        self.chat_store=chat_store if chat_store is not None else ChatProviderStore()
        self.chat_provider,self.chat_model=self.chat_store.selection()
        self.gestures=Gestures();self.demo_index=0
        self.menu_pointer=None
        self.display_actions={}
        self.native_scene=False
        self.prefer_original_ascii = False
        self.original_ascii_character = None
        self.last_reaction={};self.last_input=time.monotonic();self.sleeping=False;self.clean_until=0;self.ignore_pointer=False
        self.apply_settings()
    def apply_settings(self):
        if self.state.character!=self.settings.values['character']:
            self.cancel();self.clean_until=0;self.sleeping=False;self.gestures.clear()
        elif not self.settings.values['dialogue'] and self.thread and self.thread.is_alive():
            self.cancel()
        self.state.character=self.settings.values['character'];self.renderer.pixel=self.settings.values['pixel']
        if self.hw:self.hw.brightness(self.settings.values['brightness'])
    def emit(self,event,value,generation):
        try:self.events.put_nowait((generation,event,value))
        except queue.Full:pass
    def cancel(self):
        self.generation+=1
        self.clear_chat('cancelled' if self.chat_status in ('listening', 'transcribing', 'thinking', 'speaking', 'cancelled') else 'idle')
        self.gestures.clear();self.last_reaction.clear()
        if self.token:self.token.cancel()
        if self.hw:self.hw.speaker(False)
        self.state.event('cancel',time.monotonic())
    @property
    def text_chat_enabled(self):
        return self._text_chat_enabled or self.chat_provider=='openai'
    @property
    def api_key_registered(self):
        try:return bool(self.chat_store.key())
        except ProviderError:return False
    def configure_chat(self,provider,model,api_key=None,remove_key=False):
        """User-initiated settings save only; never validates by calling a server."""
        if self.closed:return False
        try:
            validate_selection(provider,model)
            if type(remove_key) is not bool or (remove_key and api_key is not None):
                raise ValueError('키 등록과 삭제는 함께 할 수 없습니다.')
            if api_key is not None:validate_key(api_key)
            self.cancel()
            self.chat_store.save(provider,model,api_key,remove_key)
            if provider!=self.chat_provider:
                for memory in self.memories.values():memory.clear()
            self.chat_provider,self.chat_model=provider,model
            self.clear_chat()
            return True
        except (ValueError,ProviderError):
            self.chat_error='대화 설정을 저장하지 못했습니다. 입력 값과 비공개 파일 권한을 확인해 주세요.'
            self.chat_status='error';return False
    def clear_chat(self,status='idle'):
        self.chat_status=status;self.chat_prompt='';self.chat_reply='';self.chat_error=''
    def observed_readings(self):
        """Copy stamped readings from the collector without touching a device."""
        sensors = getattr(self.hw, 'sensors', self.hw)
        snapshot = getattr(sensors, 'observation_snapshot', None)
        observations = snapshot() if callable(snapshot) else {}
        return observations if isinstance(observations, dict) else {}

    def dialogue_config(self, *, voice=False):
        """Snapshot the selected provider before recording or starting a worker."""
        observations = self.observed_readings()
        if self.chat_provider == 'openai':
            key = self.chat_store.key()
            if not key:
                raise ProviderError('OpenAI API 키를 먼저 등록해 주세요.')
            return dict(provider='openai', model=self.chat_model, api_key=key,
                        timeout=20, max_tokens=512, observations=observations)
        text_config = self.config.get('text_chat', {})
        if validate_text_chat_config(text_config):
            return dict(text_config, provider='local', model='local', observations=observations)
        if not voice:
            raise ValueError('텍스트 대화가 비활성화되어 있습니다.')
        cfg = self.config.get('voice', {})
        return dict(provider='local', model=cfg.get('llm_model', 'local'),
                    endpoint=cfg.get('llm_endpoint', 'http://127.0.0.1:8080/v1/chat/completions'),
                    timeout=90, max_tokens=160, observations=observations)

    def submit_text(self,text):
        """Main-thread entry: one shared voice/text worker, no pending queue."""
        busy=bool(self.thread and self.thread.is_alive())
        if not busy and not self.closed:self.drain_voice_events(time.monotonic())
        error=None
        if self.closed:error='앱이 종료되었습니다.'
        elif busy:error='이전 요청을 마치는 중입니다. 잠시 기다려 주세요.'
        elif not self.text_chat_enabled:error='텍스트 대화가 비활성화되어 있습니다.'
        elif not self.settings.values['dialogue']:error='설정에서 대화를 켜 주세요.'
        elif self.clean_until:error='화면 청소를 마친 뒤 대화해 주세요.'
        elif self.sleeping:error='화면을 깨운 뒤 대화해 주세요.'
        elif not isinstance(text,str) or not text.strip():error='메시지를 입력해 주세요.'
        elif len(text)>1024:error='메시지는 1,024자 이내로 입력해 주세요.'
        else:
            try:
                if len(text.encode('utf-8'))>4096:error='메시지가 너무 깁니다.'
            except UnicodeError:error='올바른 한국어 또는 텍스트를 입력해 주세요.'
        if error:
            self.chat_error=error
            if not busy:self.chat_status='error'
            return False
        try:
            cfg = self.dialogue_config()
        except (ValueError,TypeError,ProviderError) as exc:
            self.chat_error=str(exc)[:160];self.chat_status='error';return False
        # Commit any just-completed event before taking the next immutable history.
        self.drain_voice_events(time.monotonic())
        self.generation+=1;gen=self.generation;self.token=CancelToken()
        self.clear_chat('thinking');self.chat_prompt=text.strip()
        self.last_input=time.monotonic();self.menu=False
        self.state.event('think',self.last_input,'OpenAI가 답변 중이에요…' if self.chat_provider=='openai' else '로컬 모델이 생각하고 있어요…')
        character=self.state.character
        memory = self.memories[character]
        cfg['recent_replies'] = memory.recent_replies()
        cfg['events'] = memory.events()
        args=(gen,self.token,character,self.chat_prompt,memory.snapshot(),
              dialogue.persona_prompt(self.personas, character),cfg)
        self.thread=threading.Thread(target=self.text_chat_turn,args=args,daemon=True)
        self.thread.start()
        return True
    def text_chat_turn(self,gen,token,character,text,history,system_prompt,cfg):
        """Worker only emits events; UI fields and memory belong to main thread."""
        try:
            token.check()
            reply = dialogue.reply(text, token, character, history, system_prompt, cfg)
            token.check()
            self.emit('text_completed',(character,text,reply),gen)
        except ProviderError as exc:
            self.emit('text_error', (character, str(exc)[:160]), gen)
        except Exception:
            self.emit('text_error', (character, '요청을 완료하지 못했어요. 연결과 설정을 확인해 주세요.'), gen)
    def talk(self):
        if self.closed:return
        if not self.settings.values['dialogue']:
            self.state.message='Dialogue is disabled in settings';return
        if self.thread and self.thread.is_alive():
            self.state.message='Still finishing previous request';return
        self.drain_voice_events(time.monotonic())
        self.generation+=1;gen=self.generation;self.token=CancelToken()
        self.clear_chat()
        self.state.event('think', time.monotonic(), '음성 연결 확인 중' if self.config.get('voice', {}).get('enabled') else '대화 데모 · 마이크 미사용')
        try:
            provider_cfg = self.dialogue_config(voice=True) if self.config.get('voice', {}).get('enabled') else None
        except (ValueError, TypeError, ProviderError) as exc:
            self.chat_error = str(exc)[:160]
            self.chat_status = 'error'
            self.state.event('error', time.monotonic(), self.chat_error)
            return
        character = self.state.character
        if provider_cfg is not None:
            provider_cfg['recent_replies'] = self.memories[character].recent_replies()
            provider_cfg['events'] = self.memories[character].events()
        self.thread = threading.Thread(target=self.voice_turn,
            args=(gen, self.token, character, self.memories[character].snapshot(), provider_cfg), daemon=True)
        self.thread.start()

    def voice_turn(self,gen,token,character,history=(),provider_cfg=None):
        try:
            cfg=self.config.get('voice',{})
            acfg=self.config.get('audio',{})
            enabled=validate_voice_config(cfg,acfg)
            if not enabled:
                # Explicit deterministic simulation, not AI/model/audio success.
                for stage,message in [('think','대화 데모 · 마이크 미사용'),('think','대화 데모 · 예시 응답 준비 중')]:
                    token.check();self.emit(stage,message,gen)
                    for _ in range(12):token.check();time.sleep(.05)
                self.emit('idle','Demo finished. Configure local models for speech.',gen);return
            with tempfile.TemporaryDirectory(prefix='pocket-dialogue-') as d:
                wav=Path(d)/'input.wav';out=Path(d)/'reply.wav';runner=CommandRunner()
                seconds=acfg.get('record_seconds',5)
                runner.run(['arecord','-q','-D',acfg.get('capture_device','default'),'-t','wav','-f','S16_LE','-r','16000','-c','1','-d',str(seconds),str(wav)],token,timeout=seconds+5,watched_files=[(wav,1_000_000)],
                           on_started=lambda: self.emit('listen', '듣는 중', gen))
                self.emit('transcribe','음성을 글로 옮기는 중이에요…',gen)
                asr=WhisperASR(cfg['whisper_executable'],cfg['whisper_model'],
                               vad_model=cfg.get('whisper_vad_model'))
                text=asr.transcribe(wav,token)
                token.check()
                self.emit('voice_thinking', text, gen)
                if provider_cfg is None:
                    provider_cfg = self.dialogue_config(voice=True)
                else:
                    # Recording and transcription may outlast a sensor sample.
                    provider_cfg = dict(provider_cfg, observations=self.observed_readings())
                reply = dialogue.reply(text, token, character, history,
                                       dialogue.persona_prompt(self.personas, character), provider_cfg)
                token.check()
                spoken = dialogue.spoken_reply(text, reply, character, provider_cfg)
                tts=CommandTTS(cfg['tts_command'],cfg['tts_voice']);tts.synthesize(spoken,out,token)
                token.check()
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
                try:
                    device = playback_device(acfg.get('playback_device', 'default'))
                    runner.run(['aplay','-q','-D',device,str(scaled)],
                               token, timeout=90, on_started=(lambda: self.emit('speak', reply, gen)) if gain > 0 else None)
                except (OSError, VoiceError):
                    token.check()
                    self.emit('completed_turn', (character, text, reply), gen)
                    self.emit('error', '답변을 글로 표시했어요. 스피커 연결과 소리 출력을 확인해 주세요.', gen)
                    return
                token.check();self.emit('completed_turn',(character,text,reply),gen)
                self.emit('idle',reply,gen)
        except Exception as e:
            if gen==self.generation:self.emit('error',str(e)[:160],gen)
        finally:self.emit('audio_off',None,gen)
    def event(self,name,value=None):
        now=time.monotonic()
        touch_event=name in ('pointer_down','pointer_move','pointer_up','tap','touch','doubletap','longpress','pet')
        explicit=touch_event or name in ('menu','next','previous','cancel','listen','favorite','clean')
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
        if name=='favorite':self.play_favorite(now);return
        if name=='clean':self.start_clean(now);return
        if name in ('pointer_down','pointer_move','pointer_up'):
            if self.menu:
                self.gestures.clear()
                if name=='pointer_down':self.menu_pointer=(value,self.menu_target(value))
                elif self.menu_pointer is not None:
                    (x,y),target=self.menu_pointer
                    if target is None or self.menu_target(value)!=target or (value[0]-x)**2+(value[1]-y)**2>=35**2:self.menu_pointer=None
                    if name=='pointer_up':
                        accepted=self.menu_pointer is not None;self.menu_pointer=None
                        if accepted:self.event('tap',value)
                return
            self.menu_pointer=None
            for e,p in self.gestures.feed(name.split('_')[1],value,now):self.event(e,p)
            return
        if name in ('doubletap','longpress','pet'):
            if self.menu:return
            self.react(name,now);return
        if name=='menu':
            if self.menu:self.selected=(self.selected+1)%len(self.menu_keys)
            else:self.menu=True
            return
        if name=='tap':
            x,y=value
            if self.menu:
                target=self.menu_target(value)
                if target=='next':self.selected=((self.selected//8+1)%((len(self.menu_keys)+7)//8))*8
                elif target=='close':self.menu=False
                elif isinstance(target,int):self.selected=target;self.change()
            elif y<35 and not self.native_scene:self.menu=True
            else:self.event('touch','Hello!')
            return
        if name in ('next', 'previous'):
            direction = 1 if name == 'next' else -1
            if self.menu:
                self.selected = (self.selected + direction) % len(self.menu_keys)
            else:
                index = (CHARACTERS.index(self.state.character) + direction) % len(CHARACTERS)
                self.settings.update(character=CHARACTERS[index])
                self.apply_settings()
            return
        if name=='cancel':
            self.menu_pointer=None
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
        if now-self.last_reaction.get(gesture,-1e9)<1:return False
        character = self.state.character
        persona = self.personas.get(character, {})
        duration = 4
        reaction = None
        if persona.get('stage_expressions') is True:
            intent = {'tap':'greeting','doubletap':'joy','longpress':'agreement',
                      'pet':'comfort','tilt':'surprise','dark':'sleepy'}[gesture]
            reaction = choose_expression(character, intent, recent=self.expression_history[character],
                                         allow_silent=True)
            emotion, duration = reaction.emotion, reaction.duration
        else:
            defaults = {'tap':'happy','doubletap':'surprised','longpress':'calm',
                        'pet':'happy','tilt':'surprised','dark':'sleepy'}
            emotion = persona.get('emotion_map', {}).get(gesture, defaults[gesture])
        accepted = self.state.react(emotion, now, self.settings.values['reaction']/100,
                                    priority=2 if gesture in ('doubletap','pet','longpress') else 1,
                                    duration=duration)
        if accepted:
            self.last_reaction[gesture] = now
            if reaction is not None:
                self.expression_history[character].append(reaction.text)
                self.state.message = reaction.text
        return accepted
    def available_motions(self,character=None,visual_mode=None):
        mode = visual_mode or self.settings.values['visual_mode']
        if mode == '3d':
            return ['wave', 'hop']
        if mode == 'ascii':
            if self.prefer_original_ascii and (character or self.state.character) in CHARACTERS:
                return list(ORIGINAL_ASCII_MOTIONS)
            # Old caches may still list a retired animation by this name.
            return [motion for motion in self.renderer.supported_ascii_motions(character or self.state.character)
                    if motion != 'cleaning']
        if not self.renderer.assets:return []
        path=self.renderer.assets/(character or self.state.character)/'animation.json'
        try:
            if not path.resolve().is_relative_to(self.renderer.assets):return []
            states=json.loads(path.read_text()).get('states',{})
            result=[]
            for name,spec in states.items():
                frames=spec.get('frames',[])
                if frames and all((path.parent/f).resolve().is_relative_to(self.renderer.assets) and (path.parent/f).is_file() for f in frames):result.append(name)
            if 'idle' in result:result.extend(n for n in motion_names(character or self.state.character) if n not in result)
            return sorted(result)
        except (OSError,ValueError,TypeError,AttributeError):return []
    @property
    def can_preview_emotion(self):
        if self.closed or self.clean_until or self.state.mood in (Mood.LISTEN, Mood.THINK, Mood.SPEAK):
            return False
        return self.state.mood != Mood.ERROR or not (self.thread and self.thread.is_alive())

    def preview_emotion(self, emotion):
        if emotion not in EMOTION_LABELS or not self.can_preview_emotion:
            return False
        now = time.monotonic()
        if self.sleeping:
            self.event('cancel')
        if self.state.mood == Mood.ERROR:
            # A finished turn's error remains in chat. A manual preview can take the stage.
            self.state.mood = Mood.IDLE
        self.last_input = now
        return self.state.react(emotion, now, self.settings.values['reaction']/100,
                                priority=3, duration=5)

    def set_theme(self, theme):
        if not isinstance(theme, str) or theme not in THEME_LABELS or self.closed or self.clean_until:
            return False
        if self.settings.values['theme'] != theme:
            self.settings.update(theme=theme)
        self.last_input = time.monotonic()
        return True

    def play_favorite(self,now):
        motions=self.available_motions();favorite=self.settings.values[self.favorite_key].get(self.state.character)
        if favorite not in motions:favorite='idle' if 'idle' in motions else (motions[0] if motions else None)
        if favorite:self.state.react(favorite,now,self.settings.values['reaction']/100,priority=3,duration=6,selected=True)
        else:self.state.message='사용 가능한 모션이 없습니다.'
        self.menu=False
    @property
    def favorite_key(self):
        return {'2d': 'favorites', 'ascii': 'ascii_favorites',
                '3d': 'three_d_favorites'}[self.settings.values['visual_mode']]
    def start_clean(self,now):
        self.cancel();self.menu=False;self.clean_until=now+15;self.gestures.clear()
    @property
    def menu_keys(self):
        first=('visual_mode',) if 'visual_mode' in self.display_actions else ()
        return first+MENU_KEYS+tuple(k for k in self.display_actions if k!='visual_mode')
    def menu_target(self,pos):
        x,y=pos
        if not (0<=x<320 and 0<=y<240):return None
        if y<35:
            left,top,right,bottom=MENU_NEXT_RECT
            return 'next' if left<=x<=right and top<=y<=bottom else 'close'
        start=(self.selected//8)*8
        if 40<=y<40+min(8,len(self.menu_keys)-start)*21:return start+(y-40)//21
        return None
    def change(self):
        key=self.menu_keys[self.selected]
        if key in self.display_actions:
            self.display_actions[key]();return
        if key=='clear_memory':
            self.cancel();self.memories[self.state.character].clear()
            self.state.message='현재 캐릭터의 대화 기억을 지웠습니다.';self.menu=False;return
        if key=='favorite_play':self.play_favorite(time.monotonic());return
        if key=='screen_clean':self.start_clean(time.monotonic());return
        if key=='favorite_select':
            motions=self.available_motions()
            if motions:
                favorites=dict(self.settings.values[self.favorite_key]);old=favorites.get(self.state.character)
                favorites[self.state.character]=motions[(motions.index(old)+1)%len(motions)] if old in motions else motions[0]
                self.settings.update(**{self.favorite_key:favorites})
            return
        if key=='sleep_seconds':
            values=(0,30,60,120,300);self.settings.update(sleep_seconds=values[(values.index(self.settings.values[key])+1)%len(values)]);return
        if key=='emotion_demo':
            moods = tuple(EMOTION_LABELS)
            self.menu = False
            if self.preview_emotion(moods[self.demo_index % len(moods)]):
                self.demo_index += 1
            return
        if key=='brightness' and getattr(self.hw,'hdmi',False):return
        old=self.settings.values[key]
        if key=='character':new=CHARACTERS[(CHARACTERS.index(old)+1)%len(CHARACTERS)]
        elif key in ('volume','brightness','reaction'):new=(old+10)%110
        else:new=not old
        self.settings.update(**{key:new});self.apply_settings()
    def drain_voice_events(self,now):
        while True:
            try:gen,event,value=self.events.get_nowait()
            except queue.Empty:break
            if gen!=self.generation:continue
            if event in ('text_completed','text_error'):
                character=value[0]
                if self.closed or character!=self.state.character or self.chat_status!='thinking':continue
                if event=='text_completed':
                    if self.memory_generation==gen:continue
                    _,text,reply=value
                    self.memory_generation=gen;self.memories[character].remember(text,reply)
                    self.chat_reply=reply;self.chat_error='';self.chat_status='ready'
                    self.state.mood=Mood.IDLE;self.state.message=reply
                    emotion = dialogue.reply_emotion(text, reply) or 'reply'
                    self.state.react(emotion, now, .75, priority=2, duration=3.2)
                else:
                    self.chat_error=value[1];self.chat_status='error'
                    self.state.event('error',now,self.chat_error)
            elif event=='completed_turn':
                character,text,reply=value
                if not self.closed and character==self.state.character and self.memory_generation!=gen:
                    self.memory_generation=gen
                    self.memories[character].remember(text,reply)
                    self.chat_status = 'ready'
                    self.chat_prompt, self.chat_reply = text, reply
            elif event=='audio_on':
                if self.hw:self.hw.speaker(True)
                if value is not None:value.set()
            elif event in ('audio_off','idle'):
                if self.hw:self.hw.speaker(False)
                if event == 'idle':
                    self.state.mood = Mood.IDLE
                    self.state.message = value
                    if self.chat_status == 'ready' and self.memory_generation == gen:
                        emotion = dialogue.reply_emotion(self.chat_prompt, self.chat_reply)
                        if emotion:
                            self.state.react(emotion, now, .75, priority=2, duration=3.2)
            elif event == 'transcribe':
                self.chat_status = 'transcribing'
                self.state.event('think', now, value)
            elif event == 'voice_thinking':
                self.chat_status, self.chat_prompt = 'thinking', value
                self.state.event('think', now, '답변을 준비하고 있어요…')
            else:
                if event == 'listen':
                    self.chat_status = 'listening'
                elif event == 'speak':
                    self.chat_status, self.chat_reply = 'speaking', value
                elif event == 'error':
                    self.chat_status, self.chat_error = 'error', value
                self.state.event(event, now, value)
    def tick(self):
        now=time.monotonic()
        self.drain_voice_events(now)
        if self.hw:
            for e,v in self.hw.poll(now):self.event(e,v)
        panel_open = self.chat_panel_open or self.control_panel_open
        if self.sensor_replay is not None:
            events = self.sensor_replay.poll(now)
            observations = self.sensor_replay.observations
            for name, value in events:
                if (self.menu or self.clean_until or panel_open
                        or self.state.mood in (Mood.LISTEN, Mood.THINK, Mood.SPEAK, Mood.ERROR)):
                    continue
                self.event(name, value)
                if name == 'light' and not self.sleeping:
                    device = self.sensor_replay.last_light_device
                    reading = observations.get(device)
                    if reading is not None:
                        self.replay_light_source = (device, reading.session_id, reading.origin_session_id)
            if self.replay_light_source is not None:
                device, session, origin = self.replay_light_source
                reading = observations.get(device)
                if (reading is None or reading.kind != 'light' or reading.session_id != session
                        or reading.origin_session_id != origin):
                    self.replay_light_source = None
                    self.state.lux = None
                    if self.state.mood == Mood.DARK:
                        self.state.mood = Mood.IDLE
                        self.state.message = ''
        for e,p in self.gestures.tick(now):self.event(e,p)
        if self.clean_until and now>=self.clean_until:
            self.clean_until=0;self.gestures.clear();self.state.event('cancel',now);self.last_input=now
        timeout=self.settings.values['sleep_seconds']
        if timeout and not panel_open and not self.sleeping and not self.clean_until and not self.menu and self.state.mood not in (Mood.LISTEN,Mood.THINK,Mood.SPEAK,Mood.ERROR) and now-self.last_input>=timeout:
            self.sleeping=True;self.gestures.clear();self.state.react('sleepy',now,.4,priority=4,duration=10**9)
        self.state.tick(now)
    def frame(self,elapsed,scene_only=False,output_size=None,neutral_scene=False):
        animation_time=max(0,time.monotonic()-self.state.emotion_start) if self.state.emotion!='neutral' else elapsed
        draw_options = {'theme': self.settings.values['theme'],
                        'scene_time': elapsed if self.settings.values['animation'] else 0}
        if scene_only:
            draw_options['scene_only'] = True
        if self.settings.values['visual_mode']=='ascii' and not (self.menu and not scene_only) and not self.clean_until:
            draw_options.update(ascii_mode=True, output_size=output_size)
        if scene_only and output_size:
            draw_options['output_size'] = output_size
        if neutral_scene:
            im = Image.new('RGB', (320,240), '#101b2c')
        else:
            im=self.renderer.draw(self.state,animation_time if self.settings.values['animation'] else 0,bottom_reserved=40 if self.clean_until and not scene_only else 0,**draw_options)
        if self.menu and not scene_only:
            d=ImageDraw.Draw(im);d.rectangle((0,0,319,239),fill='#152235')
            d.text((14,12),'SETTINGS / close',font=font(14),fill='#d6edf7')
            d.rounded_rectangle(MENU_NEXT_RECT,5,fill='#344e66')
            d.text((294,18),'>',anchor='mm',font=font(14),fill='#d6edf7')
            for n in range((self.selected//8)*8,min(len(self.menu_keys),(self.selected//8+1)*8)):
                k=self.menu_keys[n];y=40+(n%8)*21
                if n==self.selected:d.rounded_rectangle((8,y,312,y+20),5,fill='#344e66')
                value=self.settings.values[self.favorite_key].get(self.state.character,'NONE') if k=='favorite_select' else self.settings.values.get(k,'RUN')
                if k=='brightness' and getattr(self.hw,'hdmi',False):value='MONITOR CONTROL'
                label=k.replace('_',' ') if k in self.display_actions else k
                d.text((16,y+5),f'{label.upper():12} {value}',font=font(12),fill='white')
            hint='Tap row: change / >: next / title: close' if self.display_actions else 'MENU: next / PTT: change / BACK: close'
            d.text((12,218),hint,font=font(10),fill='#a1c9de')
        if self.clean_until and not scene_only:
            d=ImageDraw.Draw(im);d.rectangle((0,204,319,239),fill='#24344a')
            d.text((12,210),f'청소 모드 {max(0,int(self.clean_until-time.monotonic())+1)}초 / BACK·ESC 취소',font=font(12),fill='white')
        return im
    def close(self):
        if self.closed:return
        self.closed=True
        try:
            self.cancel()
            for memory in self.memories.values():memory.clear()
            if self.thread:
                self.thread.join(timeout=3)
                if self.thread.is_alive():raise TimeoutError('Voice worker did not stop within 3 seconds')
        finally:
            if self.hw:self.hw.close()

def load_json(path):return json.loads(Path(path).read_text(encoding='utf-8'))

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--mode',choices=['desktop','demo','pi','hdmi'],default='desktop')
    p.add_argument('--sensor-replay', type=Path, help='Replay a JSONL v1 input log in desktop/HDMI mode')
    p.add_argument('--replay-speed', type=float, default=1.0, help='Sensor replay speed multiplier')
    p.add_argument('--config',default=str(ROOT/'config/example.json'))
    p.add_argument('--personas',default=str(ROOT/'config/personas.json'))
    p.add_argument('--settings',default='~/.config/pocket-pi/settings.json')
    p.add_argument('--assets',help='Local-only skin root: CHARACTER/STATE.png')
    p.add_argument('--original-ascii-assets', type=Path, help='Private offline publisher ASCII assets prepared for this release')
    p.add_argument('--three-d-assets',help='Reviewed private GLB/vendor directory for optional 3D display')
    from .ascii_cache import DEFAULT_CACHE
    p.add_argument('--ascii-cache',default=DEFAULT_CACHE,
                   help=f'Private asset cache created by ascii_prepare (default: {DEFAULT_CACHE})')
    p.add_argument('--output',default='demo-output')
    p.add_argument('--fullscreen',action='store_true',help='Start desktop/HDMI fullscreen; F11 toggles, Escape exits fullscreen')
    p.add_argument('--window-size',default='640x480',help='Initial desktop/HDMI window WIDTHxHEIGHT')
    p.add_argument('--hardware-confirmed',action='store_true',help='Required after wiring/power checks; does not certify hardware')
    args=p.parse_args(argv);cfg=load_json(args.config);personas=load_json(args.personas)
    if args.mode=='pi' and not args.hardware_confirmed:p.error('Pi mode requires --hardware-confirmed after physical checks')
    from .peripherals import validate_peripherals, peripherals_enabled
    peripheral_cfg=cfg.get('peripherals',{})
    try:
        validate_voice_config(cfg.get('voice',{}),cfg.get('audio',{}))
        validate_text_chat_config(cfg.get('text_chat',{}))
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
    replay = None
    if args.sensor_replay:
        if args.mode not in ('desktop','hdmi') or enabled:
            p.error('Sensor replay requires desktop or HDMI mode with hardware peripherals disabled')
        from .sensor_input import make_replay
        try:
            replay = make_replay(args.sensor_replay, speed=args.replay_speed)
        except (OSError, ValueError) as exc:
            p.error(str(exc))
    elif args.replay_speed != 1.0:
        p.error('--replay-speed requires --sensor-replay')
    hw=None;app=None
    try:
        if args.mode=='pi':
            from .hardware import PiHardware
            hw=PiHardware(cfg.get('hardware',{}))
        elif args.mode=='hdmi':
            from .peripherals import BreadboardHardware
            hw=BreadboardHardware(peripheral_cfg)
        app=App(Settings(args.settings),cfg,personas,Renderer(args.assets, ascii_cache=args.ascii_cache),hw)
        app.sensor_replay = replay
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
                    'Pocket Pi Companion • HDMI' if args.mode=='hdmi' else 'Pocket Pi Companion • desktop',
                    three_d_assets=args.three_d_assets,
                    **({'original_ascii_assets': args.original_ascii_assets} if args.original_ascii_assets else {}))
            except Exception as exc:
                raise RuntimeError('Cannot open graphical window. Run in the Pi local desktop session; '
                                   'SSH login alone does not select the physical HDMI display. '
                                   f'Original error: {exc}') from exc
            display.run()
    finally:
        if app and not app.closed:app.close()
        elif hw:hw.close()

if __name__=='__main__':main()


