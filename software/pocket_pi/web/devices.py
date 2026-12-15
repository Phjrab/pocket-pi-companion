"""Device modes, input ownership and the browser tools API."""
import logging
import threading
import time
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import uuid4

from flask import jsonify, render_template, request

from ..persona_speech import Expression, choose_expression
from .state import CHARACTERS
from .hardware.frames import character_frame
from .hardware.input import Inputs, LogReplay, validate_sample
from .hardware.keypad import KEYPAD_FACE, MODES, VOICES, KeypadConsole, piano_notes
from .hardware.light_advice import LightAdvice, calibrated_percent
from .hardware.live import LiveDevices
from .hardware.music import PRESETS, TREE_STAR_BEAT, parse_melody, parse_score, tree_star_notes
from .hardware.observations import hardware_observations
from .hardware.oled_art import prepare_geometry, preset_drawing, render_oled_drawing
from .hardware.outputs import Outputs, rps_score_frame
from .hardware.profile import DEFAULTS, load_profile
from .hardware import selftest


LOG = logging.getLogger(__name__)
LEASE_SECONDS = 3
TREE_MELODY = PRESETS["carol"][1] * 3
HAND_TONES = {
    "thumbs_up": (((660,), .06), ((880,), .08)),
    "high_five": (((784,), .05), ((1047,), .08)),
    "countdown_3": (((523,), .08),),
    "countdown_2": (((587,), .08),),
    "countdown_1": (((659,), .08),),
}
HAND_ACTIVITIES = {"idle", "sleep", "sleeping", "touch"}
SENSOR_INTENTS = {
    "touch": "greeting", "longpress": "agreement", "climate": "comfort",
    "tilt": "surprise", "light": "sleepy",
}


REACTION_REASONS = {
    "greeting": "터치가 느껴졌어요.", "agreement": "버튼을 길게 눌렀어요.",
    "surprise": "기기가 기울었어요.", "sleepy": "주변이 어두워요.",
    "joy": "주변이 밝아요.", "hot": "한동안 기온이 높았어요.",
    "humid": "한동안 습도가 높았어요.", "cold": "한동안 기온이 낮았어요.",
    "comfort": "온습도 센서에 반응했어요.",
}


@dataclass(frozen=True)
class StageReaction:
    action_id: int
    expression: Expression
    expires: float
    priority: int

    def matches(self, state):
        return (state["activity"] == "idle" and state["actionId"] == self.action_id
                and state["emotion"] == self.expression.emotion
                and state["reaction"] == (self.expression.text or None))


def save_setting(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as tmp:
        tmp.write(value)
    try:
        Path(tmp.name).replace(path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


class DeviceService:
    def __init__(self, app, desk):
        self.desk = desk
        self.clock = app.config.get("DEVICE_CLOCK", time.monotonic)
        self.mode = app.config["DEVICE_MODE"]
        self.error = ""
        self.inputs = Inputs()
        self.outputs = Outputs(desk.audio_lock)
        settings = app.config.get("POCKET_SETTINGS")
        self.volume_file = Path(settings).expanduser().with_name("music-buzzer-volume") if settings else None
        self.oled_file = Path(settings).expanduser().with_name("oled-idle-view") if settings else None
        self.oled_idle = "follow"
        self.oled_character = None
        if self.oled_file:
            try:
                selected = self.oled_file.read_text().strip()
                if selected in (*CHARACTERS, "climate", "follow"):
                    if selected in CHARACTERS:
                        self._display_character(selected)
                    self.oled_idle = selected
            except FileNotFoundError:
                pass
            except OSError:
                LOG.warning("Could not restore OLED character")
        if self.volume_file:
            try:
                level = int(self.volume_file.read_text())
                if 0 <= level <= 100:
                    self.outputs.music_volume = level
            except (OSError, ValueError):
                pass
        self.live = None
        self.light_calibration = None
        self.light_calibration_default = None
        self.light_advice = LightAdvice()
        self.replay = None
        self.hardware = {name: dict(state="disabled", reason="") for name in DEFAULTS}
        self.lock = threading.RLock()
        self.input_dispatch = threading.Lock()
        self.stop = threading.Event()
        self.worker = None
        self.lease = None
        self.lease_client = None
        self.lease_until = 0
        self.lease_floor = 0
        self.context_epoch = 0
        self.consoles = {}
        self.stopped_music = {}
        self.music_playback = {}
        self.tree_playback = None
        self.oled_view = "idle"
        self.events = deque(maxlen=32)
        self.event_id = self.sample_seq = 0
        self.sample_session = uuid4().hex
        self.started = self.clock()
        self.reactions = {}
        self.expression_history = {}
        self.cooldowns = {}
        self.manual = app.config.get("DEVICE_AUTOSTART", True) is False
        self.profile = None
        self.selftest = selftest.SelfTestMonitor()
        self.selftest_dir = app.config.get("SELFTEST_DIR") or "~/.local/share/pocket-pi-web"
        try:
            if self.mode == "live":
                profile = self.profile = load_profile(app.config.get("DEVICE_PROFILE"))
                adc = profile.get("adc")
                if adc and adc["light_channel"] is not None:
                    dark, bright = (1023, 0) if adc["invert_light"] else (0, 1023)
                    self.light_calibration_default = self.light_calibration = dict(dark=dark, bright=bright)
                self.live = LiveDevices(profile)
                self.hardware = self.live.status()
            elif self.mode == "replay":
                path = app.config.get("REPLAY_PATH")
                if not path:
                    raise ValueError("REPLAY_PATH is required in replay mode")
                self.replay = LogReplay(path)
            elif self.mode not in ("none", "fake"):
                raise ValueError("Unknown device mode")
        except (OSError, ValueError, TypeError, RecursionError) as exc:
            self.error = str(exc)
        desk.on_invalidate(self.invalidate)
        desk.on_close(self.close)
        desk.set_observation_reader(self.observations)
        if self.mode != "none" and not self.error and not self.manual:
            self.worker = threading.Thread(target=self.run, name="pocket-pi-web-devices", daemon=True)
            self.worker.start()

    def _display_character(self, character):
        frame = character_frame(character) if character else None
        self.outputs.idle_character = frame
        self.oled_character = character

    def invalidate(self, sid, generation):
        key = (sid, generation)
        try:
            self.desk.snapshot(sid)
        except KeyError:
            ended = True
        else:
            ended = False
        with self.lock:
            if ended:
                self.expression_history.pop(sid, None)
            self.consoles.pop(key, None)
            self.stopped_music.pop(key, None)
            self.music_playback.pop(key, None)
            if self.tree_playback and self.tree_playback[0] == key:
                self.tree_playback = None
            self.outputs.cancel(key)
            self.cooldowns = {ident: at for ident, at in self.cooldowns.items() if ident[0] != key}
            if self.lease == key:
                self.lease = None
                self.outputs.mole = None
                self.inputs.rearm_joystick(not_before=self.clock())
                self.inputs.release("keypad")
                self.inputs.release("question_button")
            self.reactions.pop(key, None)

    def close(self):
        self.stop.set()
        if self.worker:
            self.worker.join(timeout=3)
            if self.worker.is_alive():
                LOG.warning("Web devices shutdown pending until device I/O returns")
        elif self.live:
            self.outputs.close(self.live, self.clock())

    def run(self):
        try:
            while not self.stop.is_set():
                self.tick()
                self.stop.wait(.02)
        except Exception:
            LOG.exception("Device service stopped")
            with self.lock:
                self.error = "장치 서비스가 중단됐어요."
        finally:
            if self.live:
                self.outputs.close(self.live, self.clock())

    def tick(self):
        now = self.clock()
        live_samples = list(self.live.tick(now)) if self.live else ()
        with self.input_dispatch:
            with self.lock:
                owner = self._owner(now)
                actions = []
                for device, kind, data, captured in live_samples:
                    try:
                        actions.extend(self._feed(device, kind, data, now, captured, "hardware"))
                    except (ValueError, KeyError, TypeError, OverflowError) as exc:
                        LOG.warning("Invalid %s sample: %s", device, exc)
                        actions.extend(self._feed(device, "status", dict(state="error", reason="invalid sample"),
                                                  now, now, "hardware"))
                if self.replay and (owner or self.replay.start is not None):
                    actions.extend(self.replay.poll(now, self.inputs))
                self.inputs.expire(now)
                if self.light_calibration:
                    sample = self.inputs.readings.get("light_relative", {})
                    state = self.inputs.states.get("light_relative", {})
                    self.light_advice.observe({**sample, **state}, now, **self.light_calibration)
                if self.live:
                    self.hardware = self.live.status()
            self._react(owner, actions, now)
            self._finish_reaction(now)
        if self.live:
            with self.lock:
                owner = self._owner(now)
                view = self.oled_view if owner else "idle"
                panel = self.consoles.get(owner) if view in (None, "keypad") else None
                self.outputs.mole = panel.snapshot()["target"] if panel else None
                climate = self.inputs.readings.get("climate", {})
                current = (climate.get("source") == "hardware"
                           and self.inputs.states.get("climate", {}).get("state") == "ready")
                frame = self.outputs.advance(self.live, now, climate.get("data") if current else None,
                                             show_drawing=view in (None, "drawing"))
            self.outputs.show(self.live, frame, now)
            with self.lock:
                self.hardware = self.live.status()

    def _feed(self, device, kind, data, now, captured, source):
        validate_sample(device, kind, data)
        self.selftest.observe(device, kind, data)
        self.sample_seq += 1
        meta = dict(session_id=self.sample_session, seq=self.sample_seq,
                    t_ms=max(0, round((captured - self.started) * 1000)))
        if (device == kind == "light_relative" and source == "hardware"
                and self.light_calibration and "raw" in data):
            meta["calibrated_percent"] = calibrated_percent(data["raw"], **self.light_calibration)
        return self.inputs.add(device, kind, data, now, source=source, captured=captured, metadata=meta)

    def _owner(self, now):
        return self.lease if now < self.lease_until else None

    def _emit(self, owner, kind, value=None, **fields):
        self.event_id += 1
        self.events.append((owner, {"seq": self.event_id, "type": kind, "value": value, **fields}))

    def _react(self, owner, actions, now):
        if owner is None:
            return
        for kind, value in actions:
            if kind in ("study", "keypad"):
                def deliver():
                    with self.lock:
                        if self._owner(now) != owner:
                            return
                        if kind == "study":
                            self._emit(owner, "open-study")
                        else:
                            console = self._console(owner)
                            result = console.cycle() if value == "cycle" else console.press(value, self._piano(owner))
                            self._emit(owner, "keypad", result["mode"])
                self.desk.when_current(*owner, deliver)
                continue
            sid, generation = owner
            if kind == "joystick":
                with self.lock:
                    if self._owner(self.clock()) == owner and self.inputs.joystick_current(value):
                        self._emit(owner, kind, value, session_id=sid, generation=generation,
                                   context_epoch=self.context_epoch)
                continue
            if (kind == "tilt" and abs(value) <= 25) or (kind == "light" and value >= 10):
                continue
            intent = SENSOR_INTENTS.get(kind)
            if kind == "climate":
                intent = value if value in ("hot", "humid", "cold") else intent
            if kind == "light_relative":
                intent = "sleepy" if value else "joy"
            if intent or kind == "favorite":
                self._show_reaction(owner, intent, now)

    def _show_reaction(self, owner, intent, now):
        sid, generation = owner
        priority = 2 if intent in (None, "agreement") else 1

        def show():
            state = self.desk.snapshot(sid)
            with self.lock:
                if (self._owner(now) != owner or state["activity"] != "idle"
                        or now < self.cooldowns.get((owner, intent), 0)):
                    return
                previous = self.reactions.get(owner)
                if previous and (now >= previous.expires or not previous.matches(state)):
                    previous = None
                if previous and priority < previous.priority:
                    return
                character = state["character_id"]
                history = self.expression_history.get(sid, {}).get(character, ())
                expression = (choose_expression(character, intent, recent=tuple(history), allow_silent=True)
                              if intent else Expression("", "hop", 1.6))
                if previous and priority <= previous.priority and expression.emotion == previous.expression.emotion:
                    return
                action = state["actionId"] + 1
                text = expression.text or None
                if self.desk.apply(sid, generation, emotion=expression.emotion, reaction=text,
                                   reaction_reason=REACTION_REASONS.get(intent) if text else None, actionId=action):
                    self.cooldowns[owner, intent] = now + 1
                    self.reactions[owner] = StageReaction(action, expression, now + expression.duration, priority)
                    if intent:
                        by_character = self.expression_history.setdefault(sid, {})
                        by_character.setdefault(character, deque(maxlen=4)).append(expression.text)
        self.desk.when_current(*owner, show)

    def _finish_reaction(self, now):
        with self.lock:
            expired = [(owner, self.reactions.pop(owner)) for owner in tuple(self.reactions)
                       if now >= self.reactions[owner].expires]

        for owner, reaction in expired:
            def clear():
                if reaction.matches(self.desk.snapshot(owner[0])):
                    self.desk.apply(*owner, emotion=None, reaction=None)
            self.desk.when_current(*owner, clear)

    def observations(self):
        if self.mode != "live" or self.stop.is_set():
            return {}
        with self.lock:
            return hardware_observations(self.inputs.snapshot(self.clock()), self.light_calibration)

    def selftest_status(self):
        with self.lock:
            now = self.clock()
            readings = self.inputs.snapshot(now)
            climate = readings.get("climate", {})
            fresh = (climate.get("state") == "ready" and climate.get("source") == "hardware"
                     and climate.get("age_ms", selftest.DHT_MAX_AGE_MS + 1) <= selftest.DHT_MAX_AGE_MS)
            return dict(mode=self.mode, error=self.error or None, hardware=self.hardware.copy(),
                        seen=self.selftest.snapshot(), keypad_face=KEYPAD_FACE,
                        climate=dict(fresh=fresh, age_ms=climate.get("age_ms"), data=climate.get("data")),
                        light_raw=readings.get("light_relative", {}).get("data", {}).get("raw"),
                        joystick=readings.get("joystick", {}).get("data"))

    def selftest_reset(self):
        with self.lock:
            self.selftest.reset()

    def selftest_output(self, device):
        with self.lock:
            if self.mode != "live" or self.hardware.get(device, {}).get("state") != "ready":
                raise PermissionError("이 장치를 사용할 수 없어요.")
            now = self.clock()
            if device == "buzzer":
                if not self.outputs.enqueue(("selftest",), "selftest", selftest.BUZZER_FRAMES, selftest.BUZZER_MONO):
                    raise BlockingIOError("다른 소리가 재생 중이에요.")
            elif device == "led":
                self.outputs.led_until, self.outputs.led_owner = now + selftest.OUTPUT_SECONDS, ("selftest",)
            elif device == "oled":
                self.outputs.selftest_frame = selftest.checkerboard()
                self.outputs.selftest_until = now + selftest.OUTPUT_SECONDS
            else:
                raise ValueError("Unknown output")
            return dict(device=device, seconds=selftest.OUTPUT_SECONDS)

    def selftest_save(self, results):
        with self.lock:
            profile, hardware, mode = self.profile, self.hardware.copy(), self.mode
        path = selftest.save_results(self.selftest_dir, results, profile=profile, hardware=hardware,
                                     mode=mode, commit=selftest.revision())
        return dict(saved=str(path))

    def _console(self, owner):
        if owner not in self.consoles:
            self.consoles[owner] = KeypadConsole(self.clock)
        return self.consoles[owner]

    def _piano(self, owner):
        if self.hardware["buzzer"]["state"] != "ready":
            return None
        return lambda frames, mono: self.outputs.enqueue(owner, "piano", frames, mono)

    def status(self, owner, since, client, context_epoch=0, oled_view=None, stage_character=None):
        with self.lock:
            now = self.clock()
            active = self._owner(now)
            if (client and self.mode != "none" and not self.error
                    and (active is None or (active == owner and self.lease_client in (None, client)))):
                if active is None:
                    self.lease_floor = self.event_id
                new_client = active is None or self.lease_client is None
                if new_client or context_epoch > self.context_epoch:
                    self.inputs.rearm_joystick(not_before=now)
                if new_client or context_epoch >= self.context_epoch:
                    self.context_epoch = context_epoch
                    self.lease, self.lease_until = owner, now + LEASE_SECONDS
                    self.lease_client = client
                    self.oled_view = oled_view
            owns_input = bool(client and self._owner(now) == owner and self.lease_client == client
                              and context_epoch == self.context_epoch)
            if (owns_input and self.oled_idle == "follow" and stage_character
                    and self.hardware["oled"]["state"] == "ready" and self.oled_character != stage_character):
                self._display_character(stage_character)
            reading = self.inputs.snapshot(now)
            events = [event for key, event in self.events if key == owner and owns_input
                      and event["seq"] > max(since, self.lease_floor)
                      and (event["type"] != "joystick" or (
                          event["context_epoch"] == context_epoch == self.context_epoch
                          and self.inputs.joystick_current(event["value"])))]
            if self.light_calibration:
                self.light_advice.observe(reading.get("light_relative", {}), now, **self.light_calibration)
                if owns_input and (message := self.light_advice.take(now)):
                    self.event_id += 1
                    events.append(dict(seq=self.event_id, type="light-advice", value=message))
            for device, hardware in self.hardware.items():
                if hardware["state"] != "disabled" and device not in reading and device in (
                    "bh1750", "adxl345", "question_button", "joystick_button", "keypad",
                ):
                    reading[device] = hardware
            return dict(mode=self.mode, error=self.error or None, hardware=self.hardware.copy(),
                        readings=reading, input_session=self.inputs.matrix.session,
                        owns_input=owns_input, oled_idle=self.oled_idle,
                        oled_showing_character=(self.oled_character if self.oled_character and
                            self.outputs.shown == self.outputs.idle_character else None),
                        events=events,
                        cursor=self.event_id, keypad=self._console(owner).snapshot(),
                        keypad_face=KEYPAD_FACE, light_calibration=self.light_calibration,
                        output_feedback=self.outputs.feedback)

    def inject(self, owner, data):
        if self.mode != "fake":
            raise PermissionError("모의 장치 모드에서만 입력할 수 있어요.")
        device, kind, sample = data["device_id"], data["type"], data["data"]
        with self.input_dispatch:
            with self.lock:
                if device not in self.inputs.states and len(self.inputs.states) >= 64:
                    raise ValueError("Too many simulated devices")
                now = self.clock()
                active = self._owner(now)
                if active is not None and active != owner:
                    raise PermissionError("다른 세션이 장치 입력을 사용 중이에요.")
                if active is None:
                    self.lease_floor = self.event_id
                    self.lease_client = None
                    self.context_epoch = 0
                    self.inputs.rearm_joystick(not_before=now)
                    self.lease, self.lease_until = owner, now + LEASE_SECONDS
                actions = self._feed(device, kind, sample, now, now, "simulation")
                target = self._owner(now)
            self._react(target, actions, now)

    def _hand_effect(self, owner, data):
        kind = data.get("kind")
        if kind not in (*HAND_TONES, "rps_score"):
            raise ValueError("Unknown hand effect")
        if self.desk.snapshot(owner[0])["activity"] not in HAND_ACTIVITIES:
            raise BlockingIOError("캐릭터가 대화 중이에요.")
        now = self.clock()
        if kind == "rps_score":
            score = data.get("score")
            if (data.keys() != {"kind", "score"} or not isinstance(score, dict)
                    or score.keys() != {"user", "character", "draws"}
                    or any(type(value) is not int or not 0 <= value <= 9999 for value in score.values())):
                raise ValueError("Invalid score")
            oled = self.hardware["oled"]["state"] == "ready"
            if oled:
                self.outputs.hand_score = (owner, now + 5, rps_score_frame(score))
            return dict(oled=oled)
        if data.keys() != {"kind"}:
            raise ValueError("Invalid hand effect")
        flash = kind in ("thumbs_up", "high_five")
        # The server protects its 300 ms pulse independently of browser settings.
        key = (owner, "hand-feedback" if flash else "hand-countdown")
        if now < self.cooldowns.get(key, 0):
            return dict(buzzer=False, led=False)
        self.cooldowns[key] = now + .30
        return self.outputs.hand_effect(owner, now, HAND_TONES[kind], flash, self.hardware)

    def command(self, owner, path, data):
        with self.lock:
            if path == "oled-idle":
                mode = data.get("mode")
                if mode not in (*CHARACTERS, "climate", "follow"):
                    raise ValueError("Invalid OLED mode")
                if self.hardware["oled"]["state"] != "ready":
                    raise PermissionError("OLED를 사용할 수 없어요.")
                try:
                    selected = self.oled_character if mode == "follow" else mode
                    if mode == "climate":
                        selected = None
                    frame = character_frame(selected) if selected else None
                    if self.oled_file:
                        save_setting(self.oled_file, mode)
                except OSError as exc:
                    raise ValueError("OLED 그림이나 설정 파일을 확인해 주세요.") from exc
                self.outputs.idle_character = frame
                self.oled_character = selected
                self.oled_idle = mode
                return dict(oled_idle=mode)
            if path == "music-volume":
                level, save = data.get("level"), data.get("save", True)
                if type(level) is not int or not 0 <= level <= 100 or type(save) is not bool:
                    raise ValueError("Invalid music volume")
                if save and self.volume_file:
                    save_setting(self.volume_file, str(level))
                self.outputs.music_volume = level
                return dict(level=level)
            if path == "hand-effect":
                return self._hand_effect(owner, data)
            if path == "favorite":
                now = self.clock()
                if (self._owner(now) != owner or not self.lease_client
                        or self.lease_client != data.get("client")
                        or type(data.get("context_epoch")) is not int
                        or self.context_epoch != data["context_epoch"]):
                    raise PermissionError("조이스틱 입력 화면이 변경됐어요.")
                self._show_reaction(owner, None, now)
                return dict(action="favorite")
            if path == "light-calibration":
                if self.light_calibration_default is None:
                    raise PermissionError("실제 LDR을 사용할 수 없어요.")
                if data == {"reset": True}:
                    calibration = self.light_calibration_default
                elif data.keys() == {"dark", "bright"}:
                    dark, bright = data["dark"], data["bright"]
                    if (type(dark) is not int or type(bright) is not int
                            or not 0 <= dark <= 1023 or not 0 <= bright <= 1023 or dark == bright):
                        raise ValueError("Invalid ADC calibration")
                    calibration = dict(dark=dark, bright=bright)
                else:
                    raise ValueError("Invalid ADC calibration")
                if calibration != self.light_calibration:
                    self.light_calibration = calibration
                    self.light_advice.calibration_changed(self.clock())
                    self.inputs.release("light_relative")
                return dict(light_calibration=self.light_calibration)
            if path == "keypad":
                console = self._console(owner)
                if "key" in data:
                    key = data["key"]
                    if type(key) is not int or not 0 <= key < 16:
                        raise ValueError("키를 확인해 주세요.")
                    return console.press(key, self._piano(owner))
                mode, voice, retry = data.get("mode"), data.get("voice"), data.get("retry", False)
                if ((mode is not None and mode not in MODES) or (voice is not None and voice not in VOICES)
                        or type(retry) is not bool or data.keys() - {"mode", "voice", "retry"}):
                    raise ValueError("키패드 설정을 확인해 주세요.")
                return console.update(mode=mode, voice=voice, retry=retry)
            if path == "drawing":
                oled = self.hardware["oled"]["state"] == "ready"
                if data.get("clear") is True:
                    if not oled:
                        raise PermissionError("OLED를 사용할 수 없어요.")
                    self.outputs.drawing = None
                    return dict(cleared=True, oled=True)
                display = data.get("display", "both")
                if display not in ("web", "both"):
                    raise ValueError("Invalid drawing display")
                if data.get("display") == "both" and not oled:
                    raise PermissionError("OLED를 사용할 수 없어요.")
                subject = data.get("preset")
                if not isinstance(subject, str) or not (preset := preset_drawing(subject)):
                    raise ValueError("그림을 선택해 주세요.")
                geometry = prepare_geometry(preset)
                if oled and display == "both":
                    self.outputs.drawing = render_oled_drawing(geometry)
                return dict(geometry=geometry, oled=oled and display == "both")
            if path == "music":
                playback_id = data.get("playback_id")
                if playback_id is not None and (not isinstance(playback_id, str) or not 1 <= len(playback_id) <= 64):
                    raise ValueError("Invalid playback ID")
                if playback_id is not None and playback_id in self.stopped_music.get(owner, ()):
                    raise BlockingIOError("재생이 취소됐어요.")
                preset = data.get("preset")
                if "score" in data:
                    if preset is not None or "notes" in data:
                        raise ValueError("Select exactly one music source")
                    label, melody = parse_score(data["score"])
                elif preset == "tree":
                    label, melody = "겨울 트리", TREE_MELODY
                elif isinstance(preset, str) and preset in PRESETS:
                    label, melody = PRESETS[preset]
                elif "notes" in data:
                    label, melody = "나의 멜로디", parse_melody(data)
                else:
                    raise ValueError("곡을 선택해 주세요.")
                active = self.hardware["buzzer"]["state"] == "ready"
                if preset == "tree":
                    accepted = self.outputs.start_tree(owner, self.clock(), melody, self.hardware)
                else:
                    accepted = not active or self.outputs.music(owner, preset, melody)
                if not accepted:
                    raise BlockingIOError("다른 소리가 재생 중이에요.")
                result = dict(label=label, notes=melody, buzzer=active,
                              duration=sum(length for _, length in melody) / 1000,
                              oled=preset == "tree" and self.hardware["oled"]["state"] == "ready")
                if preset == "tree":
                    self.tree_playback = (owner, playback_id)
                    result.update(starAt=sum(length for _, length in melody[:TREE_STAR_BEAT]) / 1000,
                                  chime=tree_star_notes(melody[TREE_STAR_BEAT][1] / 1000),
                                  led=self.hardware["led"]["state"] == "ready")
                else:
                    self.music_playback[owner] = playback_id
                return result
            if path == "stop":
                target = data.get("target")
                if target not in (None, "tree"):
                    raise ValueError("Invalid stop target")
                playback_id = data.get("playback_id")
                if playback_id is not None:
                    if not isinstance(playback_id, str) or not 1 <= len(playback_id) <= 64:
                        raise ValueError("Invalid playback ID")
                    self.stopped_music.setdefault(owner, deque(maxlen=16)).append(playback_id)
                    if self.tree_playback == (owner, playback_id):
                        self.tree_playback = None
                        self.outputs.cancel(owner, kind="tree")
                        return dict(stopped=True)
                    if target is None and self.music_playback.get(owner) == playback_id:
                        self.music_playback.pop(owner, None)
                        self.outputs.cancel(owner, kind="music")
                        return dict(stopped=True)
                    return dict(stopped=False)
                if self.tree_playback and self.tree_playback[0] == owner:
                    self.tree_playback = None
                if target is None:
                    self.music_playback.pop(owner, None)
                self.outputs.cancel(owner, kind=target)
                return dict(stopped=True)
            if path == "led":
                if self.hardware["led"]["state"] != "ready":
                    raise PermissionError("LED를 사용할 수 없어요.")
                self.outputs.led_until = self.clock() + 8
                self.outputs.led_owner = owner
                return dict(seconds=8)
            raise ValueError("Unknown tool")


def register(app, desk):
    service = DeviceService(app, desk)
    app.extensions["devices"] = service

    def owner():
        sid = desk.session_id()
        return sid, desk.snapshot(sid)["generation"]

    @app.get("/api/devices/status")
    def status():
        since = request.args.get("since", type=int)
        client = request.args.get("client", "")
        if request.args.get("foreground") != "1" or len(client) > 64:
            client = ""
        epoch = request.args.get("context_epoch", "0")
        if not epoch.isascii() or not epoch.isdecimal() or len(epoch) > 16:
            return jsonify(error="입력 화면 번호를 확인해 주세요."), 400
        key = owner()
        result = None

        def claim():
            nonlocal result
            result = service.status(key, since if since is not None else service.event_id, client, int(epoch),
                                    request.args.get("oled_view"), desk.snapshot(key[0])["stage_character"])

        if not desk.when_current(*key, claim):
            return jsonify(error="캐릭터가 변경됐어요."), 409
        return jsonify(result)

    @app.get("/selftest")
    def selftest_page():
        return render_template("selftest.html")

    @app.get("/api/selftest/status")
    def selftest_status():
        return jsonify(service.selftest_status())

    @app.post("/api/selftest/<any(reset,output,result):path>")
    def selftest_command(path):
        data = request.get_json()
        if not isinstance(data, dict):
            return jsonify(error="입력을 확인해 주세요."), 400
        try:
            if path == "reset":
                service.selftest_reset()
                return jsonify(reset=True)
            if path == "output":
                return jsonify(service.selftest_output(data.get("device")))
            return jsonify(service.selftest_save(data.get("results")))
        except (PermissionError, BlockingIOError) as exc:
            return jsonify(error=str(exc)), 409
        except (TypeError, ValueError) as exc:
            return jsonify(error=str(exc)), 400
        except OSError:
            return jsonify(error="결과를 저장하지 못했어요."), 500

    @app.post("/api/devices/fake")
    def fake():
        try:
            service.inject(owner(), request.get_json())
        except PermissionError as exc:
            return jsonify(error=str(exc)), 409
        except (KeyError, TypeError, ValueError, OverflowError):
            return jsonify(error="모의 입력의 형식을 확인해 주세요."), 400
        return jsonify(accepted=True)

    @app.get("/api/devices/music-volume")
    def music_volume():
        return jsonify(level=service.outputs.music_volume)

    @app.post('/api/devices/<any(keypad,drawing,music,stop,led,favorite,"light-calibration","hand-effect","music-volume","oled-idle"):path>')
    def command(path):
        data = request.get_json()
        if not isinstance(data, dict):
            return jsonify(error="도구 입력을 확인해 주세요."), 400
        key = owner()
        if path in ("favorite", "hand-effect") or "generation" in data:
            generation = data.pop("generation", None)
            if type(generation) is not int or generation != key[1]:
                return jsonify(error="캐릭터가 변경됐어요."), 409
        result = None

        def perform():
            nonlocal result
            result = service.command(key, path, data)
        try:
            if not desk.when_current(*key, perform):
                return jsonify(error="캐릭터가 변경됐어요."), 409
        except (PermissionError, BlockingIOError) as exc:
            return jsonify(error=str(exc)), 409
        except (KeyError, TypeError, ValueError, OverflowError):
            return jsonify(error="도구 입력을 확인해 주세요."), 400
        return jsonify(result)
