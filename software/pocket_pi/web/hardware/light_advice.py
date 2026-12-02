"""LDR calibration, character reactions, and timed ambient-light advice."""

from dataclasses import dataclass

from ...sensor_input import TTL_MS


MESSAGE = "주변이 어두워요. 눈이 편하도록 방 조명이나 책상등을 조금 밝혀 주세요."
ENTER_PERCENT = 25
EXIT_PERCENT = 35
DARK_SECONDS = 15
RECOVERY_SECONDS = 5
COOLDOWN_SECONDS = 300
FRESH_SECONDS = TTL_MS / 1000

DARK_ENTER_PERCENT = 28
DARK_EXIT_PERCENT = 30
BRIGHT_ENTER_PERCENT = 34
BRIGHT_EXIT_PERCENT = 32
REACTION_DWELL_MS = 300


def calibrated_percent(raw, dark, bright):
    """Convert raw MCP3008 counts using ordered dark and bright endpoints."""
    fraction = (raw - dark) / (bright - dark)
    return int(100 * max(0, min(1, fraction)) + .5)


@dataclass
class RelativeLight:
    band: str | None = None
    candidate: str | None = None
    since_ms: int = 0

    def update(self, percent, sample_ms):
        """Return a new band after successive samples confirm the transition."""
        dark_limit = DARK_EXIT_PERCENT if self.band == "dark" else DARK_ENTER_PERCENT
        bright_limit = BRIGHT_EXIT_PERCENT if self.band == "bright" else BRIGHT_ENTER_PERCENT
        if percent < dark_limit:
            band = "dark"
        elif percent >= bright_limit:
            band = "bright"
        else:
            band = "normal"
        if band == self.band:
            self.candidate = None
        elif band != self.candidate:
            self.candidate, self.since_ms = band, sample_ms
        elif sample_ms - self.since_ms >= REACTION_DWELL_MS:
            self.band, self.candidate = band, None
            return band
        return None


class LightAdvice:
    def __init__(self):
        self.last_sample = None
        self.dark_since = self.bright_since = None
        self.announced = False
        self.cooldown_until = self.not_before = 0

    def calibration_changed(self, now):
        self.not_before = now
        self._break_continuity()

    def _break_continuity(self):
        self.last_sample = self.dark_since = self.bright_since = None

    def observe(self, reading, now, dark, bright):
        raw = reading.get("data", {}).get("raw")
        captured = reading.get("sample_at")
        if (reading.get("source") != "hardware" or reading.get("state") != "ready"
                or reading.get("type") != "light_relative" or type(raw) is not int or not 0 <= raw <= 1023
                or captured is None or captured < self.not_before or not 0 <= now - captured < FRESH_SECONDS):
            self._break_continuity()
            return
        if self.last_sample is not None:
            if captured <= self.last_sample:
                return
            if captured - self.last_sample >= FRESH_SECONDS:
                self._break_continuity()
        self.last_sample = captured
        percent = calibrated_percent(raw, dark, bright)
        if percent >= EXIT_PERCENT:
            self.dark_since = None
            if self.bright_since is None:
                self.bright_since = captured
            if captured - self.bright_since >= RECOVERY_SECONDS:
                self.announced = False
        else:
            self.bright_since = None
            if percent < ENTER_PERCENT and self.dark_since is None:
                self.dark_since = captured
            elif not self.announced and percent >= ENTER_PERCENT:
                # The initial dwell must be continuously below the entry limit.
                self.dark_since = None

    def take(self, now):
        if (self.announced or self.dark_since is None or self.last_sample is None
                or self.last_sample - self.dark_since < DARK_SECONDS or now < self.cooldown_until
                or now - self.last_sample >= FRESH_SECONDS):
            return None
        self.announced = True
        self.cooldown_until = now + COOLDOWN_SECONDS
        return MESSAGE
