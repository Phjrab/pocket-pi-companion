from dataclasses import dataclass
from enum import Enum

class Mood(str, Enum):
    IDLE='idle'; LISTEN='listen'; THINK='think'; SPEAK='speak'; TOUCH='touch'; TILT='tilt'; DARK='dark'; ERROR='error'

CHARACTERS = ('usagi', 'chiikawa', 'speaki', 'hachiware', 'kurimanju')

@dataclass
class Companion:
    character: str = 'usagi'
    mood: Mood = Mood.IDLE
    message: str = 'Ready for a little conversation'
    lux: float = 100.0
    tilt: float = 0.0
    expires: float = 0.0
    emotion: str = 'neutral'
    intensity: float = 0.0
    emotion_until: float = 0.0
    emotion_start: float = 0.0
    peak: float = 0.0
    priority: int = 0
    selected_motion: str | None = None
    def react(self,emotion,now,strength=1,priority=1,duration=3,*,selected=False):
        if self.mood in (Mood.LISTEN,Mood.THINK,Mood.SPEAK,Mood.ERROR):return False
        if emotion==self.emotion and now<self.emotion_until and priority<=self.priority:return False
        if priority<self.priority and now<self.emotion_until:return False
        self.emotion=emotion;self.peak=max(0,min(1,strength));self.intensity=self.peak
        self.selected_motion = emotion if selected else None
        self.emotion_start=now;self.emotion_until=now+duration;self.priority=priority
        return True
    def event(self, name, now, value=None):
        if name in ('cancel','listen','think','speak','error'):
            self.selected_motion=None
            self.emotion='neutral';self.intensity=0;self.emotion_until=0;self.priority=0
        if name == 'next':
            self.character = CHARACTERS[(CHARACTERS.index(self.character)+1)%len(CHARACTERS)]
        elif name == 'cancel':
            self.mood, self.message, self.expires = Mood.IDLE, 'Cancelled', 0
        elif name == 'light':
            self.lux = max(0,float(value))
            if self.mood in (Mood.IDLE, Mood.DARK): self.mood = Mood.DARK if self.lux < 10 else Mood.IDLE
        elif name == 'tilt':
            self.tilt = float(value)
            if abs(self.tilt) > 25 and self.mood in (Mood.IDLE, Mood.DARK, Mood.TILT):
                self.mood, self.message, self.expires = Mood.TILT, 'Whoa, a little tilt!', now+1.5
        elif name in ('touch','listen','think','speak','error'):
            self.mood = Mood(name)
            if value is not None: self.message = str(value)[:300]
            self.expires = now+2 if name == 'touch' else 0
    def tick(self, now):
        if self.emotion_until:
            self.intensity=self.peak*max(0,(self.emotion_until-now)/(self.emotion_until-self.emotion_start))
            if now>=self.emotion_until:
                self.selected_motion=None
                self.emotion='neutral';self.emotion_until=0;self.priority=0
                if self.mood in (Mood.TOUCH,Mood.TILT):self.mood=Mood.IDLE;self.expires=0
        if self.expires and now >= self.expires:
            self.mood = Mood.DARK if self.lux < 10 else Mood.IDLE
            self.expires = 0

