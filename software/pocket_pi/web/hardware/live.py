import json
import logging
import os
import signal
import subprocess
import sys
from contextlib import ExitStack
from dataclasses import dataclass

from ...peripherals import BreadboardHardware
from .profile import DEFAULTS


LOG = logging.getLogger(__name__)
SAMPLE_PERIOD = {"adc": .05, "question_button": .02, "joystick_button": .02,
                 "keypad": .02, "dht11": .1, "bh1750": .1, "adxl345": .1}
SENSOR_IDS = {"adc": ("light_relative", "joystick"), "dht11": ("climate",),
              "question_button": ("question_button",), "joystick_button": ("joystick_button",),
              "bh1750": ("bh1750",), "adxl345": ("adxl345",)}


def normalize(raw, center, inverted):
    span = center if raw < center else 1023 - center
    return (raw - center) / span * (-1 if inverted else 1)


def ghosted(keys):
    rows = [{key % 4 for key in keys if key // 4 == row} for row in range(4)]
    return any(len(a & b) >= 2 for i, a in enumerate(rows) for b in rows[i + 1:])


class DHTProcess:
    def __init__(self, pin, now):
        if os.name != "posix":
            raise RuntimeError("DHT11 requires a Linux worker")
        self.last_sample = now
        self.buffer = b""
        self.process = subprocess.Popen(
            [sys.executable, "-m", "pocket_pi.web.hardware.dht_worker", str(pin)],
            stdout=subprocess.PIPE, stdin=subprocess.DEVNULL, start_new_session=True,
        )
        try:
            os.set_blocking(self.process.stdout.fileno(), False)
        except Exception:
            self.close()
            raise

    def poll(self, now):
        if now - self.last_sample >= 12:
            raise TimeoutError("DHT11 sample timed out")
        try:
            data = os.read(self.process.stdout.fileno(), 4096)
        except BlockingIOError:
            return []
        if not data:
            raise OSError("DHT11 reader exited")
        self.buffer += data
        lines = self.buffer.split(b"\n")
        self.buffer = lines.pop()
        if len(self.buffer) > 4096:
            raise ValueError("Invalid DHT11 sample")
        if not lines:
            return []
        captured, celsius, humidity = json.loads(lines[-1])
        self.last_sample = captured
        return [("climate", "climate", {"temperature_c": celsius, "humidity_percent": humidity}, captured)]

    def close(self):
        for sig in (signal.SIGTERM, signal.SIGKILL):
            try:
                os.killpg(self.process.pid, sig)
            except ProcessLookupError:
                pass
            try:
                self.process.wait(timeout=.5)
                break
            except subprocess.TimeoutExpired:
                continue
        self.process.stdout.close()


class SSD1306:
    def __init__(self, bus, address):
        self.bus, self.address = bus, address
        self.commands([0xAE, 0xD5, 0x80, 0xA8, 0x3F, 0xD3, 0, 0x40, 0x8D,
                       0x14, 0x20, 0, 0xA1, 0xC8, 0xDA, 0x12, 0x81, 0x7F,
                       0xD9, 0xF1, 0xDB, 0x40, 0xA4, 0xA6, 0x2E])
        self.show(bytes(1024))
        self.commands([0xAF])

    def commands(self, values):
        self.bus.write_i2c_block_data(self.address, 0, values)

    def show(self, frame):
        self.commands([0x21, 0, 127, 0x22, 0, 7])
        for start in range(0, 1024, 32):
            self.bus.write_i2c_block_data(self.address, 0x40, list(frame[start:start + 32]))

    def close(self):
        self.commands([0xAE])


@dataclass
class Component:
    spec: dict
    state: str = "unavailable"
    reason: str = "opening"
    due: float = 0
    resources: ExitStack | None = None
    device: object = None


class LiveDevices:
    """The service worker owns every handle, retry and write."""
    def __init__(self, profile):
        self.parts = {name: Component(spec) for name, spec in profile.items()}

    def status(self):
        return {name: {"state": part.state, "reason": part.reason} if (part := self.parts.get(name))
                else {"state": "disabled", "reason": ""} for name in DEFAULTS}

    def _open(self, name, spec, stack, now):
        def keep(device):
            stack.callback(device.close)
            return device

        if name in ("bh1750", "adxl345"):
            device = keep(BreadboardHardware({name: {"enabled": True, **spec}}))
            if device.status[name] != "ready":
                raise OSError(device.status[name])
            return device
        if name == "dht11":
            return keep(DHTProcess(spec["pin"], now))
        if name == "adc":
            import spidev

            spi = keep(spidev.SpiDev())
            spi.open(spec["bus"], spec["cs"])
            spi.max_speed_hz = 100_000
            return spi
        if name == "oled":
            from smbus2 import SMBus

            return keep(SSD1306(keep(SMBus(spec["bus"])), spec["address"]))
        from gpiozero import Button, DigitalOutputDevice, PWMOutputDevice
        from gpiozero.pins.lgpio import LGPIOFactory

        factory = keep(LGPIOFactory())
        if name.endswith("_button"):
            return keep(Button(spec["pin"], pull_up=True, pin_factory=factory))
        if name == "keypad":
            rows = [factory.pin(pin) for pin in spec["rows"]]
            for row in rows:
                stack.callback(row.close)
                row.function = "input"
                row.pull = "floating"
            columns = [keep(Button(pin, pull_up=True, pin_factory=factory)) for pin in spec["columns"]]
            return rows, columns
        if name == "buzzer":
            return [keep(PWMOutputDevice(pin, frequency=330, initial_value=0, pin_factory=factory))
                    for pin in spec["pins"]]
        return keep(DigitalOutputDevice(spec["pin"], initial_value=False, pin_factory=factory))

    @staticmethod
    def _adc(device, channel):
        _, high, low = device.xfer2([1, (8 + channel) << 4, 0])
        return ((high & 3) << 8) | low

    def _sample(self, name, part, now):
        device, spec = part.device, part.spec
        if name == "adc":
            samples = []
            if spec["light_channel"] is not None:
                raw = self._adc(device, spec["light_channel"])
                percent = 100 * (1023 - raw if spec["invert_light"] else raw) / 1023
                samples.append(("light_relative", "light_relative", dict(percent=percent, raw=raw), now))
            data = {}
            for axis in ("x", "y"):
                channel = spec[f"{axis}_channel"]
                raw = None if channel is None else self._adc(device, channel)
                data[f"raw_{axis}"] = raw
                data[axis] = None if raw is None else normalize(raw, spec[f"{axis}_center"], spec[f"invert_{axis}"])
            if any(data[axis] is not None for axis in ("x", "y")):
                samples.append(("joystick", "joystick", data, now))
            return samples
        if name.endswith("_button"):
            return [(name, "button", {"pressed": bool(device.is_pressed)}, now)]
        if name == "dht11":
            return device.poll(now)
        if name == "keypad":
            rows, columns = device
            keys = set()
            for index, row in enumerate(rows):
                row.output_with_state(False)
                try:
                    keys.update(index * 4 + col for col, button in enumerate(columns) if button.is_pressed)
                finally:
                    row.function = "input"
            return [(name, "keypad", {"keys": None if ghosted(keys) else sorted(keys)}, now)]
        if name in ("bh1750", "adxl345"):
            device.poll(now)
            if device.status[name] != "ready":
                raise OSError(device.status[name])
            record = device.observation_snapshot().get("light" if name == "bh1750" else "tilt")
            if record:
                if name == "bh1750":
                    return [(name, "light", {"lux": record[1]}, record[2])]
                return [(name, "tilt", {"degrees": record[1]}, record[2])]
        return []

    def fail(self, name, now, error, state="error"):
        part = self.parts[name]
        part.state, part.reason = state, str(error)
        LOG.warning("Device %s %s: %s", name, state, error)
        self._close(part)
        part.due = now + 3

    def tick(self, now):
        for name, part in self.parts.items():
            if now < part.due:
                continue
            if part.resources is None:
                part.resources = ExitStack()
                try:
                    part.device = self._open(name, part.spec, part.resources, now)
                except Exception as error:
                    self.fail(name, now, error, "unavailable")
                    yield from ((sensor, "status", {"state": part.state, "reason": part.reason}, now)
                                for sensor in SENSOR_IDS.get(name, ()))
                    if name == "keypad":
                        yield ("keypad", "status", {"state": part.state, "reason": part.reason}, now)
                    continue
                part.state, part.reason = "ready", ""
            if name not in SAMPLE_PERIOD:
                continue
            part.due = now + SAMPLE_PERIOD[name]
            try:
                yield from self._sample(name, part, now)
            except Exception as error:
                self.fail(name, now, error)
                sensors = ("keypad",) if name == "keypad" else SENSOR_IDS.get(name, ())
                yield from ((sensor, "status", {"state": part.state, "reason": part.reason}, now)
                            for sensor in sensors)

    def output(self, name):
        part = self.parts.get(name)
        return part.device if part is not None and part.state == "ready" else None

    @staticmethod
    def _close(part):
        if part.resources is not None:
            try:
                part.resources.close()
            except Exception:
                LOG.exception("Peripheral close failed")
            part.resources = part.device = None

    def close(self):
        for part in reversed(tuple(self.parts.values())):
            self._close(part)
