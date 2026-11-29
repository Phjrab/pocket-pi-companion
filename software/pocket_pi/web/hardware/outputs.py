import random
from collections import deque

from .frames import draw_tree_star, reveal_tree, snow_frame, tree_background
from .keypad import mole_frame
from .music import TREE_STAR_BEAT, articulated_frames, buzzer_arrangement, buzzer_notes, tree_event_frames


class Outputs:
    """Non-blocking output sequencer. Only the live worker touches the handles."""
    def __init__(self, audio_lock):
        self.audio_lock = audio_lock
        self.queue = deque(maxlen=5)
        self.playing = None
        self.frame_due = self.led_until = 0
        self.led_owner = None
        self.drawing = None
        self.led_on = False
        self.shown = None
        self.mole = None
        self.tree = None
        self.audio_held = False
        self.feedback = ""

    def enqueue(self, owner, kind, frames, mono):
        pending_kind = self.playing[1] if self.playing else self.queue[0][1] if self.queue else None
        if (pending_kind and (kind != "piano" or pending_kind != "piano")) or len(self.queue) == self.queue.maxlen:
            return False
        self.queue.append((owner, kind, frames, mono))
        return True

    def cancel(self, owner=None):
        self.queue = deque((item for item in self.queue if owner is not None and item[0] != owner), maxlen=5)
        if self.playing and (owner is None or self.playing[0] == owner):
            self.playing = (*self.playing[:2], iter(()))
            self.frame_due = 0
        if self.tree and (owner is None or self.tree[0] == owner):
            self.tree = None
        if owner is None or self.led_owner == owner:
            self.led_until, self.led_owner = 0, None

    def start_tree(self, owner, now, melody, hardware):
        notes = buzzer_notes(melody)
        mono = articulated_frames(((pitch,), duration) for pitch, duration in notes)
        active = hardware["buzzer"]["state"] == "ready"
        if active and not self.enqueue(owner, "tree", tree_event_frames(notes), mono):
            return False
        if hardware["oled"]["state"] == "ready":
            rng = random.Random()
            flakes = [(rng.randrange(128), rng.randrange(64), rng.randrange(1, 4)) for _ in range(22)]
            star_at = sum(duration for _, duration in notes[:TREE_STAR_BEAT])
            duration = sum(duration for _, duration in notes)
            self.tree = (owner, now, duration, star_at, tree_background(), flakes)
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

    def advance(self, live, now):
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
            frame = next(self.playing[2], None)
            if frame is None or not buzzers:
                self._audio_done(live, now)
            else:
                pitches, duration = frame
                try:
                    for index, buzzer in enumerate(buzzers):
                        pitch = pitches[index] if index < len(pitches) else 0
                        if pitch:
                            buzzer.frequency = pitch
                        buzzer.value = .3 if pitch else 0
                    self.frame_due = now + duration
                except Exception as exc:
                    live.fail("buzzer", now, exc)
                    self._audio_done(live, now)

        led = live.output("led")
        led_on = now < self.led_until or self.playing is not None and self.playing[1] in ("tree", "music")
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
        frame = self.drawing or bytes(1024)
        if self.mole is not None:
            frame = mole_frame(self.mole)
        if self.tree:
            _, start, duration, star_at, background, flakes = self.tree
            elapsed = now - start
            if elapsed >= duration:
                self.tree = None
            else:
                visible = reveal_tree(background, elapsed / max(.1, star_at))
                if elapsed >= star_at:
                    draw_tree_star(visible)
                frame = bytes(snow_frame(visible, flakes, int(elapsed * 12)))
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
