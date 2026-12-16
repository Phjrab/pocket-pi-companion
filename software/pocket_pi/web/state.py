"""Browser session state and device ownership shared by the web routes."""
import logging
import secrets
from collections import OrderedDict
from datetime import datetime
from threading import Lock, RLock

from flask import session

from ..themes import THEME_LABELS


CHARACTERS = ("chiikawa", "hachiware", "usagi")
STAGE_CHARACTERS = (*CHARACTERS, "robot", "astronaut", "sprout", "cat", "rabbit", "bear", "penguin")
STAGE_THEMES = ("auto", *THEME_LABELS, "neutral", "morning", "evening", "evergreen", "tree")
LOG = logging.getLogger(__name__)


def local_period():
    hour = datetime.now().hour
    if 6 <= hour < 11:
        return "morning"
    if 11 <= hour < 18:
        return "day"
    return "evening"


class StaleGeneration(ValueError):
    """The selected character changed before a pending control arrived."""


class DeskState:
    def __init__(self, preferences=None, *, capacity=64):
        self._preferences = preferences or {}
        self._capacity = capacity
        self._lock = RLock()
        self._sessions = OrderedDict()
        self._invalidations = []
        self._cleanup = []
        self._reader = dict
        self._closed = False
        self.audio_lock = Lock()

    def session_id(self):
        sid = session.get("desk")
        with self._lock:
            if self._closed:
                raise RuntimeError("Desk is closed")
            if sid in self._sessions:
                self._sessions.move_to_end(sid)
                return sid
            sid = secrets.token_urlsafe(24)
            session["desk"] = sid
            character = self._preferences.get("character", "chiikawa")
            self._sessions[sid] = dict(
                session_id=sid, character_id=character, stage_character=character,
                generation=1, theme="auto",
                animation=self._preferences.get("animation", True), activity="idle",
                emotion=None, reaction=None, reaction_reason=None, actionId=0, inputEpoch=0,
            )
            evicted = self._sessions.popitem(last=False) if len(self._sessions) > self._capacity else None
        if evicted:
            self._invalidate(evicted[0], evicted[1]["generation"])
        return sid

    def snapshot(self, sid):
        with self._lock:
            return dict(self._sessions[sid], local_period=local_period())

    def when_current(self, sid, generation, callback):
        with self._lock:
            current = self._sessions.get(sid)
            if current is None or current["generation"] != generation:
                return False
            callback()
            return True

    def apply(self, sid, generation, **fields):
        if fields.keys() - {"activity", "emotion", "reaction", "reaction_reason", "actionId"}:
            raise ValueError("Unsupported stage update")
        if "activity" in fields:
            fields.setdefault("reaction", None)
        if "reaction" in fields:
            fields.setdefault("reaction_reason", None)
        return self.when_current(sid, generation, lambda: self._sessions[sid].update(fields))

    def change(self, sid, changes):
        if not isinstance(changes, dict) or changes.keys() - {"character_id", "stage_character", "theme", "animation", "expected_generation"}:
            raise ValueError("지원하지 않는 화면 설정입니다.")
        changes = changes.copy()
        if "expected_generation" in changes and type(changes["expected_generation"]) is not int:
            raise ValueError("화면 세대를 확인해 주세요.")
        expected = changes.pop("expected_generation", None)
        if "character_id" in changes and changes["character_id"] not in CHARACTERS:
            raise ValueError("캐릭터를 확인해 주세요.")
        if "character_id" in changes:
            changes.setdefault("stage_character", changes["character_id"])
        if "stage_character" in changes:
            stage = changes["stage_character"]
            if stage not in STAGE_CHARACTERS:
                raise ValueError("무대 캐릭터를 확인해 주세요.")
            if stage in CHARACTERS:
                if "character_id" in changes and changes["character_id"] != stage:
                    raise ValueError("대화 캐릭터와 무대 선택이 일치하지 않습니다.")
                changes["character_id"] = stage
        if "theme" in changes and changes["theme"] not in STAGE_THEMES:
            raise ValueError("배경을 확인해 주세요.")
        if "animation" in changes and type(changes["animation"]) is not bool:
            raise ValueError("애니메이션 설정을 확인해 주세요.")
        with self._lock:
            current = self._sessions[sid]
            old = current["generation"]
            if expected is not None and old != expected:
                raise StaleGeneration("캐릭터가 변경됐어요.")
            switched = any(name in changes and changes[name] != current[name]
                           for name in ("character_id", "stage_character"))
            if switched:
                current.update(generation=old + 1, activity="idle", emotion=None, reaction=None, reaction_reason=None,
                               actionId=0, inputEpoch=current["inputEpoch"] + 1)
            current.update(changes)
            result = dict(current, local_period=local_period())
        if switched:
            self._invalidate(sid, old)
        return result

    def end_session(self, sid):
        with self._lock:
            old = self._sessions.pop(sid, None)
        if old:
            self._invalidate(sid, old["generation"])

    def _invalidate(self, sid, generation):
        for callback in self._invalidations:
            try:
                callback(sid, generation)
            except Exception:
                LOG.exception("Session cleanup failed")

    def on_invalidate(self, callback):
        self._invalidations.append(callback)

    def on_close(self, callback):
        self._cleanup.append(callback)

    def set_observation_reader(self, reader):
        self._reader = reader

    def observations(self):
        return self._reader()

    def close(self):
        with self._lock:
            if self._closed:
                return
            self._closed = True
            active = list(self._sessions)
        for sid in active:
            self.end_session(sid)
        for callback in reversed(self._cleanup):
            try:
                callback()
            except Exception:
                LOG.exception("Device cleanup failed")
