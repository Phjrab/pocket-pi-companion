import random
from collections import deque
from dataclasses import dataclass

from PIL import Image, ImageDraw

from .frames import HEIGHT, WIDTH, climate_frame, draw_tree_star, pixel, reveal_tree, snow_frame, tree_background
from .keypad import mole_frame
from .music import TREE_STAR_BEAT, articulated_frames, buzzer_arrangement, buzzer_notes, tree_event_frames


def rps_score_frame(score):
    image = Image.new("1", (WIDTH, HEIGHT))
    draw = ImageDraw.Draw(image)
    draw.text((4, 4), "ROCK PAPER SCISSORS", fill=1)
    draw.line((4, 17, 123, 17), fill=1)
    for y, label, key in ((22, "YOU", "user"), (35, "MATE", "character"), (48, "DRAW", "draws")):
        draw.text((15, y), label, fill=1)
        draw.text((86, y), str(score[key]), fill=1)
    frame = bytearray(WIDTH * HEIGHT // 8)
    for y in range(HEIGHT):
        for x in range(WIDTH):
            if image.getpixel((x, y)):
                pixel(frame, x, y)
    return bytes(frame)


@dataclass
class TreeEffect:
    owner: tuple
    started: float
    duration: float
    star_at: float
    lights_led: bool
    background: bytearray | None
    flakes: list


class Outputs:
    """Non-blocking output sequencer. Only the live worker touches the handles."""
    def __init__(self, audio_lock):
        self.audio_lock = audio_lock
        self.queue = deque(maxlen=5)
        self.playing = None
        self.music_volume = 100
        self.applied_music_volume = None
        self.music_pitches = ()
        self.frame_due = self.led_until = 0
        self.led_owner = None
        self.hand_led = None
        self.hand_score = None
        self.idle_character = None
        self.drawing = None
        self.led_on = False
        self.shown = None
        self.mole = None
        self.tree = None
        self.audio_held = False
        self.feedback = ""
        # A self-test frame briefly takes the OLED over everything else.
        self.selftest_frame = None
        self.selftest_until = 0

    def enqueue(self, owner, kind, frames, mono):
        if kind != "hand" and (self.playing and self.playing[1] == "hand"
                               or self.queue and self.queue[0][1] == "hand"):
            # A gesture chirp never delays a user-requested sound.
            self.cancel(kind="hand")
            playing = self.playing if self.playing and self.playing[1] != "hand" else None
        else:
            playing = self.playing
        pending_kind = playing[1] if playing else self.queue[0][1] if self.queue else None
        if (pending_kind and (kind != "piano" or pending_kind != "piano")) or len(self.queue) == self.queue.maxlen:
            return False
        self.queue.append((owner, kind, frames, mono))
        return True

    def cancel(self, owner=None, kind=None):
        def matches(item_owner, item_kind):
            return (owner is None or item_owner == owner) and (kind is None or item_kind == kind)

        self.queue = deque((item for item in self.queue if not matches(*item[:2])), maxlen=5)
        if self.playing and matches(*self.playing[:2]):
            self.playing = (*self.playing[:2], iter(()))
            self.frame_due = 0
        if self.tree and matches(self.tree.owner, "tree"):
            self.tree = None
        if kind is None and (owner is None or self.led_owner == owner):
            self.led_until, self.led_owner = 0, None
        if kind is None:
            if self.hand_led and (owner is None or self.hand_led[0] == owner):
                self.hand_led = None
            if self.hand_score and (owner is None or self.hand_score[0] == owner):
                self.hand_score = None

    def hand_effect(self, owner, now, tones, flash, hardware):
        if self.tree or (self.playing and self.playing[1] != "hand") or (self.queue and self.queue[0][1] != "hand"):
            return dict(buzzer=False, led=False)
        buzzer = hardware["buzzer"]["state"] == "ready" and self.enqueue(owner, "hand", None, iter(tones))
        led = flash and now >= self.led_until and hardware["led"]["state"] == "ready"
        if led:
            self.hand_led = (owner, now + .30)
        return dict(buzzer=buzzer, led=led)

    def start_tree(self, owner, now, melody, hardware):
        if self.tree and now - self.tree.started < self.tree.duration:
            return False
        notes = buzzer_notes(melody)
        mono = articulated_frames(((pitch,), duration) for pitch, duration in notes)
        active = hardware["buzzer"]["state"] == "ready"
        if active and not self.enqueue(owner, "tree", tree_event_frames(notes), mono):
            return False
        oled = hardware["oled"]["state"] == "ready"
        led = hardware["led"]["state"] == "ready"
        if oled or led:
            rng = random.Random()
            flakes = [(rng.randrange(128), rng.randrange(64), rng.randrange(1, 4)) for _ in range(22)] if oled else []
            star_at = sum(duration for _, duration in notes[:TREE_STAR_BEAT])
            duration = sum(duration for _, duration in notes)
            self.tree = TreeEffect(owner, now, duration, star_at, led, tree_background() if oled else None, flakes)
        return True

    def music(self, owner, kind, melody):
        notes = buzzer_notes(melody)
        mono = list(articulated_frames(((pitch,), duration) for pitch, duration in notes))
        trio = buzzer_arrangement(kind, melody)
        return self.enqueue(owner, "music", trio, mono)

    def _audio_done(self, live, now):
        try:
            for buzzer in live.output("buzzer") or []:
                buzzer.off()
        except Exception as exc:
            live.fail("buzzer", now, exc)
        finally:
            self.playing = None
            if self.audio_held:
                self.audio_lock.release()
                self.audio_held = False

    def advance(self, live, now, climate=None, *, show_drawing=True):
        buzzers = live.output("buzzer")
        if self.playing is None and self.queue:
            owner, kind, frames, mono = self.queue.popleft()
            if not buzzers:
                self.feedback = "부저를 사용할 수 없어요."
            elif self.audio_lock.acquire(blocking=False):
                self.audio_held = True
                self.playing = (owner, kind, iter(frames if len(buzzers) == 3 and frames is not None else mono))
                self.frame_due = 0
                self.feedback = ""
            else:
                self.feedback = "음성 재생 중이에요."
                self.queue.clear()
        if self.playing and now >= self.frame_due:
            _, kind, frames = self.playing
            # Anchor successive music frames to the first tick rather than
            # accumulating polling delays over a whole song. If a tick is
            # late, discard expired slices instead of shifting the score.
            due = self.frame_due if kind == "music" and self.frame_due else now
            frame = next(frames, None)
            while kind == "music" and buzzers and frame is not None and due + frame[1] <= now:
                due += frame[1]
                frame = next(frames, None)
            if frame is None or not buzzers:
                self._audio_done(live, now)
            else:
                pitches, duration = frame
                duty = self.music_volume / 200 if kind == "music" else .3
                if kind == "music":
                    self.music_pitches = pitches
                    self.applied_music_volume = self.music_volume
                try:
                    for index, buzzer in enumerate(buzzers):
                        pitch = pitches[index] if index < len(pitches) else 0
                        if pitch:
                            buzzer.frequency = pitch
                        buzzer.value = duty if pitch else 0
                    self.frame_due = due + duration
                except Exception as exc:
                    live.fail("buzzer", now, exc)
                    self._audio_done(live, now)

        elif (self.playing and self.playing[1] == "music"
              and self.music_volume != self.applied_music_volume):
            try:
                for buzzer, pitch in zip(buzzers, self.music_pitches):
                    buzzer.value = self.music_volume / 200 if pitch else 0
                self.applied_music_volume = self.music_volume
            except Exception as exc:
                live.fail("buzzer", now, exc)
                self._audio_done(live, now)

        tree = self.tree
        elapsed = now - tree.started if tree else 0
        if tree and elapsed >= tree.duration:
            self.tree = tree = None
        if self.hand_led and now >= self.hand_led[1]:
            self.hand_led = None
        if self.hand_score and now >= self.hand_score[1]:
            self.hand_score = None
        led = live.output("led")
        led_on = (now < self.led_until or self.hand_led is not None or bool(tree and tree.lights_led)
                  or self.playing is not None and self.playing[1] == "music")
        if led is None:
            self.led_on = False
        elif self.led_on != led_on:
            try:
                led.value = led_on
                self.led_on = led_on
            except Exception as exc:
                live.fail("led", now, exc)

        if live.output("oled") is None:
            self.shown = None
            return
        if self.selftest_frame is not None and now < self.selftest_until:
            frame = self.selftest_frame
        elif tree and tree.background is not None:
            visible = reveal_tree(tree.background, elapsed / max(.1, tree.star_at))
            if elapsed >= tree.star_at:
                draw_tree_star(visible)
            frame = bytes(snow_frame(visible, tree.flakes, int(elapsed * 12)))
        elif self.mole is not None:
            frame = mole_frame(self.mole)
        elif self.hand_score:
            frame = self.hand_score[2]
        elif show_drawing and self.drawing is not None:
            frame = self.drawing
        elif self.idle_character is not None:
            frame = self.idle_character
        else:
            values = climate or {}
            frame = climate_frame(values.get("temperature_c"), values.get("humidity_percent"))
        return frame if frame != self.shown else None

    def show(self, live, frame, now):
        if frame is None:
            return
        try:
            live.output("oled").show(frame)
            self.shown = frame
        except Exception as exc:
            live.fail("oled", now, exc)
            self.shown = None

    def close(self, live, now):
        self._audio_done(live, now)
        live.close()
