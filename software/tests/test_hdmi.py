import time
import builtins
import contextlib
import io
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from pocket_pi.app import main
from pocket_pi.display import Viewport, TkDisplay
from pocket_pi.peripherals import BreadboardHardware, validate_peripherals, peripherals_enabled


class ViewportTests(unittest.TestCase):
    def test_letterbox_and_center(self):
        v = Viewport.fit(1920, 1080)
        self.assertEqual((v.x, v.y, v.width, v.height), (240, 0, 1440, 1080))
        self.assertIsNone(v.point(0, 100))
        self.assertIsNone(v.point(1680, 100))
        self.assertEqual(v.point(960, 540), (160, 120))
        self.assertEqual(v.point(239, 0, clamp=True), (0, 0))
        self.assertEqual(v.point(1920, 1080, clamp=True), (319, 239))

    def test_portrait_and_legacy_size(self):
        self.assertEqual(Viewport.fit(640, 480).point(100, 80), (50, 40))
        v = Viewport.fit(480, 640)
        self.assertEqual((v.x, v.y, v.width, v.height), (0, 140, 480, 360))
        self.assertIsNone(v.point(10, 100))
        self.assertEqual(v.point(240, 320), (160, 120))

    def test_pointer_ignores_margin_and_releases_outside(self):
        d = object.__new__(TkDisplay)
        d.viewport = Viewport.fit(1920, 1080)
        d.dragging = False
        d.app = Mock()
        d.pointer('pointer_down', types.SimpleNamespace(x=10, y=20))
        d.pointer('pointer_up', types.SimpleNamespace(x=960, y=540))
        d.app.event.assert_not_called()
        d.pointer('pointer_down', types.SimpleNamespace(x=960, y=540))
        d.pointer('pointer_up', types.SimpleNamespace(x=1900, y=540))
        self.assertEqual(d.app.event.call_args.args, ('pointer_up', (319, 120)))
        self.assertFalse(d.dragging)

    def test_new_press_in_margin_rejects_stale_drag(self):
        d = object.__new__(TkDisplay)
        d.viewport = Viewport.fit(1920, 1080)
        d.dragging = False
        d.app = Mock()
        d.pointer('pointer_down', types.SimpleNamespace(x=960, y=540))
        d.app.reset_mock()
        # A release can be lost when focus changes. A new press must still
        # obey the viewport boundary instead of inheriting drag clamping.
        d.pointer('pointer_down', types.SimpleNamespace(x=10, y=20))
        d.pointer('pointer_move', types.SimpleNamespace(x=960, y=540))
        d.pointer('pointer_up', types.SimpleNamespace(x=960, y=540))
        d.app.event.assert_not_called()
        self.assertFalse(d.dragging)

    def test_escape_cancels_drag_and_exits_fullscreen(self):
        d = object.__new__(TkDisplay)
        d.viewport = Viewport.fit(1920, 1080)
        d.dragging = True
        d.app = Mock()
        d.root = Mock()
        self.assertEqual(d.escape(), 'break')
        d.app.event.assert_called_once_with('cancel')
        d.root.attributes.assert_called_once_with('-fullscreen', False)
        self.assertFalse(d.dragging)
        d.app.reset_mock()
        d.pointer('pointer_up', types.SimpleNamespace(x=960, y=540))
        d.app.event.assert_not_called()

    def test_partial_window_initialization_destroys_root(self):
        root = Mock()
        root.title.side_effect = RuntimeError('window setup failed')
        with patch('tkinter.Tk', return_value=root), self.assertRaisesRegex(RuntimeError, 'window setup failed'):
            TkDisplay(Mock())
        root.destroy.assert_called_once()

    def test_close_and_callback_error(self):
        d = object.__new__(TkDisplay)
        d.closed = False; d.after_id = 'timer'; d.root = Mock(); d.app = Mock()
        error = RuntimeError('render failed')
        d.callback_error(RuntimeError, error, None)
        d.close()
        self.assertIs(d.error, error)
        d.root.destroy.assert_called_once()
        d.app.close.assert_called_once()
        d.root.after_cancel.assert_called_once_with('timer')


def sensor_samples(hw, tick, count):
    deadline = time.monotonic() + 1
    events = []
    while len(events) < count and time.monotonic() < deadline:
        events.extend(hw.poll(tick))
        if len(events) < count:
            time.sleep(.002)
    return events


class PeripheralTests(unittest.TestCase):
    def test_empty_imports_no_hardware(self):
        real_import = builtins.__import__
        def guarded(name, *args, **kwargs):
            if name.split('.')[0] in ('gpiozero', 'lgpio', 'spidev', 'smbus2'):
                raise AssertionError('Unexpected hardware import')
            return real_import(name, *args, **kwargs)
        with patch('builtins.__import__', side_effect=guarded):
            hw = BreadboardHardware({})
            self.assertEqual(hw.poll(100), [])
            hw.brightness(50); hw.speaker(True); hw.close(); hw.close()

    def test_validation(self):
        invalid = [[], {'unknown': {}}, {'amp': True}, {'amp': {'enabled': 1}},
            {'amp': {'enabled': True}}, {'amp': {'enabled': True, 'pin': True}},
            {'buttons': {'enabled': True}}, {'buttons': {'pins': {'no': 5}}},
            {'adxl345': {'bus': -1}}, {'bh1750': {'address': 128}},
            {'bh1750': {'enable': True}},
            {'buttons': {'enabled': True, 'pins': {'ptt': 5, 'menu': 5}}},
            {'amp': {'enabled': True, 'pin': 2}, 'bh1750': {'enabled': True}},
            {'adxl345': {'enabled': True, 'address': 35}, 'bh1750': {'enabled': True}}]
        for cfg in invalid:
            with self.subTest(cfg=cfg), self.assertRaises(ValueError):
                validate_peripherals(cfg)
        self.assertFalse(peripherals_enabled({'bh1750': {'enabled': False}}))
        self.assertTrue(peripherals_enabled({'bh1750': {'enabled': True}}))

    def test_independent_startup_failure_and_cleanup(self):
        resource = Mock()
        def opening(hw, name, spec):
            if name == 'adxl345':
                hw._keep(name, resource)
                raise OSError('sensor missing')
            return {'ptt': types.SimpleNamespace(is_pressed=True)}
        with patch.object(BreadboardHardware, '_open', opening), self.assertLogs('pocket_pi.peripherals'):
            hw = BreadboardHardware({'adxl345': {'enabled': True}, 'buttons': {'enabled': True, 'pins': {'ptt': 5}}})
        resource.close.assert_called_once()
        self.assertIn('unavailable', hw.status['adxl345'])
        self.assertEqual(hw.poll(0), [('listen', None)])
        self.assertEqual(hw.poll(0), [])
        hw.close(); self.assertEqual(hw.poll(100), [])

    def test_sensor_runtime_fault_isolated(self):
        bus = Mock(); bus.read_i2c_block_data.side_effect = OSError('unplugged')
        with patch.object(BreadboardHardware, '_open', return_value=(bus, 0x53)):
            hw = BreadboardHardware({'adxl345': {'enabled': True}})
        hw.sensor_ready = 0
        with self.assertLogs('pocket_pi.peripherals'):
            self.assertEqual(hw.poll(1), [])
            hw._readers['adxl345'].join(timeout=1)
        self.assertEqual(hw.poll(2), [])
        self.assertEqual(bus.read_i2c_block_data.call_count, 1)
        hw.close()

    def test_amp_starts_off_and_closes(self):
        amp = Mock()
        def opening(hw, name, spec):
            return hw._keep(name, amp)
        with patch.object(BreadboardHardware, '_open', opening):
            hw = BreadboardHardware({'amp': {'enabled': True, 'pin': 22}})
        hw.speaker(True); amp.on.assert_called_once()
        hw.close(); hw.close(); hw.speaker(True)
        amp.off.assert_called_once(); amp.close.assert_called_once()

    def test_real_adapter_calls_using_fake_modules(self):
        factory = Mock(); buttons = []
        def button(*args, **kwargs):
            b = Mock(is_pressed=False); buttons.append(b); return b
        gpio = types.ModuleType('gpiozero'); gpio.Button = button
        gpio.DigitalOutputDevice = Mock(return_value=Mock())
        lgpio = types.ModuleType('gpiozero.pins.lgpio'); lgpio.LGPIOFactory = Mock(return_value=factory)
        bus = Mock(); bus.read_byte_data.return_value = 0xE5
        bus.read_i2c_block_data.return_value = [0, 1, 0, 0, 0, 1]
        smbus = types.ModuleType('smbus2'); smbus.SMBus = Mock(return_value=bus)
        smbus.i2c_msg = Mock(); smbus.i2c_msg.read.return_value = [0, 120]
        with patch.dict(sys.modules, {'gpiozero': gpio, 'gpiozero.pins.lgpio': lgpio, 'smbus2': smbus}):
            hw = BreadboardHardware({'buttons': {'enabled': True, 'pins': {'ptt': 5}},
                'amp': {'enabled': True, 'pin': 22}, 'adxl345': {'enabled': True}, 'bh1750': {'enabled': True}})
            gpio.DigitalOutputDevice.assert_called_once_with(22, initial_value=False, pin_factory=factory)
            hw.sensor_ready = 0
            self.assertCountEqual(sensor_samples(hw, 1, 2), [('tilt', 45.0), ('light', 100.0)])
            self.assertEqual(hw.poll(1.1), [])
            buttons[0].is_pressed = True
            self.assertEqual(hw.poll(1.2), [('listen', None)])
            hw.close()


class EntryTests(unittest.TestCase):
    def test_hdmi_no_hardware_legacy_defaults_ignored(self):
        with tempfile.TemporaryDirectory() as d, patch('pocket_pi.display.TkDisplay') as display, patch('pocket_pi.hardware.PiHardware') as spi:
            main(['--mode', 'hdmi', '--settings', str(Path(d)/'settings.json')])
            display.return_value.run.assert_called_once()
            spi.assert_not_called()
            app = display.call_args.args[0]
            self.assertEqual(app.hw.status, {})
            self.assertTrue(app.closed)

    def test_enabled_hardware_needs_confirmation(self):
        with tempfile.TemporaryDirectory() as d:
            config = Path(d)/'config.json'
            config.write_text('{"peripherals":{"bh1750":{"enabled":true}}}')
            for args in (['--mode', 'hdmi'], ['--mode', 'desktop', '--hardware-confirmed']):
                with patch('pocket_pi.peripherals.BreadboardHardware') as hw, contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                    main(args+['--config', str(config)])
                hw.assert_not_called()

    def test_failed_display_closes_hardware(self):
        with tempfile.TemporaryDirectory() as d, patch('pocket_pi.display.TkDisplay', side_effect=RuntimeError('no display')), patch('pocket_pi.peripherals.BreadboardHardware') as hw:
            with self.assertRaisesRegex(RuntimeError, 'local desktop session'):
                main(['--mode','hdmi','--settings',str(Path(d)/'settings.json')])
            hw.return_value.close.assert_called_once()

    def test_hdmi_brightness_is_monitor_control(self):
        from pocket_pi.app import App, MENU_KEYS
        from pocket_pi.render import Renderer
        from pocket_pi.settings import Settings
        with tempfile.TemporaryDirectory() as d:
            app = App(Settings(Path(d)/'settings.json'), {}, {}, Renderer(), BreadboardHardware({}))
            app.selected = MENU_KEYS.index('brightness')
            before = app.settings.values['brightness']
            app.change()
            self.assertEqual(app.settings.values['brightness'], before)
            app.menu = True
            self.assertEqual(app.frame(0).size, (320, 240))
            app.close()

    def test_bad_window_size(self):
        for value in ('1x1','640','-640x480','a','640x480x1'):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                main(['--mode','hdmi','--window-size='+value])

    def test_legacy_pi_still_requires_confirmation(self):
        with patch('pocket_pi.hardware.PiHardware') as hw, contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            main(['--mode','pi'])
        hw.assert_not_called()


if __name__ == '__main__':
    unittest.main()
