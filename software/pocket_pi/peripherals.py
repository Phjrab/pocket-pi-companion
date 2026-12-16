"""Opt-in breadboard peripherals, independent of the display backend.

No hardware modules are imported and no pins/buses are claimed for an empty
configuration. Unknown/mistyped configurations fail before hardware access.
Selected but unavailable devices are reported and disabled, not simulated.
"""
import logging
import math
import struct
import time
import threading

LOG = logging.getLogger(__name__)
BUTTON_EVENTS = {'ptt': 'listen', 'back': 'cancel', 'menu': 'menu'}
SENSOR_ADDRESSES = {'adxl345': (0x53, 0x1D), 'bh1750': (0x23, 0x5C)}


def validate_peripherals(config):
    if not isinstance(config, dict):
        raise ValueError('peripherals must be an object')
    if set(config) - {'buttons', 'amp', 'adxl345', 'bh1750'}:
        raise ValueError('Unknown peripheral; supported: buttons, amp, adxl345, bh1750')
    pins = []
    for name, spec in config.items():
        if not isinstance(spec, dict):
            raise ValueError(f'{name} must be an object')
        allowed = {'enabled', 'pins'} if name == 'buttons' else {'enabled', 'pin'} if name == 'amp' else {'enabled', 'bus', 'address'}
        if set(spec) - allowed or type(spec.get('enabled', False)) is not bool:
            raise ValueError(f'Invalid {name} configuration')
        if name == 'buttons':
            mapping = spec.get('pins', {})
            if not isinstance(mapping, dict) or set(mapping) - set(BUTTON_EVENTS):
                raise ValueError('buttons.pins supports ptt/back/menu only')
            if spec.get('enabled') and not mapping:
                raise ValueError('Enabled buttons require explicit BCM pins')
            values = list(mapping.values())
        elif name == 'amp':
            if spec.get('enabled') and 'pin' not in spec:
                raise ValueError('Enabled amp requires an explicit BCM pin')
            values = [spec['pin']] if 'pin' in spec else []
        else:
            values = []
            if 'bus' in spec and (type(spec['bus']) is not int or not 0 <= spec['bus'] <= 255):
                raise ValueError('I2C bus must be an integer in 0..255')
            if 'address' in spec and (type(spec['address']) is not int or not 0x08 <= spec['address'] <= 0x77):
                raise ValueError('I2C address must be a 7-bit integer in 0x08..0x77')
            if 'address' in spec and spec['address'] not in SENSOR_ADDRESSES[name]:
                raise ValueError(f'{name} address must be one of {SENSOR_ADDRESSES[name]}')
        for pin in values:
            if type(pin) is not int or not 2 <= pin <= 27:
                raise ValueError('GPIO must be a BCM integer in 2..27 (not a header pin number)')
        if spec.get('enabled'):
            pins.extend(values)
    if len(set(pins)) != len(pins):
        raise ValueError('Enabled GPIO assignments overlap')
    sensors = [s for n, s in config.items() if n in ('adxl345', 'bh1750') and s.get('enabled')]
    if sensors and ({2, 3} & set(pins)):
        raise ValueError('GPIO 2/3 are reserved for the I2C sensors')
    addresses = [(s.get('bus', 1), s.get('address', 0x53 if n == 'adxl345' else 0x23))
                 for n, s in config.items() if n in ('adxl345', 'bh1750') and s.get('enabled')]
    if len(set(addresses)) != len(addresses):
        raise ValueError('Enabled I2C devices overlap')
    return config


def peripherals_enabled(config):
    return any(s.get('enabled', False) for s in validate_peripherals(config).values())


class BreadboardHardware:
    """App hardware contract with independent, optional inputs and amp enable.

    Faults disable the affected component for this run. The status dict and a
    warning identify the failure; retry requires restarting after fixing wiring.
    """
    hdmi = True

    def __init__(self, config):
        self.config = validate_peripherals(config)
        self.resources = {}
        self.devices = {}
        self.status = {}
        self.previous = {}
        self.sensor_shutdown = {}
        self._stop = threading.Event()
        self._readers = {}
        self._samples = {}
        self._observations = {}
        self._sample_lock = threading.Lock()
        self.closed = False
        for name, spec in config.items():
            if not spec.get('enabled', False):
                self.status[name] = 'disabled'
                continue
            self.resources[name] = []
            try:
                self.devices[name] = self._open(name, spec)
                self.status[name] = 'ready'
            except Exception as exc:
                self._disable(name, exc)
            except BaseException:
                self.close()
                raise
        self.sensor_ready = time.monotonic() + .18

    def _keep(self, name, resource):
        self.resources[name].append(resource)
        return resource

    def _open(self, name, spec):
        if name in ('buttons', 'amp'):
            from gpiozero import Button, DigitalOutputDevice
            from gpiozero.pins.lgpio import LGPIOFactory
            factory = self._keep(name, LGPIOFactory())
            if name == 'amp':
                return self._keep(name, DigitalOutputDevice(spec['pin'], initial_value=False, pin_factory=factory))
            return {key: self._keep(name, Button(pin, pull_up=True, bounce_time=.04, pin_factory=factory))
                    for key, pin in spec['pins'].items()}
        from smbus2 import SMBus
        bus = self._keep(name, SMBus(spec.get('bus', 1)))
        address = spec.get('address', 0x53 if name == 'adxl345' else 0x23)
        if name == 'adxl345':
            if bus.read_byte_data(address, 0x00) != 0xE5:
                raise RuntimeError('ADXL345 identity mismatch')
            # Register before writes: even a failed transaction may have reached
            # the selected device. An identity mismatch must never cause writes.
            self.sensor_shutdown[name] = (bus, address)
            bus.write_byte_data(address, 0x31, 0x08)
            bus.write_byte_data(address, 0x2D, 0x08)
        else:
            self.sensor_shutdown[name] = (bus, address)
            bus.write_byte(address, 0x10)
        return bus, address

    def _stop_sensor(self, name):
        device = self.sensor_shutdown.pop(name, None)
        if device is None:
            return
        bus, address = device
        try:
            if name == 'adxl345':
                bus.write_byte_data(address, 0x2D, 0x00)  # standby
            else:
                bus.write_byte(address, 0x00)  # BH1750 power down
        except Exception as exc:
            # Closing the bus releases the host resource, not sensor power.
            LOG.warning('Peripheral %s shutdown unconfirmed: %s', name, exc)

    def _disable(self, name, exc):
        self.status[name] = f'unavailable: {type(exc).__name__}: {exc}'
        LOG.warning('Peripheral %s disabled: %s', name, exc)
        device = self.devices.pop(name, None)
        if name == 'amp' and device:
            try:
                device.off()
            except Exception:
                pass
        self._release(name)

    def observation_snapshot(self):
        """Copy measurements at their original read time for a dialogue request."""
        with self._sample_lock:
            return {} if self.closed else dict(self._observations)

    def poll(self, now):
        if self.closed:
            return []
        events = []
        if 'buttons' in self.devices:
            try:
                for key, button in self.devices['buttons'].items():
                    pressed = button.is_pressed
                    if pressed and not self.previous.get(key, False):
                        events.append((BUTTON_EVENTS[key], None))
                    self.previous[key] = pressed
            except Exception as exc:
                self._disable('buttons', exc)
        if now >= self.sensor_ready:
            for name in SENSOR_ADDRESSES:
                if name in self.devices and name not in self._readers:
                    reader = threading.Thread(target=self._sample_sensor, args=(name,),
                                              name=f'pocket-pi-{name}', daemon=True)
                    self._readers[name] = reader
                    reader.start()
        with self._sample_lock:
            for name in SENSOR_ADDRESSES:
                if name in self._samples:
                    events.append(self._samples.pop(name))
        return events

    def _sample_sensor(self, name):
        # The reader owns this sensor's fd until its last ioctl returns.
        bus, address = self.devices[name]
        try:
            while not self._stop.is_set():
                if name == 'adxl345':
                    raw = bytes(bus.read_i2c_block_data(address, 0x32, 6))
                    x, y, z = struct.unpack('<hhh', raw)
                    sample = ('tilt', math.degrees(math.atan2(x, math.hypot(y, z))))
                else:
                    from smbus2 import i2c_msg
                    msg = i2c_msg.read(address, 2)
                    bus.i2c_rdwr(msg)
                    high, low = msg
                    sample = ('light', ((high << 8) | low) / 1.2)
                with self._sample_lock:
                    if not self._stop.is_set():
                        self._samples[name] = sample
                        self._observations[sample[0]] = (name, sample[1], time.monotonic())
                if self._stop.wait(.25):
                    break
        except Exception as exc:
            with self._sample_lock:
                self._samples.pop(name, None)
                self._observations.pop('tilt' if name == 'adxl345' else 'light', None)
            self._disable(name, exc)
        finally:
            self._release(name)

    def _release(self, name):
        self._stop_sensor(name)
        self.devices.pop(name, None)
        for resource in reversed(self.resources.pop(name, [])):
            try:
                resource.close()
            except Exception as exc:
                LOG.warning('Peripheral %s close failed: %s', name, exc)

    def brightness(self, value):
        # HDMI panel backlight is not a GPIO PWM output. No monitor control implied.
        pass

    def speaker(self, on):
        amp = self.devices.get('amp')
        if amp is not None:
            try:
                (amp.on if on and not self.closed else amp.off)()
            except Exception as exc:
                self._disable('amp', exc)

    def close(self):
        if self.closed:
            return
        self.speaker(False)
        self.closed = True
        self._stop.set()
        for name in self.config:
            if name not in self._readers:
                self._release(name)
        for reader in self._readers.values():
            reader.join(timeout=.05)
            if reader.is_alive():
                LOG.warning('%s shutdown pending until I2C returns', reader.name)
