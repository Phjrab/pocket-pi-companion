"""Lightweight whole-sprite choreography, not new hand-drawn source frames.

All presets use the existing idle art. Names are deliberately separate from
manifest expressions: an authored expression always takes precedence.
"""
from dataclasses import dataclass
import math

@dataclass(frozen=True)
class Motion:
    kind: str
    x: float = 0
    y: float = 0
    speed: float = 1

# Six intentionally distinct, selectable presets for each character.
MOTIONS = {
    'usagi': {
        'motion_hop': Motion('hop', y=16, speed=1.4),
        'motion_dash': Motion('sway', x=28, speed=1.4),
        'motion_dance': Motion('dance', x=16, y=9, speed=1.2),
        'motion_peek': Motion('peek', x=23, speed=.6),
        'motion_cheer': Motion('hop', y=23, speed=2),
        'motion_sway': Motion('sway', x=11, speed=.65),
    },
    'chiikawa': {
        'motion_tiny_hop': Motion('hop', y=7, speed=.8),
        'motion_shy_sway': Motion('sway', x=6, speed=.55),
        'motion_startle': Motion('startle', x=4, y=9, speed=1),
        'motion_nod': Motion('nod', y=6, speed=.8),
        'motion_peek': Motion('peek', x=12, speed=.4),
        'motion_drowsy': Motion('nod', y=8, speed=.3),
    },
    'speaki': {
        'motion_greeting': Motion('hop', y=9, speed=.8),
        'motion_patrol': Motion('sway', x=22, speed=.45),
        'motion_proud': Motion('dance', x=8, y=6, speed=.7),
        'motion_check': Motion('peek', x=16, speed=.65),
        'motion_rest': Motion('nod', y=5, speed=.3),
        'motion_ready': Motion('hop', y=12, speed=1.2),
    },
}

IDLE = {
    'usagi': ('motion_sway', 'motion_peek', 'motion_hop'),
    'chiikawa': ('motion_shy_sway', 'motion_peek', 'motion_nod'),
    'speaki': ('motion_rest', 'motion_check', 'motion_patrol'),
}

def names(character):
    return tuple(MOTIONS.get(character, {}))

def select(character, mood, emotion, elapsed):
    """Return preset and local clock; neutral idle gets quiet separated gestures."""
    choices = MOTIONS.get(character, {})
    if emotion in choices:
        return choices[emotion], max(0, elapsed)
    if emotion != 'neutral' or mood != 'idle' or character not in IDLE:
        return None, 0
    elapsed = max(0, elapsed)
    # 12-second slots: eight quiet seconds followed by a four-second gesture.
    slot = int(elapsed // 12)
    local = elapsed % 12 - 8
    if local < 0:
        return None, 0
    return choices[IDLE[character][slot % len(IDLE[character])]], local

def offset(motion, elapsed):
    """Bounded translation in logical pixels, fading in/out every four seconds."""
    t = max(0, elapsed) % 4
    envelope = math.sin(math.pi * t / 4) ** 2
    phase = t * math.tau * motion.speed
    x = y = 0.0
    if motion.kind == 'hop': y = -motion.y * abs(math.sin(phase))
    elif motion.kind == 'sway': x = motion.x * math.sin(phase)
    elif motion.kind == 'dance':
        x = motion.x * math.sin(phase); y = -motion.y * abs(math.sin(phase * 2))
    elif motion.kind == 'peek': x = motion.x * math.sin(phase) ** 3
    elif motion.kind == 'nod': y = motion.y * (1 - math.cos(phase)) / 2
    elif motion.kind == 'startle':
        x = motion.x * math.sin(phase * 5); y = -motion.y * abs(math.sin(phase))
    return x * envelope, y * envelope
