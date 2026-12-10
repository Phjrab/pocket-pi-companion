"""Web navigation for the normalized physical axes."""

from dataclasses import dataclass, field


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
    names: tuple = ("previous", "next")

    def update(self, data, now_ms):
        # +Y is up (previous) and +X is right (next). Both axes
        # already reflect the corresponding profile inversion.
        y = data["y"]
        axis, value = ("y", -y) if y is not None else ("x", data["x"])
        return self.step(axis, value, now_ms)

    def step(self, axis, value, now_ms):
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
        return self.names[direction > 0]


@dataclass
class NavigationStick:
    """Y navigates (previous/next). With both axes wired, X adds left/right.

    A profile with only one axis keeps that axis as previous/next. Only the
    dominant axis of a diagonal push is read, so one push is one action.
    """
    vertical: NavigationAxis = field(default_factory=NavigationAxis)
    horizontal: NavigationAxis = field(default_factory=lambda: NavigationAxis(names=("left", "right")))

    @property
    def axis(self):
        both = self.horizontal.axis is not None and self.vertical.axis == "y"
        return "xy" if both else self.vertical.axis

    def update(self, data, now_ms):
        x, y = data["x"], data["y"]
        if x is None or y is None:
            self.horizontal = NavigationAxis(names=("left", "right"))
            return self.vertical.update(data, now_ms)
        vertical, horizontal = (-y, 0) if abs(y) >= abs(x) else (0, x)
        return (self.vertical.step("y", vertical, now_ms)
                or self.horizontal.step("x", horizontal, now_ms))
