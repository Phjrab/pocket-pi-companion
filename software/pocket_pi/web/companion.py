"""Session-scoped web access to the local Pocket Pi dialogue engine."""
from collections import OrderedDict
from concurrent.futures import CancelledError
from dataclasses import dataclass, field
from hashlib import sha256
from importlib.resources import files
import json
from pathlib import Path
import re
from threading import Event, Lock, Timer
from time import monotonic

from flask import jsonify, request, session

from .. import dialogue
from ..chat_provider import ProviderError
from ..memory import ConversationMemory
from ..settings import DEFAULTS, Settings
from ..voice import CancelToken, validate_text_chat_config, validate_voice_config
from .companion_voice import LocalVoice, VoiceInputError, run_voice


_REQUEST_ID = re.compile(r"[A-Za-z0-9_.:-]{1,128}")
_REPLAY_LIMIT = 32
_REACTION_SECONDS = 3.2
_CANCELLED = ({"error": "대화 요청이 취소되었거나 캐릭터가 바뀌었어요."}, 409)
_BUSY = ({"error": "이전 대화를 마치는 중이에요. 잠시 뒤 다시 눌러 주세요."}, 409)
_CONFLICT = ({"error": "이 요청 번호가 이미 다른 대화에 사용되었어요."}, 409)
_TEXT_UNAVAILABLE = ({"error": "로컬 대화 프로필의 설정을 확인해 주세요."}, 503)
_VOICE_UNAVAILABLE = ({"error": "Pi 마이크를 사용하려면 로컬 음성 프로필을 설정해 주세요."}, 503)


def _configuration(config):
    """Read only the server's profile and construct local adapters without I/O to devices."""
    config_root = files("pocket_pi").joinpath("config")
    profile_path = config.get("POCKET_PROFILE")
    profile_file = Path(profile_path).expanduser() if profile_path else config_root.joinpath("hdmi-local-chat.json")
    backend = config.get("COMPANION_VOICE_BACKEND")
    try:
        profile = json.loads(profile_file.read_text(encoding="utf-8"))
        if not isinstance(profile, dict):
            raise ValueError("Profile must be an object")
    except (OSError, ValueError):
        return None, backend

    voice, audio = profile.get("voice", {}), profile.get("audio", {})
    try:
        voice_enabled = validate_voice_config(voice, audio)
    except (ValueError, TypeError):
        voice_enabled = False

    local = None
    text = profile.get("text_chat", {})
    try:
        if validate_text_chat_config(text):
            local = {key: text[key] for key in ("endpoint", "timeout", "max_tokens", "sensor_block",
                                             "sampling", "recent_reply_count") if key in text}
            local["model"] = "local"
        elif voice_enabled:
            local = dict(endpoint=voice.get("llm_endpoint", "http://127.0.0.1:8080/v1/chat/completions"),
                         model=voice.get("llm_model", "local"), timeout=90, max_tokens=160)
    except (ValueError, TypeError):
        pass

    if backend is None and voice_enabled:
        settings_path = config.get("POCKET_SETTINGS")
        volume = Settings(settings_path).values["volume"] if settings_path else DEFAULTS["volume"]
        backend = LocalVoice(voice, audio, volume)
    return local, backend


@dataclass
class _Turn:
    sid: str
    generation: int
    request_id: str
    character: str
    history: tuple
    recent_replies: tuple
    fingerprint: bytes
    events: dict
    token: CancelToken = field(default_factory=CancelToken)
    finished: Event = field(default_factory=Event)

    preview: dict | None = None
    displayed: Event = field(default_factory=Event)

    @property
    def key(self):
        return self.generation, self.request_id


class _Companion:
    def __init__(self, desk, config):
        self.desk = desk
        self.local, self.voice = _configuration(config)
        self.personas = json.loads(files("pocket_pi").joinpath("config/personas.json").read_text(encoding="utf-8"))
        self.lock = Lock()
        self.closed = False
        # A Pi has one local model slot and one mic. A cancelled request retains
        # the slot until its HTTP/process work and temporary files are cleaned up.
        self.active = None
        self.memories = {}
        self.outcomes = {}
        self.reactions = {}

    def _set_stage(self, sid, generation, activity, emotion=None):
        # Called within when_current. DeskState uses an RLock and invokes its
        # invalidation callbacks after releasing that lock.
        action_id = self.desk.snapshot(sid)["actionId"] + 1
        self.desk.apply(sid, generation, activity=activity, emotion=emotion, actionId=action_id)
        return action_id

    def _clear_stage(self, sid, generation, action_id):
        def reset():
            if self.desk.snapshot(sid)["actionId"] == action_id:
                self.desk.apply(sid, generation, activity="idle", emotion=None)

        with self.lock:
            current = self.reactions.get(sid)
            if current is not None and current[:2] == (generation, action_id):
                del self.reactions[sid]
                self.desk.when_current(sid, generation, reset)

    def _remember_outcome(self, sid, key, fingerprint, outcome):
        entries = self.outcomes.setdefault(sid, OrderedDict())
        entries[key] = (fingerprint, outcome)
        entries.move_to_end(key)
        if len(entries) > _REPLAY_LIMIT:
            entries.popitem(last=False)

    def _begin(self, sid, generation, request_id, text, kind):
        key = generation, request_id
        fingerprint = sha256(kind.encode("ascii") + b"\0" + text.encode("utf-8")).digest()
        result = _CANCELLED

        def reserve():
            nonlocal result
            previous = self.outcomes.get(sid, {}).get(key)
            if previous is not None:
                saved, outcome = previous
                result = outcome if saved is None or saved == fingerprint else _CONFLICT
                return
            if self.active is not None:
                active = self.active
                conflict = active.sid == sid and active.key == key and active.fingerprint != fingerprint
                result = _CONFLICT if conflict else _BUSY
                return
            if self.local is None:
                result = _TEXT_UNAVAILABLE
                return
            if kind == "voice" and self.voice is None:
                result = _VOICE_UNAVAILABLE
                return
            character = self.desk.snapshot(sid)["character_id"]
            memory = self.memories.setdefault(sid, {}).setdefault(character, ConversationMemory())
            result = self.active = _Turn(sid, generation, request_id, character, memory.snapshot(),
                                         memory.recent_replies(), fingerprint, memory.events())
            if kind == "text":
                self._set_stage(sid, generation, "thinking")

        with self.lock:
            if not self.closed:
                self.desk.when_current(sid, generation, reserve)
        return result

    def _while_active(self, turn, callback):
        with self.lock:
            turn.token.check()
            if not self.desk.when_current(turn.sid, turn.generation, callback):
                turn.token.cancel()
                raise CancelledError()

    def _stage(self, turn, stage):
        self._while_active(turn, lambda: self._set_stage(turn.sid, turn.generation, stage))

    def _reply(self, turn, text, *, for_voice=False):
        # Get a fresh observation snapshot after capture/transcription, immediately
        # before dialogue. The shared engine interprets sensor origin and age.
        cfg = dict(self.local, provider="local", observations=self.desk.observations(),
                   recent_replies=turn.recent_replies, events=turn.events)
        prompt = dialogue.persona_prompt(self.personas, turn.character)
        reply = dialogue.reply(text, turn.token, turn.character, turn.history, prompt, cfg)
        if for_voice:
            return reply, dialogue.spoken_reply(text, reply, turn.character, cfg)
        return reply

    def voice_preview(self, sid, generation):
        with self.lock:
            turn = self.active
            if turn and (turn.sid, turn.generation) == (sid, generation) and not turn.token.is_cancelled():
                return turn.preview

    def acknowledge(self, sid, generation, request_id):
        with self.lock:
            turn = self.active
            if not turn or turn.sid != sid or turn.key != (generation, request_id) or not (turn.preview or {}).get("reply"):
                return _CANCELLED
            turn.displayed.set()
            return {"displayed": True}, 200

    def run(self, sid, generation, request_id, text, kind, display_first=False):
        turn = self._begin(sid, generation, request_id, text, kind)
        if not isinstance(turn, _Turn):
            return turn
        try:
            try:
                turn.token.check()
                payload = dict(request_id=request_id, generation=generation)
                if kind == "voice":
                    def prepare_reply(transcript):
                        if display_first:
                            with self.lock:
                                turn.token.check()
                                turn.preview = dict(request_id=request_id, transcript=transcript)
                        reply, spoken = self._reply(turn, transcript, for_voice=True)
                        if display_first:
                            with self.lock:
                                turn.token.check()
                                turn.preview = dict(request_id=request_id, transcript=transcript, reply=reply)
                        return reply, spoken

                    def await_display():
                        deadline = monotonic() + 6
                        while not turn.displayed.wait(.05):
                            turn.token.check()
                            if monotonic() >= deadline:
                                return False
                        turn.token.check()
                        return True

                    voice = run_voice(self.voice, turn.token, self.desk.audio_lock,
                                      lambda stage: self._stage(turn, stage),
                                      prepare_reply, await_display if display_first else None)
                    text, reply = voice.transcript, voice.reply
                    payload.update(transcript=text, timings=voice.timings)
                    if voice.warning:
                        payload["warning"] = voice.warning
                else:
                    reply = self._reply(turn, text)
                emotion = dialogue.reply_emotion(text, reply)
                outcome = (dict(payload, reply=reply), 200)
            except CancelledError:
                return _CANCELLED
            except ProviderError as exc:
                outcome = ({"error": str(exc)[:160]}, 502)
            except VoiceInputError as exc:
                outcome = ({"error": str(exc)}, 503)
            except Exception:
                outcome = ({"error": "대화를 완료하지 못했어요. 로컬 연결과 설정을 확인해 주세요."}, 500)

            reaction = None

            def finish():
                nonlocal reaction
                if outcome[1] == 200:
                    self.memories[sid][turn.character].remember(text, reply)
                    action = self._set_stage(sid, generation, "idle", emotion)
                else:
                    action = self._set_stage(sid, generation, "error")
                previous = self.reactions.pop(sid, None)
                if previous is not None:
                    previous[2].cancel()
                if outcome[1] != 200 or emotion:
                    reaction = Timer(_REACTION_SECONDS, self._clear_stage, (sid, generation, action))
                    reaction.daemon = True
                    self.reactions[sid] = generation, action, reaction
                self._remember_outcome(sid, turn.key, turn.fingerprint, outcome)

            self._while_active(turn, finish)
            if reaction is not None:
                reaction.start()
            return outcome
        except CancelledError:
            return _CANCELLED
        finally:
            with self.lock:
                self.active = None
                turn.finished.set()

    def cancel(self, sid, generation, request_id):
        key = generation, request_id
        result = _CANCELLED

        def stop():
            nonlocal result
            previous = self.outcomes.get(sid, {}).get(key)
            cancelled = previous is None or previous[0] is None
            if previous is None:
                # A cancel can reach the server before the original POST.
                self._remember_outcome(sid, key, None, _CANCELLED)
                active = self.active
                if active is not None and active.sid == sid and active.key == key:
                    active.token.cancel()
                    self._set_stage(sid, generation, "idle")
            result = ({"cancelled": cancelled, "request_id": request_id, "generation": generation}, 200)

        with self.lock:
            if not self.closed:
                self.desk.when_current(sid, generation, stop)
        return result

    def history(self, sid):
        with self.lock:
            try:
                character = self.desk.snapshot(sid)["character_id"]
            except KeyError:
                return []
            memory = self.memories.get(sid, {}).get(character)
            return [] if memory is None else [dict(role=role, content=text) for role, text in memory.snapshot()]

    def invalidate(self, sid, generation):
        with self.lock:
            active = self.active
            if active is not None and active.sid == sid and active.generation == generation:
                active.token.cancel()
            reaction = self.reactions.get(sid)
            if reaction is not None and reaction[0] == generation:
                del self.reactions[sid]
                reaction[2].cancel()
            try:
                self.desk.snapshot(sid)
            except KeyError:
                self.memories.pop(sid, None)
                self.outcomes.pop(sid, None)
            else:
                entries = self.outcomes.get(sid, {})
                for key in tuple(entries):
                    if key[0] == generation:
                        del entries[key]

    def close(self):
        with self.lock:
            self.closed = True
            active = self.active
            if active is not None:
                active.token.cancel()
            for _, _, timer in self.reactions.values():
                timer.cancel()
            self.reactions.clear()
            self.memories.clear()
            self.outcomes.clear()
        if active is not None:
            active.finished.wait(3)


def _request_data():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        raise ValueError("대화 요청을 확인해 주세요.")
    generation, request_id = body.get("generation"), body.get("request_id")
    if (type(generation) is not int or generation < 1 or not isinstance(request_id, str)
            or not _REQUEST_ID.fullmatch(request_id)):
        raise ValueError("대화 요청 번호와 캐릭터 상태를 확인해 주세요.")
    return body, generation, request_id


def register(app, desk):
    service = _Companion(desk, app.config)
    app.extensions["companion"] = service
    desk.on_invalidate(service.invalidate)
    desk.on_close(service.close)

    @app.post("/api/companion/<any(text,voice,cancel,displayed):kind>")
    def companion_request(kind):
        try:
            body, generation, request_id = _request_data()
            text = ""
            if kind == "text":
                text = body.get("text")
                if (not isinstance(text, str) or not text.strip() or len(text) > 1024
                        or len(text.encode("utf-8")) > 4096):
                    raise ValueError("메시지를 1,024자 이내로 입력해 주세요.")
                text = text.strip()
        except UnicodeError:
            return jsonify(error="올바른 텍스트를 입력해 주세요."), 400
        except ValueError as exc:
            return jsonify(error=str(exc)), 400
        # A submit belongs to the session that issued its generation. Reopening
        # a closed cookie here could accidentally accept a late generation 1.
        sid = session.get("desk")
        if not sid:
            result, status = _CANCELLED
            return jsonify(result), status
        if kind == "cancel":
            result, status = service.cancel(sid, generation, request_id)
        elif kind == "displayed":
            result, status = service.acknowledge(sid, generation, request_id)
        else:
            result, status = service.run(sid, generation, request_id, text, kind, body.get("display_first") is True)
        return jsonify(result), status

    @app.get("/api/companion/history")
    def companion_history():
        return jsonify(messages=service.history(desk.session_id()))
