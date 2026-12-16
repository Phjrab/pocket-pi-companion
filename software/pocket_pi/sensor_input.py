"""GPIO-free JSONL v1 input adapter. All playback clocks use monotonic seconds."""
from __future__ import annotations

import argparse
from bisect import bisect_right
from dataclasses import dataclass, replace
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import platform
import sys
import time
from uuid import uuid4


TTL_MS = 2000
SOURCES = {"hardware", "simulation", "replay"}


def number(value):
    if type(value) not in (float, int) or not math.isfinite(value):
        raise ValueError("expected a finite number")
    return float(value)


def validate(row):
    if type(row) is not dict or type(row.get("schema_version")) is not int or row["schema_version"] != 1:
        raise ValueError("expected schema_version 1")
    for key in ("session_id", "device_id"):
        if not isinstance(row.get(key), str) or not row[key].strip():
            raise ValueError(f"missing {key}")
    for key, minimum in (("seq", 1), ("t_ms", 0)):
        if type(row.get(key)) is not int or row[key] < minimum:
            raise ValueError(f"invalid {key}")
    if row["source"] not in SOURCES or not isinstance(row["data"], dict):
        raise ValueError("invalid source or data")
    kind, data = row["type"], row["data"]
    if kind == "joystick":
        for key in ("raw_x", "raw_y"):
            number(data[key])
        for key in ("x", "y"):
            if abs(number(data[key])) > 1:
                raise ValueError("joystick axis outside [-1, 1]")
    elif kind in ("button", "touch"):
        key = "pressed" if kind == "button" else "active"
        if type(data[key]) is not bool:
            raise ValueError(f"expected boolean {key}")
    elif kind == "light":
        if number(data["lux"]) < 0:
            raise ValueError("negative lux")
    elif kind == "acceleration":
        for key in ("ax_g", "ay_g", "az_g"):
            number(data[key])
    elif kind == "status":
        if data["state"] not in ("ready", "disabled", "unavailable", "error") or not isinstance(data["reason"], str):
            raise ValueError("invalid device status")
    else:
        raise ValueError("unknown input type")


@dataclass(frozen=True)
class Observation:
    source: str
    session_id: str
    seq: int
    origin_session_id: str
    origin_seq: int
    origin_source: str
    t_ms: int
    kind: str
    data: dict


@dataclass
class Device:
    last_ms: int = -1
    blocked: bool = False
    level: bool | None = None
    edge_ms: int = -10000
    pressed_ms: int | None = None
    direction: int = 0
    dark: bool | None = None
    transition_ms: int | None = None
    tilted: bool = False

    def react(self, kind, data, ms):
        if kind == "joystick":
            x = data["x"]
            direction = 0 if abs(x) < .35 or abs(x) < abs(data["y"]) else (1 if x > 0 else -1)
            if direction and (direction != self.direction or ms - self.edge_ms >= 450):
                self.direction, self.edge_ms = direction, ms
                return ("next" if direction > 0 else "previous", None)
            self.direction = direction
        elif kind == "button":
            pressed = data["pressed"]
            if self.level is None:  # Initial level establishes the switch baseline.
                self.level = pressed
            elif pressed != self.level:
                self.level = pressed
                if pressed and ms - self.edge_ms >= 40:
                    self.pressed_ms = ms
                elif not pressed:
                    start, self.pressed_ms = self.pressed_ms, None
                    if start is not None and ms - start >= 40:
                        self.edge_ms = ms
                        return ("longpress" if ms - start >= 650 else "favorite", None)
        elif kind == "touch":
            active, previous = data["active"], self.level
            self.level = active
            if active and not previous and ms - self.edge_ms >= 200:
                self.edge_ms = ms
                return ("touch", None)
        elif kind == "light":
            lux = float(data["lux"])
            dark = lux < (15 if self.dark else 10)
            if self.dark == dark:
                self.transition_ms = None
            elif self.dark is None and not dark:
                self.dark = False
                self.transition_ms = None
                return ("light", lux)
            elif self.transition_ms is None:
                self.transition_ms = ms
            elif ms - self.transition_ms >= 300:
                self.dark, self.transition_ms = dark, None
                return ("light", lux)
        elif kind == "acceleration":
            x, y, z = (data[k] for k in ("ax_g", "ay_g", "az_g"))
            if x == y == z == 0:
                return None
            angle = math.degrees(math.atan2(x, math.hypot(y, z)))
            tilted = abs(angle) > (20 if self.tilted else 25)
            if tilted != self.tilted:
                self.tilted = tilted
                return ("tilt", angle)
        return None


@dataclass
class Entry:
    due: int
    measured: int
    device: str
    observation: Observation
    action: tuple | None


def load_log(path):
    entries = []
    metadata = {}
    devices = {}
    seen_sessions = set()
    current = None
    offset = due = last_seq = 0
    with Path(path).open(encoding="utf-8") as stream:
        for line_no, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line, parse_constant=reject_constant)
                validate(row)
                session, seq, ms = row["session_id"], row["seq"], row["t_ms"]
                if session != current:
                    if session in seen_sessions or seq != 1:
                        raise ValueError("session must start once at seq 1")
                    seen_sessions.add(session)
                    if "metadata" in row:
                        if not isinstance(row["metadata"], dict):
                            raise ValueError("invalid session metadata")
                        metadata[session] = row["metadata"]
                    current, offset, last_seq = session, due, 0
                    devices.clear()
                if seq <= last_seq:
                    raise ValueError("duplicate or reversed seq")
                last_seq = seq
                measured = offset + ms
                due = max(due, measured)
                device, kind, data = row["device_id"], row["type"], row["data"]
                state = devices.setdefault(device, Device())
                if kind != "status" and (ms < state.last_ms or due - measured >= TTL_MS):
                    continue
                if ms - state.last_ms >= TTL_MS and not state.blocked:
                    state = devices[device] = Device()
                state.last_ms = max(state.last_ms, ms)
                if kind == "status":
                    state = devices[device] = Device(last_ms=state.last_ms, blocked=data["state"] != "ready")
                elif state.blocked:
                    continue
                observation = Observation("replay", "", len(entries) + 1, session, seq, row["source"], ms, kind, data)
                entries.append(Entry(due, measured, device, observation, state.react(kind, data, ms)))
            except (ValueError, KeyError, TypeError, OverflowError, RecursionError) as exc:
                raise ValueError(f"{path}:{line_no}: {exc}") from exc
    return entries, metadata


def reject_constant(value):
    raise ValueError(f"invalid JSON number {value}")


class Replay:
    def __init__(self, path, speed):
        self.speed = self._speed(speed)
        self.path = Path(path)
        self._entries, self.origin_metadata = load_log(self.path)
        self._times = [e.due for e in self._entries]
        self.restart(None)

    @staticmethod
    def _speed(speed):
        if number(speed) <= 0:
            raise ValueError("speed must be positive")
        return float(speed)

    def restart(self, now):
        self.session_id = uuid4().hex
        self.observations = {}
        self.last_light_device: str | None = None
        self._expires = {}
        self._origin = None
        self._last = None if now is None else number(now)
        self._position = 0.0
        self._index = 0
        self.paused = False

    def _advance(self, now):
        now = number(now)
        if self._last is not None:
            if now < self._last:
                raise ValueError("clock moved backwards")
            if not self.paused:
                self._position += (now - self._last) * 1000 * self.speed
        self._last = now

    def pause(self, now):
        self._advance(now)
        self.paused = True

    def resume(self, now):
        self._advance(now)
        self.paused = False

    def set_speed(self, speed, now):
        speed = self._speed(speed)
        self._advance(now)
        self.speed = speed

    def poll(self, now):
        """Return due actions and expose the device of the last returned light action."""
        self._advance(now)
        self.last_light_device = None
        if self.paused:
            return []
        # Ignore missed samples older than the observation lifetime in one seek.
        pos = self._position + 1e-6
        start = bisect_right(self._times, pos - TTL_MS, lo=self._index)
        end = bisect_right(self._times, pos, lo=start)
        actions = []
        for i in range(start, end):
            entry = self._entries[i]
            obs, device = entry.observation, entry.device
            if obs.origin_session_id != self._origin:
                self._origin = obs.origin_session_id
                self.observations.clear()
                self._expires.clear()
                actions.clear()
            if obs.kind == "status":
                self.observations.pop(device, None)
                self._expires.pop(device, None)
                actions = [a for a in actions if a[0] != device]
            elif entry.measured + TTL_MS > pos:
                self.observations[device] = replace(obs, session_id=self.session_id, data=obs.data.copy())
                self._expires[device] = entry.measured + TTL_MS
                if entry.action:
                    actions.append((device, entry.action))
        self._index = end
        for device in list(self._expires):
            if self._expires[device] <= pos:
                del self._expires[device], self.observations[device]
        self.last_light_device = next(
            (device for device, (name, _) in reversed(actions) if name == "light"), None
        )
        return [action for _, action in actions]


def make_replay(path, speed=1.0):
    return Replay(path, speed)


def manual(stream, output, clock=time.monotonic):
    """Convert manually typed 'type device_id JSON-data' lines into a v1 log."""
    session, start = uuid4().hex, clock()
    seq = 0
    for line in stream:
        if not line.strip():
            continue
        kind, device, payload = line.split(maxsplit=2)
        row = dict(schema_version=1, session_id=session, seq=seq + 1,
                   t_ms=int((clock() - start) * 1000), source="simulation",
                   type=kind, device_id=device, data=json.loads(payload, parse_constant=reject_constant))
        if seq == 0:
            row["metadata"] = dict(created_utc=datetime.now(timezone.utc).isoformat(),
                                   runtime=platform.python_version(), platform=sys.platform,
                                   adapter_version=1, sampling="manual stdin, monotonic ms",
                                   device_settings="operator-supplied normalized values")
        validate(row)
        print(json.dumps(row, ensure_ascii=False, allow_nan=False), file=output, flush=True)
        seq += 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--manual", action="store_true", help="write virtual input from stdin to stdout as JSONL")
    modes.add_argument("--inspect", metavar="PATH", help="print replay actions at each recorded timestamp")
    args = parser.parse_args()
    try:
        if args.manual:
            manual(sys.stdin, sys.stdout)
        else:
            replay = make_replay(args.inspect)
            replay.restart(0)
            for ms in dict.fromkeys(replay._times):
                for name, value in replay.poll(ms / 1000):
                    print(json.dumps(dict(t_ms=ms, source="replay", action=name, value=value)))
    except (OSError, KeyError, TypeError, ValueError, OverflowError) as exc:
        parser.exit(2, f"{exc}\n")


if __name__ == "__main__":
    main()
