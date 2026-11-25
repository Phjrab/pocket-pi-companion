"""Launcher lifecycle and loopback port checks."""
import argparse
import importlib.util
import json
from pathlib import Path
import socket
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

spec = importlib.util.spec_from_file_location('local_chat_launcher', Path(__file__).resolve().parents[1] / 'scripts/run_local_chat.py')
launcher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(launcher)


class LauncherTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        server = root / 'server'
        server.write_text('placeholder')
        server.chmod(0o700)
        model = root / 'model.gguf'
        model.write_bytes(b'GGUF')
        config = root / 'config.json'
        config.write_text(json.dumps({'voice': {'enabled': False}, 'peripherals': {},
                                     'text_chat': {'enabled': True, 'endpoint': launcher.ENDPOINT, 'model': 'local', 'timeout': 20, 'max_tokens': 96}}))
        self.args = argparse.Namespace(server=server, model=model, config=config, assets=root,
                                       settings=root / 'settings.json', fullscreen=True, window_size='1280x800')

    def test_release_specific_cache(self):
        self.args.ascii_cache = self.args.assets / 'release cache'
        self.lifecycle()

    def lifecycle(self, ready_error=None, app_error=None):
        process = Mock()
        process.poll.return_value = None
        app = Mock(return_value=0, side_effect=app_error)
        with patch.object(launcher, 'require_free_port'), patch.object(launcher.subprocess, 'Popen', return_value=process) as spawn, patch.object(launcher, 'ready', side_effect=ready_error), patch.object(launcher, 'stop') as stop:
            if ready_error or app_error:
                with self.assertRaises(type(ready_error or app_error)):
                    launcher.run(self.args, app)
            else:
                self.assertEqual(launcher.run(self.args, app), 0)
                argv=app.call_args.args[0]
                self.assertIn('--fullscreen', argv)
                if getattr(self.args, 'ascii_cache', None):
                    self.assertEqual(argv[argv.index('--ascii-cache')+1], str(self.args.ascii_cache))
            stop.assert_called_once_with(process)
            self.assertIs(spawn.call_args.kwargs['stdout'], subprocess.DEVNULL)
            self.assertIs(spawn.call_args.kwargs['stderr'], subprocess.DEVNULL)
            if ready_error:
                app.assert_not_called()

    def test_success(self):
        self.lifecycle()

    def test_readiness_failure_cleanup(self):
        self.lifecycle(ready_error=TimeoutError())

    def test_app_exception_cleanup(self):
        self.lifecycle(app_error=RuntimeError())

    def test_interrupt_cleanup(self):
        self.lifecycle(app_error=KeyboardInterrupt())

    def test_occupied_port_does_not_spawn(self):
        with patch.object(launcher, 'require_free_port', side_effect=RuntimeError('occupied')), patch.object(launcher.subprocess, 'Popen') as spawn:
            with self.assertRaises(RuntimeError):
                launcher.run(self.args, Mock())
            spawn.assert_not_called()

    def test_endpoint_validation_before_port_or_spawn(self):
        data = json.loads(self.args.config.read_text())
        data['text_chat']['endpoint'] = 'http://127.0.0.1:8080/v1/chat/completions'
        self.args.config.write_text(json.dumps(data))
        with patch.object(launcher, 'require_free_port') as probe, patch.object(launcher.subprocess, 'Popen') as spawn:
            with self.assertRaises(ValueError):
                launcher.run(self.args, Mock())
            probe.assert_not_called()
            spawn.assert_not_called()

    def test_term_then_kill(self):
        process = Mock()
        process.poll.return_value = None
        process.wait.side_effect = [subprocess.TimeoutExpired('server', 5), 0]
        launcher.stop(process)
        process.terminate.assert_called_once()
        process.kill.assert_called_once()
        self.assertEqual(process.wait.call_count, 2)

    def test_readiness_rejects_dead_server(self):
        process = Mock()
        process.poll.return_value = 1
        with self.assertRaises(RuntimeError):
            launcher.ready(process)

    def test_duplicate_lock_and_release(self):
        import os
        runtime = Path(self.temp.name) / 'runtime'
        runtime.mkdir(mode=0o700)
        with patch.dict(os.environ, {'XDG_RUNTIME_DIR': str(runtime)}):
            with launcher.instance_lock():
                with self.assertRaises(launcher.AlreadyRunning):
                    with launcher.instance_lock():
                        self.fail('Duplicate lock acquired')
            with launcher.instance_lock():
                pass

    def test_lock_released_on_exception(self):
        import os
        runtime = Path(self.temp.name) / 'runtime'
        runtime.mkdir(mode=0o700)
        with patch.dict(os.environ, {'XDG_RUNTIME_DIR': str(runtime)}):
            with self.assertRaises(RuntimeError):
                with launcher.instance_lock():
                    raise RuntimeError('app failed')
            with launcher.instance_lock():
                pass

    def test_invalid_numeric_config_before_spawn(self):
        data = json.loads(self.args.config.read_text())
        data['text_chat']['timeout'] = 999
        self.args.config.write_text(json.dumps(data))
        with patch.object(launcher.subprocess, 'Popen') as spawn:
            with self.assertRaises(ValueError):
                launcher.run(self.args, Mock())
            spawn.assert_not_called()


class LoopbackPortTests(unittest.TestCase):
    def test_rejects_live_listener_then_accepts_immediate_restart(self):
        with socket.socket() as listener:
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            listener.bind((launcher.HOST, 0))
            address = listener.getsockname()
            listener.listen(1)
            with patch.object(launcher, 'PORT', address[1]), self.assertRaises(RuntimeError):
                launcher.require_free_port()
            # Close the server end of an established connection first so the
            # kernel can retain the connection tuple in TIME_WAIT.
            with socket.create_connection(address, timeout=2) as client:
                accepted, _ = listener.accept()
                with accepted:
                    accepted.shutdown(socket.SHUT_WR)
                self.assertEqual(client.recv(1), b'')
        with patch.object(launcher, 'PORT', address[1]):
            launcher.require_free_port()


if __name__ == '__main__':
    unittest.main()
