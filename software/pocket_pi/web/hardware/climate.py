"""DHT11 idle reactions: hot, humid or cold only after the condition holds.

A condition starts at its enter threshold and stays until it crosses the
release threshold (hysteresis). It must hold for HOLD_SECONDS of continuous
samples before a reaction, and reactions are at least INTERVAL_SECONDS apart.
"""
HOLD_SECONDS = 60
INTERVAL_SECONDS = 600
# A gap longer than the DHT11 reading lifetime restarts the hold.
GAP_SECONDS = 12
# (name, enter, release) for each condition, checked in this order.
HOT = ("hot", lambda t, h: t >= 28, lambda t, h: t < 27)
HUMID = ("humid", lambda t, h: h >= 70, lambda t, h: h < 65)
COLD = ("cold", lambda t, h: t <= 18, lambda t, h: t > 19)
CONDITIONS = (HOT, HUMID, COLD)


class ClimateMood:
    def __init__(self):
        self.since = {}
        self.reacted = set()
        self.last_sample = None
        self.last_reaction = None

    def update(self, temperature, humidity, now):
        if self.last_sample is not None and (now - self.last_sample > GAP_SECONDS or now < self.last_sample):
            self.since.clear()
        self.last_sample = now
        for name, enter, release in CONDITIONS:
            if name in self.since:
                if release(temperature, humidity):
                    del self.since[name]
                    self.reacted.discard(name)
            elif enter(temperature, humidity):
                self.since[name] = now
        if self.last_reaction is not None and now - self.last_reaction < INTERVAL_SECONDS:
            return None
        for name, _, _ in CONDITIONS:
            start = self.since.get(name)
            if start is not None and name not in self.reacted and now - start >= HOLD_SECONDS:
                self.reacted.add(name)
                self.last_reaction = now
                return name
        return None
