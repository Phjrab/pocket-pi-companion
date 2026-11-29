"""Desk Mate keypad game rules and piano arrangements."""
import random
import threading
import time
from collections import deque
from uuid import uuid4

from .frames import PAGES, WIDTH, pixel
from .music import articulated_frames, pitch_frequency


# Face of the module with its connector above the buttons, as mounted on the desk.
KEYPAD_FACE = tuple(4 * (3 - col) + row for row in range(4) for col in range(4))
MODES = ("piano", "mole", "math", "quiz")
VOICES = ("single", "chord", "arpeggio")
WORDS = (
    ("focus", "집중하다"), ("improve", "향상시키다"), ("remember", "기억하다"),
    ("explain", "설명하다"), ("compare", "비교하다"), ("choose", "선택하다"),
    ("practice", "연습하다"), ("prepare", "준비하다"), ("mistake", "실수"),
    ("answer", "답"), ("reason", "이유"), ("progress", "진전"),
)


def piano_notes(index, octave, voice):
    lead = pitch_frequency(60 + index + 12 * octave)
    bass = pitch_frequency(48 + index + 12 * octave)
    harmony = pitch_frequency(67 + index + 12 * octave)
    mono = list(articulated_frames([((lead,), .19)]))
    if voice == "arpeggio":
        return [((lead, 0, 0), .10), ((0, bass, 0), .10), ((0, 0, harmony), .14), ((0, 0, 0), .035)], mono
    pitches = (lead, bass, harmony) if voice == "chord" else (lead, 0, 0)
    return list(articulated_frames([(pitches, .24 if voice == "chord" else .19)])), mono


def mole_frame(target):
    frame = bytearray(WIDTH * PAGES)
    for row in range(5):
        for x in range(20, 109):
            pixel(frame, x, 4 + 14 * row)
    for col in range(5):
        for y in range(4, 61):
            pixel(frame, 20 + 22 * col, y)
    position = KEYPAD_FACE.index(target)
    x0 = 20 + 22 * (position % 4)
    y0 = 4 + 14 * (position // 4)
    for y in range(3, 12):
        for x in range(6, 17):
            if (x - 11) ** 2 + (y - 7) ** 2 <= 23:
                pixel(frame, x0 + x, y0 + y)
    return bytes(frame)


class KeypadConsole:
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.lock = threading.Lock()
        self.session = uuid4().hex
        self.sequence = 0
        self.key = None
        self.piano_events = deque(maxlen=24)
        self.feedback = ""
        self.mode, self.voice, self.octave = "piano", "single", 0
        self.score = self.combo = 0
        self.random = random.Random()
        self.target, self.expiry = None, 0
        self.question, self.choices, self.answer = None, [], None
        self.word_order = list(range(len(WORDS)))
        self.random.shuffle(self.word_order)
        self.word_number = 0
        self.current_word = None
        self.retry = {}

    def cycle(self):
        with self.lock:
            self._set_mode(MODES[(MODES.index(self.mode) + 1) % len(MODES)])
            return self._snapshot()

    def _next_target(self):
        options = [key for key in range(16) if key != self.target]
        self.target = self.random.choice(options)
        self.expiry = self.clock() + max(.65, 2.0 - .06 * self.combo)

    def _advance(self):
        if self.mode == "mole" and self.clock() >= self.expiry:
            self.combo = 0
            self._next_target()

    def _next_math(self):
        left, right = (self.random.randint(2, 12) for _ in range(2))
        answer = left * right
        pool = [value for value in range(max(1, answer - 16), answer + 17) if value != answer]
        self.choices = self.random.sample(pool, 15) + [answer]
        self.random.shuffle(self.choices)
        self.answer = self.choices.index(answer)
        self.question = f"{left} × {right} = ?"

    def _next_word(self, forced=None):
        pending = next((index for index, due in self.retry.items() if due <= self.word_number), None)
        index = forced if forced is not None else pending
        if index is None:
            index = self.word_order[self.word_number % len(WORDS)]
        if index == self.current_word and forced is None and pending is None:
            index = self.word_order[(self.word_number + 1) % len(WORDS)]
        self.current_word = index
        word, answer = WORDS[index]
        self.choices = self.random.sample([meaning for _, meaning in WORDS if meaning != answer], 3) + [answer]
        self.random.shuffle(self.choices)
        self.answer = self.choices.index(answer)
        self.question = word

    def _set_mode(self, mode):
        if mode == self.mode:
            return
        self.mode = mode
        self.key = None
        self.piano_events.clear()
        self.sequence += 1
        self.score = self.combo = 0
        self.feedback = ""
        if mode == "mole":
            self._next_target()
        elif mode == "math":
            self._next_math()
        elif mode == "quiz":
            self._next_word()

    def update(self, *, mode=None, voice=None, retry=False):
        with self.lock:
            if mode is not None:
                self._set_mode(mode)
            if voice is not None and voice != self.voice:
                self.voice = voice
                self.key = None
                self.sequence += 1
            if retry and self.mode == "quiz" and self.retry:
                self._next_word(next(iter(self.retry)))
                self.feedback = "틀렸던 단어를 다시 풀어 보세요."

            return self._snapshot()

    def press(self, key, play=None):
        with self.lock:
            self._advance()
            self.sequence += 1
            self.key, self.feedback = key, ""
            if key == 15 and self.mode in ("piano", "quiz"):
                self._set_mode(MODES[(MODES.index(self.mode) + 1) % len(MODES)])
            elif self.mode == "piano":
                if key in (13, 14):
                    self.octave = min(1, max(-1, self.octave + (1 if key == 14 else -1)))
                elif play is not None and not play(*piano_notes(key, self.octave, self.voice)):
                    self.feedback = "다른 소리가 재생 중이에요."
                else:
                    self.piano_events.append({"sequence": self.sequence, "key": key})
            elif self.mode == "mole":
                self._score(key == self.target)
                self._next_target()
            elif self.mode == "math":
                answer = self.choices[self.answer]
                self._score(key == self.answer, answer)
                self._next_math()
            elif key < 4:
                correct = key == self.answer
                self._score(correct, self.choices[self.answer])
                self.word_number += 1
                if correct:
                    self.retry.pop(self.current_word, None)
                else:
                    self.retry[self.current_word] = self.word_number + 3
                self._next_word()

            return self._snapshot()

    def _score(self, correct, answer=None):
        if correct:
            self.combo += 1
            self.score += 1
            self.feedback = "정답!"
        else:
            self.combo = 0
            self.feedback = "빗나갔어요." if answer is None else f"정답은 {answer}이에요."

    def _snapshot(self):
        quiz = self.mode == "quiz"
        return {"session": self.session, "sequence": self.sequence, "mode": self.mode,
                "voice": self.voice, "octave": self.octave, "key": self.key, "feedback": self.feedback,
                "pianoEvents": list(self.piano_events),
                "score": self.score, "combo": self.combo, "target": self.target if self.mode == "mole" else None,
                "question": self.question if self.mode in ("math", "quiz") else None,
                "choices": self.choices.copy() if self.mode in ("math", "quiz") else [],
                "retry": len(self.retry) if quiz else 0}

    def snapshot(self):
        with self.lock:
            self._advance()
            return self._snapshot()
