"""Lightweight whole-sprite choreography, not new hand-drawn source frames.

All presets use the existing idle art. Names are deliberately separate from
manifest expressions: an authored expression always takes precedence.
"""
from dataclasses import dataclass
import math

EMOTION_LABELS = {
    'happy': '기쁨', 'excited': '신남', 'proud': '뿌듯함', 'grateful': '고마움',
    'affectionate': '애정', 'curious': '호기심', 'playful': '장난기', 'shy': '수줍음',
    'surprised': '놀람', 'worried': '걱정', 'sad': '슬픔', 'disappointed': '아쉬움',
    'frustrated': '답답함', 'relieved': '안도', 'calm': '평온', 'sleepy': '졸림',
}

# Legacy sprite cues still occur in personalized gesture settings.
SPRITE_EMOTIONS = {
    'motion_hop': 'happy', 'motion_tiny_hop': 'happy', 'motion_dash': 'excited',
    'motion_cheer': 'proud', 'motion_dance': 'playful', 'motion_shy_sway': 'shy',
    'motion_nod': 'grateful', 'motion_peek': 'curious', 'motion_sway': 'calm',
    'motion_drowsy': 'sleepy', 'motion_startle': 'surprised', 'wave': 'affectionate',
    'hop': 'excited', 'pet': 'affectionate',
}

@dataclass(frozen=True)
class Motion:
    kind: str
    x: float = 0
    y: float = 0
    speed: float = 1

# A matching authored expression plays first. Other characters and older
# ASCII caches borrow the nearest available expression and its body gesture.
@dataclass(frozen=True)
class EmotionPose:
    source: str
    motion: Motion
    lean: int = 0  # degrees counterclockwise, around the original artwork


EMOTION_POSES = {
    'happy': EmotionPose('happy', Motion('hop', y=8, speed=.9)),
    'excited': EmotionPose('hop', Motion('dance', x=9, y=16, speed=1.45), -4),
    'proud': EmotionPose('happy', Motion('hop', y=5, speed=.45), -6),
    'grateful': EmotionPose('happy', Motion('nod', y=14, speed=.85), 7),
    'affectionate': EmotionPose('wave', Motion('sway', x=15, speed=.55), 11),
    'curious': EmotionPose('listen', Motion('peek', x=19, speed=.55), -15),
    'playful': EmotionPose('happy', Motion('dance', x=19, y=8, speed=1.1), -10),
    'shy': EmotionPose('idle', Motion('peek', x=11, speed=.37), 13),
    'surprised': EmotionPose('hop', Motion('startle', x=6, y=18, speed=1.3), 4),
    'worried': EmotionPose('sad', Motion('sway', x=6, speed=1.55), -8),
    'sad': EmotionPose('sad', Motion('nod', y=9, speed=.36), 3),
    'disappointed': EmotionPose('sad', Motion('nod', y=17, speed=.54), 9),
    'frustrated': EmotionPose('sad', Motion('startle', x=10, y=3, speed=.85), -5),
    'relieved': EmotionPose('happy', Motion('nod', y=8, speed=.6), -3),
    'calm': EmotionPose('idle', Motion('sway', x=4, speed=.4)),
    'sleepy': EmotionPose('sleepy', Motion('nod', y=11, speed=.26), 14),
}

def expression_pose(emotion):
    return EMOTION_POSES.get('happy' if emotion == 'reply' else emotion)


# Six selectable presets for characters with procedural 2D motion.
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
        'motion_tiny_hop': Motion('hop', y=16, speed=.8),
        'motion_shy_sway': Motion('sway', x=12, speed=.55),
        'motion_startle': Motion('startle', x=7, y=18, speed=1),
        'motion_nod': Motion('nod', y=18, speed=.8),
        'motion_peek': Motion('peek', x=17, speed=.4),
        'motion_drowsy': Motion('nod', y=18, speed=.3),
    },
}

IDLE = {
    'usagi': ('motion_sway', 'motion_peek', 'motion_hop'),
    'chiikawa': ('motion_shy_sway', 'motion_peek', 'motion_nod'),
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
