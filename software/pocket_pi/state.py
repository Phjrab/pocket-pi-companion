from dataclasses import dataclass
from enum import Enum

class Mood(str, Enum):
    IDLE='idle'; LISTEN='listen'; THINK='think'; SPEAK='speak'; TOUCH='touch'; TILT='tilt'; DARK='dark'; ERROR='error'

CHARACTERS = ('usagi', 'chiikawa', 'speaki')

@dataclass
class Companion:
    character: str = 'usagi'
    mood: Mood = Mood.IDLE
    message: str = 'Ready for a little conversation'
    lux: float = 100.0
    tilt: float = 0.0
    expires: float = 0.0
    def event(self, name, now, value=None):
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
        if self.expires and now >= self.expires:
            self.mood = Mood.DARK if self.lux < 10 else Mood.IDLE
            self.expires = 0
