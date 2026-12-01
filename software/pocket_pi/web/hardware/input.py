import json
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from uuid import uuid4

from ...sensor_input import Device, SOURCES, TTL_MS, number, reject_constant, validate
from .joystick import NavigationAxis


def validate_sample(device, kind, data):
    if not isinstance(device, str) or not device.strip() or len(device) > 96 or not isinstance(data, dict):
        raise ValueError("Invalid input device or data")
    if kind == "light_relative":
        if not 0 <= number(data["percent"]) <= 100:
            raise ValueError("Relative light outside 0..100%")
        if "raw" in data and (type(data["raw"]) is not int or not 0 <= data["raw"] <= 1023):
            raise ValueError("Expected an unscaled MCP3008 sample in 0..1023")
    elif kind == "climate":
        number(data["temperature_c"])
        if not 0 <= number(data["humidity_percent"]) <= 100:
            raise ValueError("Humidity outside 0..100%")
    elif kind == "tilt":
        if abs(number(data["degrees"])) > 90:
            raise ValueError("Tilt outside -90..90 degrees")
    elif kind == "keypad":
        keys = data["keys"]
        if keys is not None and (
            not isinstance(keys, list) or len(keys) > 16
            or any(type(key) is not int or not 0 <= key < 16 for key in keys)
            or len(set(keys)) != len(keys)
        ):
            raise ValueError("Invalid keypad scan")
    else:
        # Missing physical joystick axes are null in the browser extension.
        standard = data
        if kind == "joystick":
            standard = dict(data)
            for axis in ("x", "y"):
                if (data.get(axis) is None) != (data.get(f"raw_{axis}") is None):
                    raise ValueError("Incomplete joystick axis")
                if data[axis] is None:
                    standard[axis] = standard[f"raw_{axis}"] = 0
            if data["x"] is None and data["y"] is None:
                raise ValueError("No joystick axes")
        validate(dict(schema_version=1, session_id="input", device_id=device, seq=1, t_ms=0,
                      source="simulation", type=kind, data=standard))


@dataclass
class Switch:
    candidate: bool | None = None
    stable: bool | None = None
    since: float = 0

    def update(self, pressed, now):
        if pressed != self.candidate:
            self.candidate, self.since = pressed, now
        elif self.stable != pressed and now - self.since >= .04:
            previous, self.stable = self.stable, pressed
            return previous is False and pressed
        return False


@dataclass
class Matrix:
    session: str = field(default_factory=lambda: uuid4().hex)
    stable: frozenset | None = None
    candidate: frozenset | None = None
    since: float = 0
    mode_since: float | None = None
    mode_handled: bool = False

    def update(self, keys, now):
        if keys is None:
            self.stable = self.candidate = None
            self.mode_since = None
            return []
        keys = frozenset(keys)
        actions = []
        if self.candidate != keys:
            self.candidate, self.since = keys, now
        elif self.stable != keys and now - self.since >= .017:
            previous, self.stable = self.stable, keys
            if previous is not None:
                actions.extend(sorted(keys - previous - {15}))
                if 15 in keys - previous:
                    self.mode_since, self.mode_handled = now, False
                if 15 in previous - keys:
                    if self.mode_since is not None and not self.mode_handled:
                        actions.append(15)
                    self.mode_since = None
        if (15 in keys and self.mode_since is not None and not self.mode_handled
                and now - self.mode_since >= .65):
            self.mode_handled = True
            actions.append("cycle")
        return actions


class Inputs:
    def __init__(self):
        self.readings = {}
        self.states = {}
        self.gestures = defaultdict(Device)
        self.joystick_axes = defaultdict(NavigationAxis)
        self.joystick_streams = defaultdict(lambda: uuid4().hex)
        self.joystick_not_before = None
        self.question = Switch()
        self.matrix = Matrix()
        self.tilted = False
        self.climate_active = {}
        self.blocked = set()

    def release(self, device):
        self.gestures.pop(device, None)
        self.joystick_axes.pop(device, None)
        self.joystick_streams.pop(device, None)
        self.climate_active.pop(device, None)
        if device == "question_button":
            self.question = Switch()
        elif device == "keypad":
            self.matrix = Matrix()
        elif device == "adxl345":
            self.tilted = False

    def reset(self):
        # A new replay origin resets device state within the same owner's boundary.
        not_before = self.joystick_not_before
        self.__init__()
        self.joystick_not_before = not_before

    def rearm_joystick(self, *, not_before=None):
        """Require a new center/release sample without dropping sensor readings."""
        self.joystick_axes.clear()
        self.gestures.pop("joystick_button", None)
        self.joystick_streams.clear()
        self.joystick_not_before = not_before

    def joystick_current(self, value):
        return self.joystick_streams.get(value["device_id"]) == value["stream_id"]

    def _joystick_action(self, device, name, seq):
        return ("joystick", dict(action=name, input_seq=seq, device_id=device,
                                 stream_id=self.joystick_streams[device]))

    @staticmethod
    def lifetime(kind):
        return 12 if kind == "climate" else TTL_MS / 1000

    def expired(self, kind, captured, now):
        return now - captured + 1e-9 >= self.lifetime(kind)

    def expire(self, now):
        for device, record in self.readings.items():
            status = self.states[device]
            if status["state"] == "ready" and self.expired(record["type"], record["sample_at"], now):
                self.states[device] = dict(state="stale", reason="sample expired")
                self.release(device)

    def add(self, device, kind, data, now, *, source, captured, metadata):
        self.expire(now)
        if kind == "status":
            self.release(device)
            self.states[device] = dict(data)
            if data["state"] == "ready":
                self.readings.pop(device, None)
                self.blocked.discard(device)
            elif source == "simulation":
                self.blocked.add(device)
            return []
        if device in self.blocked:
            return []
        previous = self.readings.get(device)
        status = self.states.get(device, {})
        if (source == "hardware" and previous is not None and status.get("state") == "ready"
                and captured <= previous["sample_at"]):
            return []
        if self.expired(kind, captured, now):
            return []
        self.states[device] = dict(state="ready", reason="")
        self.readings[device] = dict(type=kind, data=dict(data), sample_at=captured, source=source, **metadata)
        joystick_button = kind == "button" and device == "joystick_button"
        if ((kind == "joystick" or joystick_button) and self.joystick_not_before is not None
                and captured < self.joystick_not_before):
            return []
        action_time = int(captured * 1000 + 1e-6)
        if kind == "keypad":
            return [("keypad", key) for key in self.matrix.update(data["keys"], captured)]
        if kind == "button" and device == "question_button":
            return [("study", None)] if self.question.update(data["pressed"], captured) else []
        if kind == "light_relative":
            # Pocket's lux gesture rules stay on lux. LDR thresholds operate in %.
            state = self.gestures[device]
            percent = metadata.get("calibrated_percent", data["percent"])
            dark = percent < (20 if state.dark else 12)
            if dark == state.dark:
                state.transition_ms = None
            elif state.dark is None and not dark:
                state.dark = False
            elif state.transition_ms is None:
                state.transition_ms = action_time
            elif action_time - state.transition_ms >= 300:
                state.dark, state.transition_ms = dark, None
                return [("light_relative", dark)]
            return []
        if kind == "tilt":
            degrees = data["degrees"]
            tilted = abs(degrees) > (20 if self.tilted else 25)
            if tilted != self.tilted:
                self.tilted = tilted
                return [("tilt", degrees)]
            return []
        if kind == "climate":
            active = self.climate_active.get(device, False)
            temperature, humidity = data["temperature_c"], data["humidity_percent"]
            warm_or_humid = temperature >= (28 if active else 30) or humidity >= (75 if active else 80)
            self.climate_active[device] = warm_or_humid
            return [("climate", None)] if warm_or_humid and not active else []
        if kind == "joystick":
            axis = self.joystick_axes[device]
            previous = axis.axis
            direction = axis.update(data, action_time)
            if axis.axis != previous:
                self.joystick_streams.pop(device, None)
            return [self._joystick_action(device, direction, metadata["seq"])] if direction else []
        action = self.gestures[device].react(kind, data, action_time)
        if action and joystick_button:
            name = "back" if action[0] == "longpress" else "activate"
            return [self._joystick_action(device, name, metadata["seq"])]
        return [action] if action else []

    def snapshot(self, now):
        self.expire(now)
        return {device: {
            **status,
            **({**record, "age_ms": max(0, round((now - record["sample_at"]) * 1000))}
               if (record := self.readings.get(device)) else {}),
        } for device, status in self.states.items()}


class LogReplay:
    """Pocket JSONL v1 with browser extensions under the same clock and envelope."""
    def __init__(self, path):
        self.rows = []
        self.session = uuid4().hex
        self.index = 0
        self.start = None
        self.origin = None
        self.seen = set()
        self.blocked = set()
        self.times = {}
        self._load(path)

    def _load(self, path):
        sessions = set()
        current = None
        offset = due = sequence = 0
        with Path(path).open(encoding="utf-8-sig") as stream:
            for line_no, line in enumerate(stream, 1):
                if not line.strip():
                    continue
                try:
                    row = json.loads(line, parse_constant=reject_constant)
                    device, data, kind = row["device_id"], row["data"], row["type"]
                    validate_sample(device, kind, data)
                    session, seq, ms = row["session_id"], row["seq"], row["t_ms"]
                    if (type(row["schema_version"]) is not int or row["schema_version"] != 1
                            or not isinstance(session, str) or not session.strip()
                            or type(ms) is not int or ms < 0 or type(seq) is not int or seq < 1
                            or row["source"] not in SOURCES):
                        raise ValueError("Invalid JSONL v1 envelope")
                    if session != current:
                        if seq != 1 or session in sessions or not isinstance(row.get("metadata", {}), dict):
                            raise ValueError("Session must start once at seq 1 with object metadata")
                        sessions.add(session)
                        current, offset, sequence = session, due, 0
                    if seq <= sequence:
                        raise ValueError("Duplicate or reversed seq")
                    sequence = seq
                    measured = offset + ms
                    due = max(due, measured)
                    self.rows.append((due, measured, row))
                except (ValueError, KeyError, TypeError, OverflowError, RecursionError) as exc:
                    raise ValueError(f"{path}:{line_no}: {exc}") from exc

    def poll(self, now, inputs):
        if self.start is None:
            self.start = now
        pos = (now - self.start) * 1000 + 1e-6
        actions = []
        while self.index < len(self.rows) and self.rows[self.index][0] <= pos:
            due, measured, row = self.rows[self.index]
            self.index += 1
            origin, device, kind, data = row["session_id"], row["device_id"], row["type"], row["data"]
            if self.origin != origin:
                inputs.reset()
                actions.clear()
                self.times.clear()
                self.blocked.clear()
                self.origin = origin
            if kind == "status":
                if data["state"] == "ready":
                    self.blocked.discard(device)
                else:
                    self.blocked.add(device)
                self.times[device] = max(self.times.get(device, -1), measured)
                actions = [event for event in actions if event[0] != device]
            elif (device in self.blocked or measured < self.times.get(device, -1)
                  or due - measured >= inputs.lifetime(kind) * 1000):
                continue
            else:
                self.times[device] = measured
            captured = self.start + measured / 1000
            metadata = dict(session_id=self.session, seq=self.index, t_ms=row["t_ms"],
                            origin_source=row["source"], origin_session_id=origin, origin_seq=row["seq"])
            # Run the input state machine at the original sample time, then
            # discard expired responses before publishing this poll's actions.
            for action in inputs.add(device, kind, data, self.start + due / 1000,
                                     captured=captured, source="replay", metadata=metadata):
                if pos - measured < inputs.lifetime(kind) * 1000:
                    actions.append((device, action))
        inputs.expire(now)
        return [action for _, action in actions if action[0] != "joystick" or inputs.joystick_current(action[1])]
