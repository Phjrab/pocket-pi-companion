"""Optional hardware regression tests; all GPIO/I2C access is mocked."""
import time
import threading
import builtins
import sys
import types
import unittest
from unittest.mock import Mock, call, patch

from pocket_pi.peripherals import BreadboardHardware

SUPPORTED_ADDRESSES = {'adxl345': (0x53, 0x1D), 'bh1750': (0x23, 0x5C)}


class BreadboardSafetyTests(unittest.TestCase):
    def buses(self, *buses):
        module = types.ModuleType('smbus2')
        module.SMBus = Mock(side_effect=buses)
        module.i2c_msg = Mock()
        module.i2c_msg.read.return_value = [0, 120]
        return module

    def test_explicitly_disabled_devices_never_import_hardware(self):
        original_import = builtins.__import__

        def guarded(name, *args, **kwargs):
            if name.split('.')[0] in ('gpiozero', 'lgpio', 'smbus2', 'spidev'):
                raise AssertionError('Hardware import while disabled')
            return original_import(name, *args, **kwargs)

        config = {name: {'enabled': False} for name in
                  ('buttons', 'amp', 'adxl345', 'bh1750')}
        with patch('builtins.__import__', side_effect=guarded):
            hardware = BreadboardHardware(config)
            self.assertEqual(hardware.poll(float('inf')), [])
            hardware.speaker(True)
            hardware.close()
            hardware.close()
        self.assertEqual(set(hardware.status.values()), {'disabled'})

    def test_unsupported_addresses_rejected_before_any_device_opens(self):
        for name, address in (('adxl345', 0x23), ('bh1750', 0x53),
                              ('bh1750', 0x08), ('bh1750', 0x77)):
            config = {'amp': {'enabled': True, 'pin': 22},
                      name: {'enabled': True, 'address': address}}
            with self.subTest(name=name, address=address), \
                    patch.object(BreadboardHardware, '_open') as opening:
                with self.assertRaisesRegex(ValueError, 'address must be one of'):
                    BreadboardHardware(config)
                opening.assert_not_called()

    def test_each_supported_address_is_used_and_stopped_before_bus_close(self):
        for name, addresses in SUPPORTED_ADDRESSES.items():
            for address in addresses:
                bus = Mock()
                bus.read_byte_data.return_value = 0xE5
                with self.subTest(name=name, address=address), \
                        patch.dict(sys.modules, {'smbus2': self.buses(bus)}):
                    hardware = BreadboardHardware({name: {'enabled': True, 'address': address}})
                    hardware.close()
                    hardware.close()
                if name == 'adxl345':
                    self.assertEqual(bus.mock_calls, [
                        call.read_byte_data(address, 0x00),
                        call.write_byte_data(address, 0x31, 0x08),
                        call.write_byte_data(address, 0x2D, 0x08),
                        call.write_byte_data(address, 0x2D, 0x00), call.close()])
                else:
                    self.assertEqual(bus.mock_calls, [
                        call.write_byte(address, 0x10),
                        call.write_byte(address, 0x00), call.close()])

    def test_identity_mismatch_never_writes_and_other_sensor_survives(self):
        accel, light = Mock(), Mock()
        accel.read_byte_data.return_value = 0x00
        with patch.dict(sys.modules, {'smbus2': self.buses(accel, light)}), \
                self.assertLogs('pocket_pi.peripherals'):
            hardware = BreadboardHardware({'adxl345': {'enabled': True},
                                          'bh1750': {'enabled': True}})
        self.assertIn('unavailable', hardware.status['adxl345'])
        self.assertEqual(hardware.status['bh1750'], 'ready')
        hardware.close()
        accel.write_byte_data.assert_not_called()
        accel.close.assert_called_once()
        light.close.assert_called_once()

    def test_partial_initialization_stops_selected_sensor_then_releases_bus(self):
        for name in SUPPORTED_ADDRESSES:
            bus = Mock()
            bus.read_byte_data.return_value = 0xE5
            if name == 'adxl345':
                bus.write_byte_data.side_effect = [None, OSError('start failed'), None]
                stop = call.write_byte_data(0x53, 0x2D, 0x00)
            else:
                bus.write_byte.side_effect = [OSError('start failed'), None]
                stop = call.write_byte(0x23, 0x00)
            with self.subTest(name=name), \
                    patch.dict(sys.modules, {'smbus2': self.buses(bus)}), \
                    self.assertLogs('pocket_pi.peripherals'):
                hardware = BreadboardHardware({name: {'enabled': True}})
                self.assertIn('unavailable', hardware.status[name])
                hardware.close()
            self.assertEqual(bus.mock_calls[-2:], [stop, call.close()])
            bus.close.assert_called_once()

    def wait_sample(self, hardware):
        deadline = time.monotonic() + 1
        while time.monotonic() < deadline:
            sample = hardware.poll(time.monotonic())
            if sample:
                return sample
            time.sleep(.002)
        self.fail('No sample within one second')

    def test_stalled_sensor_does_not_block_cancel_other_sensor_or_close(self):
        entered, release, closed = threading.Event(), threading.Event(), threading.Event()
        accel, light = Mock(), Mock()
        accel.read_byte_data.return_value = 0xE5
        def delayed(*args):
            entered.set()
            release.wait(2)
            return [0] * 6
        accel.read_i2c_block_data.side_effect = delayed
        accel.close.side_effect = closed.set
        with patch.dict(sys.modules, {'smbus2': self.buses(accel, light)}):
            hardware = BreadboardHardware({'adxl345': {'enabled': True}, 'bh1750': {'enabled': True}})
            hardware.sensor_ready = 0
            try:
                self.assertIn(('light',100.0), self.wait_sample(hardware))
                self.assertTrue(entered.wait(1))
                hardware.devices['buttons'] = {'back': Mock(is_pressed=True)}
                self.assertIn(('cancel', None), hardware.poll(time.monotonic()))
                hardware.close()
                self.assertFalse(closed.is_set())
                self.assertEqual(hardware.poll(time.monotonic()), [])
            finally:
                release.set()
                hardware.close()
            self.assertTrue(closed.wait(1))
            accel.close.assert_called_once()
            light.close.assert_called_once()

    def test_runtime_fault_stops_only_failed_sensor_without_fake_values(self):
        accel, light = Mock(), Mock()
        accel.read_byte_data.return_value = 0xE5
        accel.read_i2c_block_data.side_effect = OSError('disconnected')
        with patch.dict(sys.modules, {'smbus2': self.buses(accel, light)}):
            hardware = BreadboardHardware({'adxl345': {'enabled': True},
                                          'bh1750': {'enabled': True}})
            hardware.sensor_ready = 0
            with self.assertLogs('pocket_pi.peripherals'):
                self.assertEqual(self.wait_sample(hardware), [('light', 100.0)])
            self.assertEqual(self.wait_sample(hardware), [('light', 100.0)])
            accel.read_i2c_block_data.assert_called_once()
            light.close.assert_not_called()
            hardware.close()
        accel.write_byte_data.assert_any_call(0x53, 0x2D, 0x00)
        accel.close.assert_called_once()
        light.close.assert_called_once()

    def test_shutdown_failure_does_not_prevent_other_resources_closing(self):
        accel, light = Mock(), Mock()
        accel.read_byte_data.return_value = 0xE5
        with patch.dict(sys.modules, {'smbus2': self.buses(accel, light)}):
            hardware = BreadboardHardware({'adxl345': {'enabled': True},
                                          'bh1750': {'enabled': True}})
        accel.write_byte_data.side_effect = OSError('bus lost')
        accel.close.side_effect = OSError('close failed')
        with self.assertLogs('pocket_pi.peripherals') as logs:
            hardware.close()
            hardware.close()
        self.assertIn('shutdown unconfirmed', '\n'.join(logs.output))
        accel.close.assert_called_once()
        light.write_byte.assert_any_call(0x23, 0x00)
        light.close.assert_called_once()
        self.assertEqual(hardware.poll(float('inf')), [])

    def test_interrupt_during_startup_stops_and_closes_all_open_sensors(self):
        accel, light = Mock(), Mock()
        accel.read_byte_data.return_value = 0xE5
        light.write_byte.side_effect = [KeyboardInterrupt(), None]
        with patch.dict(sys.modules, {'smbus2': self.buses(accel, light)}), \
                self.assertRaises(KeyboardInterrupt):
            BreadboardHardware({'adxl345': {'enabled': True},
                                'bh1750': {'enabled': True}})
        accel.write_byte_data.assert_any_call(0x53, 0x2D, 0x00)
        light.write_byte.assert_any_call(0x23, 0x00)
        accel.close.assert_called_once()
        light.close.assert_called_once()

    def test_partial_button_failure_and_amp_runtime_failure_are_isolated(self):
        first_button, amp = Mock(), Mock()
        button_factory, amp_factory = Mock(), Mock()
        gpio = types.ModuleType('gpiozero')
        gpio.Button = Mock(side_effect=[first_button, OSError('second button failed')])
        gpio.DigitalOutputDevice = Mock(return_value=amp)
        lgpio = types.ModuleType('gpiozero.pins.lgpio')
        lgpio.LGPIOFactory = Mock(side_effect=[button_factory, amp_factory])
        with patch.dict(sys.modules, {'gpiozero': gpio, 'gpiozero.pins.lgpio': lgpio}), \
                self.assertLogs('pocket_pi.peripherals'):
            hardware = BreadboardHardware({
                'buttons': {'enabled': True, 'pins': {'ptt': 5, 'back': 6}},
                'amp': {'enabled': True, 'pin': 22}})
        first_button.close.assert_called_once()
        button_factory.close.assert_called_once()
        self.assertIn('unavailable', hardware.status['buttons'])
        self.assertEqual(hardware.status['amp'], 'ready')
        gpio.DigitalOutputDevice.assert_called_once_with(
            22, initial_value=False, pin_factory=amp_factory)
        amp.on.side_effect = OSError('enable failed')
        with self.assertLogs('pocket_pi.peripherals'):
            hardware.speaker(True)
        hardware.speaker(True)
        hardware.close()
        amp.on.assert_called_once()
        amp.off.assert_called_once()
        amp.close.assert_called_once()
        amp_factory.close.assert_called_once()


if __name__ == '__main__':
    unittest.main()
