import json
from pathlib import Path


DEFAULTS = {
    "adc": dict(bus=0, cs=0, light_channel=0, x_channel=None, y_channel=1,
                invert_light=False, invert_x=False, invert_y=False, x_center=512, y_center=512),
    "question_button": dict(pin=5),
    "joystick_button": dict(pin=27),
    "dht11": dict(pin=17),
    "keypad": dict(rows=[6, 16, 20, 21], columns=[22, 26, 18, 25]),
    "buzzer": dict(pins=[12]),
    "led": dict(pin=14),
    "oled": dict(bus=1, address=0x3C),
    "bh1750": dict(bus=1, address=0x23),
    "adxl345": dict(bus=1, address=0x53),
}


def integer(value, low, high, name):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{name}: expected integer {low}..{high}")
    return value


def load_profile(value):
    if isinstance(value, (str, Path)):
        value = json.loads(Path(value).expanduser().read_text(encoding="utf-8-sig"))
    if value is None:
        value = {}
    if not isinstance(value, dict) or value.keys() - (DEFAULTS.keys() | {"i2s", "reserved_pins"}):
        raise ValueError("Unknown device profile option")
    i2s = value.get("i2s", False)
    if type(i2s) is not bool:
        raise ValueError("i2s: expected boolean")
    profile, used, addresses = {}, {}, {}

    def claim(name, pins):
        for pin in pins:
            integer(pin, 2, 27, name)
            if pin in used:
                raise ValueError(f"BCM{pin}: {used[pin]} overlaps {name}")
            used[pin] = name

    reserved = value.get("reserved_pins", [])
    if not isinstance(reserved, list):
        raise ValueError("reserved_pins: expected a list")
    claim("reserved_pins", reserved)
    if i2s:
        claim("i2s", (18, 19, 20, 21))
    i2c = []
    for name, defaults in DEFAULTS.items():
        config = value.get(name, False)
        if config is False:
            continue
        if config is True:
            config = {}
        if not isinstance(config, dict) or config.keys() - defaults.keys():
            raise ValueError(f"{name}: invalid device settings")
        spec = {**defaults, **config}
        if "pin" in spec:
            claim(name, (spec["pin"],))
        if name == "keypad":
            for kind in ("rows", "columns"):
                if not isinstance(spec[kind], list) or len(spec[kind]) != 4:
                    raise ValueError(f"keypad {kind}: expected four BCM pins")
                claim(f"keypad {kind}", spec[kind])
        if name == "buzzer":
            pins = spec["pins"]
            if not isinstance(pins, list) or len(pins) not in (1, 3):
                raise ValueError("buzzer pins: expected one or three BCM pins")
            claim(name, pins)
        if name == "adc":
            integer(spec["bus"], 0, 0, "SPI bus")
            cs = integer(spec["cs"], 0, 1, "SPI chip select")
            claim("SPI0", (9, 10, 11, 8 - cs))
            channels = [spec[key] for key in ("light_channel", "x_channel", "y_channel") if spec[key] is not None]
            for channel in channels:
                integer(channel, 0, 7, "MCP3008 channel")
            if not channels or len(set(channels)) != len(channels):
                raise ValueError("MCP3008 channels must be distinct")
            for key in ("invert_light", "invert_x", "invert_y"):
                if type(spec[key]) is not bool:
                    raise ValueError(f"{key}: expected boolean")
            for key in ("x_center", "y_center"):
                integer(spec[key], 1, 1022, key)
        if "address" in spec:
            bus = integer(spec["bus"], 1, 1, "I2C bus")
            address = integer(spec["address"], 8, 119, "I2C address")
            supported = {"oled": (0x3C, 0x3D), "bh1750": (0x23, 0x5C), "adxl345": (0x53, 0x1D)}
            if address not in supported[name]:
                raise ValueError(f"{name}: unsupported I2C address")
            if (bus, address) in addresses:
                raise ValueError(f"I2C{bus} address 0x{address:02x}: overlaps {addresses[bus, address]}")
            addresses[bus, address] = name
            i2c.append(name)
        profile[name] = spec
    if i2c:
        claim("I2C1 (" + ", ".join(i2c) + ")", (2, 3))
    return profile
