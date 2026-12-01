"""Web navigation for the normalized physical axes."""

from dataclasses import dataclass


NEUTRAL = .20
ENGAGE = .35
RELEASE = .25
FIRST_REPEAT_MS = 450
REPEAT_MS = 250


@dataclass
class NavigationAxis:
    axis: str | None = None
    armed: bool = False
    direction: int = 0
    repeat_at: int = 0

    def update(self, data, now_ms):
        # +Y is up (previous) and +X is right (next). Both axes
        # already reflect the corresponding profile inversion.
        y = data["y"]
        axis, value = ("y", -y) if y is not None else ("x", data["x"])
        if axis != self.axis:
            self.axis, self.armed, self.direction = axis, False, 0
        magnitude = abs(value)
        if not self.armed:
            self.armed = magnitude <= NEUTRAL
            return None

        sign = 1 if value > 0 else -1
        if magnitude >= ENGAGE:
            direction = sign
        elif magnitude > RELEASE and self.direction == sign:
            direction = self.direction
        else:
            direction = 0

        previous, self.direction = self.direction, direction
        if not direction:
            return None
        if direction != previous:
            self.repeat_at = now_ms + FIRST_REPEAT_MS
        elif now_ms >= self.repeat_at:
            self.repeat_at = now_ms + REPEAT_MS
        else:
            return None
        return "next" if direction > 0 else "previous"
