"""Browser session state and device ownership shared by the web routes."""
import logging
import secrets
from collections import OrderedDict
from threading import Lock, RLock

from flask import session

from ..themes import DEFAULT_THEME, THEME_LABELS


CHARACTERS = ("chiikawa", "hachiware", "usagi")
LOG = logging.getLogger(__name__)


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
            self._sessions[sid] = dict(
                session_id=sid, character_id=self._preferences.get("character", "chiikawa"),
                generation=1, theme=self._preferences.get("theme", DEFAULT_THEME),
                animation=self._preferences.get("animation", True), activity="idle",
                emotion=None, reaction=None, actionId=0, inputEpoch=0,
            )
            evicted = self._sessions.popitem(last=False) if len(self._sessions) > self._capacity else None
        if evicted:
            self._invalidate(evicted[0], evicted[1]["generation"])
        return sid

    def snapshot(self, sid):
        with self._lock:
            return self._sessions[sid].copy()

    def when_current(self, sid, generation, callback):
        with self._lock:
            current = self._sessions.get(sid)
            if current is None or current["generation"] != generation:
                return False
            callback()
            return True

    def apply(self, sid, generation, **fields):
        if fields.keys() - {"activity", "emotion", "reaction", "actionId"}:
            raise ValueError("Unsupported stage update")
        if "activity" in fields:
            fields.setdefault("reaction", None)
        return self.when_current(sid, generation, lambda: self._sessions[sid].update(fields))

    def change(self, sid, changes):
        if not isinstance(changes, dict) or changes.keys() - {"character_id", "theme", "animation"}:
            raise ValueError("지원하지 않는 화면 설정입니다.")
        if "character_id" in changes and changes["character_id"] not in CHARACTERS:
            raise ValueError("캐릭터를 확인해 주세요.")
        if "theme" in changes and (not isinstance(changes["theme"], str) or changes["theme"] not in THEME_LABELS):
            raise ValueError("배경을 확인해 주세요.")
        if "animation" in changes and type(changes["animation"]) is not bool:
            raise ValueError("애니메이션 설정을 확인해 주세요.")
        with self._lock:
            current = self._sessions[sid]
            old = current["generation"]
            switched = changes.get("character_id", current["character_id"]) != current["character_id"]
            if switched:
                current.update(generation=old + 1, activity="idle", emotion=None, reaction=None,
                               actionId=0, inputEpoch=current["inputEpoch"] + 1)
            current.update(changes)
            result = current.copy()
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
