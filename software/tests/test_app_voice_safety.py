"""App-level preflight and shutdown; never opens an audio device."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from pocket_pi.app import App, main
from pocket_pi.render import Renderer
from pocket_pi.settings import Settings
from pocket_pi.voice import CancelToken


class AppVoiceSafetyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)

    def app(self, config, hardware=None):
        return App(Settings(self.path/'settings.json'), config, {}, Renderer(), hardware)

    def test_invalid_configuration_never_records(self):
        for voice in ({'enabled': 'false'}, {'enabled': True},
                      {'enabled': 1}, None):
            with self.subTest(voice=voice):
                app = self.app({'voice': voice})
                with patch('pocket_pi.app.CommandRunner') as runner:
                    app.voice_turn(app.generation, CancelToken(), app.state.character)
                    runner.assert_not_called()
                app.tick()
                self.assertEqual(app.state.mood.value, 'error')
                self.assertFalse(app.memories[app.state.character].snapshot())
                app.close()

    def test_cli_preflight_precedes_hardware_creation(self):
        config = self.path/'config.json'
        config.write_text(json.dumps({'voice': {'enabled': 'false'}}))
        with patch('pocket_pi.peripherals.BreadboardHardware') as hardware:
            with self.assertRaises(SystemExit) as error:
                main(['--mode', 'hdmi', '--config', str(config),
                      '--settings', str(self.path/'settings.json')])
            self.assertEqual(error.exception.code, 2)
            hardware.assert_not_called()

    def test_shutdown_timeout_reports_failure_and_releases_hardware(self):
        hardware = Mock()
        app = self.app({}, hardware)
        worker = app.thread = Mock()
        worker.is_alive.return_value = True
        token = app.token = CancelToken()
        for memory in app.memories.values():
            memory.remember('private', 'reply')
        with self.assertRaisesRegex(TimeoutError, 'Voice worker'):
            app.close()
        worker.join.assert_called_once_with(timeout=3)
        self.assertTrue(token.is_cancelled())
        self.assertTrue(all(not memory.snapshot() for memory in app.memories.values()))
        hardware.close.assert_called_once()
        app.close()
        hardware.close.assert_called_once()

    def test_normal_shutdown_is_idempotent(self):
        hardware = Mock()
        app = self.app({}, hardware)
        app.thread = Mock()
        app.thread.is_alive.return_value = False
        app.close()
        app.close()
        app.thread.join.assert_called_once_with(timeout=3)
        hardware.close.assert_called_once()
