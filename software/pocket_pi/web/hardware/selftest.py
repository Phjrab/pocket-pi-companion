"""Hardware self-test: raw input aggregation, test outputs and saved results.

The /selftest page polls the monitor, so short key or button presses that
fall between two polls are still counted. Nothing here changes wiring or
the deployed profile; outputs reuse the live worker's existing handles.
"""
import json
import os
import re
import subprocess
import time
from pathlib import Path

# Three buzzers sound one after another so each pin is checked on its own.
BUZZER_FRAMES = (((880, 0, 0), .25), ((0, 0, 0), .12), ((0, 988, 0), .25), ((0, 0, 0), .12), ((0, 0, 1047), .25))
BUZZER_MONO = (((880,), .25), ((0,), .12), ((988,), .25), ((0,), .12), ((1047,), .25))
OUTPUT_SECONDS = 4
STATUSES = ("PASS", "FAIL", "SKIP", "DISABLED")
STEPS = ("ldr", "buzzer", "led", "oled", "keypad", "joystick", "joystick_button", "question_button", "dht11")
LDR_DELTA = 300
DHT_MAX_AGE_MS = 12_000


def checkerboard():
    """An SSD1306 128x64 page-format frame of 8x8 squares."""
    frame = bytearray(1024)
    for page in range(8):
        for x in range(128):
            if (x // 8 + page) % 2 == 0:
                frame[page * 128 + x] = 0xFF
    return bytes(frame)


class SelfTestMonitor:
    def __init__(self):
        self.reset()

    def reset(self):
        self.keys = set()
        self.buttons = set()
        self.light = None
        self.axes = {}

    def observe(self, device, kind, data):
        if kind == "keypad" and data.get("keys"):
            self.keys.update(data["keys"])
        elif kind == "button" and data.get("pressed"):
            self.buttons.add(device)
        elif kind == "light_relative" and type(data.get("raw")) is int:
            raw = data["raw"]
            self.light = (raw, raw) if self.light is None else (min(self.light[0], raw), max(self.light[1], raw))
        elif kind == "joystick":
            for axis in ("x", "y"):
                raw = data.get(f"raw_{axis}")
                if type(raw) is int:
                    low, high = self.axes.get(axis, (raw, raw))
                    self.axes[axis] = (min(low, raw), max(high, raw))

    def snapshot(self):
        light = None if self.light is None else dict(min=self.light[0], max=self.light[1],
                                                     delta=self.light[1] - self.light[0])
        return dict(keys=sorted(self.keys), buttons=sorted(self.buttons), light=light,
                    axes={axis: dict(min=low, max=high) for axis, (low, high) in self.axes.items()})


def revision(start=None):
    """Deployed commit: POCKET_REVISION, a REVISION file above the package, or git."""
    if value := os.getenv("POCKET_REVISION"):
        return value.strip()[:64]
    here = Path(start or __file__).resolve()
    for parent in here.parents:
        candidate = parent / "REVISION"
        if candidate.is_file():
            text = candidate.read_text(encoding="utf-8", errors="replace").strip()
            if re.fullmatch(r"[0-9a-f]{7,40}", text):
                return text
    try:
        result = subprocess.run(["git", "-C", str(here.parent), "rev-parse", "HEAD"], capture_output=True,
                                text=True, timeout=2, check=False)
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    text = result.stdout.strip()
    return text if result.returncode == 0 and re.fullmatch(r"[0-9a-f]{40}", text) else "unknown"


def validate_results(results):
    if not isinstance(results, dict) or not results or results.keys() - set(STEPS):
        raise ValueError("Unknown self-test step")
    clean = {}
    for step, entry in results.items():
        if not isinstance(entry, dict) or entry.keys() - {"status", "detail"} or entry.get("status") not in STATUSES:
            raise ValueError(f"{step}: invalid result")
        detail = entry.get("detail", "")
        if not isinstance(detail, str) or len(detail) > 300:
            raise ValueError(f"{step}: invalid detail")
        clean[step] = dict(status=entry["status"], detail=detail)
    return clean


def save_results(directory, results, *, profile, hardware, mode, commit, now=None):
    stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(now))
    record = dict(schema_version=1, saved_at=time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(now)),
                  commit=commit, mode=mode, profile=profile, hardware=hardware, results=validate_results(results))
    folder = Path(directory).expanduser()
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"selftest-{stamp}.json"
    suffix = 1
    while path.exists():
        suffix += 1
        path = folder / f"selftest-{stamp}-{suffix}.json"
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path
