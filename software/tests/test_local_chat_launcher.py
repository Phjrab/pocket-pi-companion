"""Launcher lifecycle and loopback port checks."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import shlex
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

    def test_sensor_log_is_forwarded_with_its_speed(self):
        self.args.sensor_replay = self.args.assets / 'sensors.jsonl'
        self.args.sensor_replay.write_text('')
        self.args.replay_speed = 2.0
        args = self.lifecycle()
        self.assertEqual(Path(args[args.index('--sensor-replay')+1]).resolve(), self.args.sensor_replay.resolve())
        self.assertEqual(args[args.index('--replay-speed')+1], '2.0')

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
            return app.call_args.args[0] if app.called else None

    def test_success(self):
        self.lifecycle()

    def test_ibus_recovery_runs_after_model_readiness_and_before_app(self):
        self.args.input_method = 'ibus'
        self.args.desktop_notify = True
        process = Mock()
        calls = Mock()
        calls.app.return_value = 0
        with patch.dict(os.environ), patch.object(launcher, 'require_free_port'), \
                patch.object(launcher.subprocess, 'Popen', return_value=process), \
                patch.object(launcher, 'LoadingWindow', return_value=calls.loading), \
                patch.object(launcher, 'ready', calls.ready), \
                patch.object(launcher, 'recover_ibus', calls.recover), patch.object(launcher, 'stop'):
            self.assertEqual(launcher.run(self.args, calls.app), 0)
            self.assertEqual(os.environ['XMODIFIERS'], '@im=ibus')
        self.assertEqual([call[0] for call in calls.mock_calls], ['ready', 'recover', 'loading.close', 'app'])
        calls.recover.assert_called_once_with(progress=calls.loading.update)
        self.assertNotIn('--input-method', calls.app.call_args.args[0])

    def test_inherited_xim_does_not_opt_in_to_recovery(self):
        with patch.dict(os.environ, {'XMODIFIERS': '@im=ibus'}), patch.object(launcher, 'recover_ibus') as recovery:
            self.lifecycle()
        recovery.assert_not_called()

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
        runtime = Path(self.temp.name) / 'runtime'
        runtime.mkdir(mode=0o700)
        with patch.dict(os.environ, {'XDG_RUNTIME_DIR': str(runtime)}):
            with launcher.instance_lock():
                with self.assertRaises(launcher.AlreadyRunning):
                    with launcher.instance_lock():
                        self.fail('Duplicate lock acquired')
            with launcher.instance_lock():
                pass

    def test_duplicate_opt_in_invocation_stops_before_startup(self):
        runtime = Path(self.temp.name) / 'runtime'
        runtime.mkdir(mode=0o700)
        argv = ['--input-method', 'ibus']
        for name in ('server', 'model', 'config', 'assets', 'settings'):
            argv.extend(('--' + name, str(getattr(self.args, name))))
        with patch.dict(os.environ, {'XDG_RUNTIME_DIR': str(runtime)}), launcher.instance_lock(), \
                patch.object(launcher, 'run') as run, patch.object(launcher, 'notify') as notify:
            self.assertEqual(launcher.main(argv), 1)
        run.assert_not_called()
        notify.assert_called_once()

    def test_lock_released_on_exception(self):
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


class IBusRecoveryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='input method ')
        self.addCleanup(temp.cleanup)
        home = Path(temp.name).resolve()
        config_home = home / 'config'
        self.entry = config_home / 'autostart/pocket-pi-ibus.desktop'
        self.entry.parent.mkdir(parents=True)
        legacy = home / 'pocket-pi-validation-20261114/software/scripts/ibus_layout_panel.py'
        self.entry_text = ('[Desktop Entry]\nType=Application\n'
                           f'Exec=/usr/bin/ibus-daemon --daemonize --xim "--panel=/usr/bin/python3 {legacy}" '
                           '--emoji-extension=disable\n')
        self.entry.write_text(self.entry_text)
        self.entry.chmod(0o664)
        panel = Path(launcher.__file__).resolve().with_name('ibus_layout_panel.py')
        self.start_command = ('/usr/bin/ibus-daemon', '--daemonize', '--xim',
                              '--panel=/usr/bin/python3 ' + shlex.quote(str(panel)), '--emoji-extension=disable')
        self.enterContext(patch.object(launcher.Path, 'home', return_value=home))
        self.enterContext(patch.object(launcher.sys, 'platform', 'linux'))
        self.enterContext(patch.dict(os.environ, {'DISPLAY': ':1', 'XDG_CONFIG_HOME': str(config_home)}))
        os.environ.pop('IBUS_ADDRESS', None)
        self.enterContext(patch.object(launcher.secrets, 'token_hex', return_value='testnonce'))
        self.address = 'unix:abstract=pocket-pi-ibus-testnonce'
        self.daemon = (*self.start_command, '--address=' + self.address)
        self.engine = ('/usr/bin/ibus', 'engine')
        self.command = self.enterContext(patch.object(launcher.subprocess, 'run'))

    def statuses(self, *statuses):
        self.command.side_effect = [subprocess.CompletedProcess([], status) for status in statuses]

    def commands(self):
        return [call.args[0] for call in self.command.call_args_list]

    def test_active_bus_keeps_existing_engine_and_panel(self):
        self.statuses(0)
        launcher.recover_ibus()
        self.assertEqual(self.commands(), [launcher.IBUS_PROBE])

    def test_cold_start_restores_only_unambiguous_hangul_on_the_owned_bus(self):
        ok = subprocess.CompletedProcess([], 0, b'', b'')
        unset = subprocess.CompletedProcess([], 1, b'', b'No global engine.\nNo engine is set.\n')
        hangul = subprocess.CompletedProcess([], 0, b"['hangul']\n", b'')
        empty = subprocess.CompletedProcess([], 0, b'@as []\n', b'')
        multiple = subprocess.CompletedProcess([], 0, b"['anthy', 'hangul']\n", b'')
        active = subprocess.CompletedProcess([], 0, b'anthy\n', b'')
        lost = subprocess.CompletedProcess([], 1, b'', b"Can't connect to IBus.\n")
        for outcomes, expected_set in [([unset, hangul, empty, unset, ok], True),
                                       ([active], False), ([lost], False), ([unset, empty], False),
                                       ([unset, multiple], False), ([unset, hangul, multiple], False),
                                       ([unset, hangul, empty, active], False),
                                       ([unset, FileNotFoundError()], False),
                                       ([unset, hangul, empty, subprocess.TimeoutExpired(self.engine, 1)], False)]:
            with self.subTest(outcomes=outcomes):
                self.command.reset_mock(side_effect=True)
                self.command.side_effect = [lost, ok, ok, *outcomes]
                with patch.object(launcher.os, 'access', return_value=False):
                    launcher.recover_ibus()
                calls = self.command.call_args_list
                self.assertEqual(self.commands()[:3], [launcher.IBUS_PROBE, self.daemon, launcher.IBUS_PROBE])
                self.assertEqual(self.commands().count((*self.engine, 'hangul')), int(expected_set))
                for call in calls[3:]:
                    if call.args[0][:2] == self.engine:
                        self.assertEqual(call.kwargs['env']['IBUS_ADDRESS'], self.address)
                if expected_set:
                    settings = ('/usr/bin/gsettings', 'get', 'org.freedesktop.ibus.general')
                    self.assertEqual(self.commands()[3:], [self.engine, (*settings, 'preload-engines'),
                                                           (*settings, 'engines-order'), self.engine,
                                                           (*self.engine, 'hangul')])

    def test_session_with_explicit_bus_address_keeps_its_engine_policy(self):
        self.statuses(1, 0, 0)
        with patch.dict(os.environ, {'IBUS_ADDRESS': 'unix:path=/session/custom'}), \
                patch.object(launcher.os, 'access', return_value=False):
            launcher.recover_ibus()
        self.assertEqual(self.commands(), [launcher.IBUS_PROBE, self.start_command, launcher.IBUS_PROBE])

    def test_missing_bus_uses_release_panel_with_deployed_0664_entry(self):
        self.statuses(1, 0, 1, 0, 0)
        with patch.object(launcher.os, 'access', return_value=False), patch.object(launcher.time, 'sleep'):
            launcher.recover_ibus()
        self.assertEqual(self.commands(), [launcher.IBUS_PROBE, self.daemon,
                                           launcher.IBUS_PROBE, launcher.IBUS_PROBE, self.engine])
        self.assertTrue(all(0 < call.kwargs['timeout'] <= 1 for call in self.command.call_args_list))
        self.assertEqual(self.entry.stat().st_mode & 0o777, 0o664)
        self.assertEqual(self.entry.read_text(), self.entry_text)

    def test_rejects_modified_start_command(self):
        for old, new in [('/usr/bin/ibus-daemon', '/bin/sh'), ('--xim', '--xim --replace'),
                         ('/usr/bin/python3', '/tmp/python'), ('ibus_layout_panel.py', 'other.py'),
                         ('--emoji-extension=disable', '--emoji-extension=/tmp/other')]:
            with self.subTest(new=new):
                self.entry.write_text(self.entry_text.replace(old, new))
                self.command.reset_mock(side_effect=True)
                self.statuses(1)
                launcher.recover_ibus()
                self.assertEqual(self.commands(), [launcher.IBUS_PROBE])

    def test_rejects_world_writable_standard_entry(self):
        self.entry.chmod(0o666)
        self.assertIsNone(launcher.ibus_start_command())

    def test_panel_argument_contains_only_release_path_even_with_spaces(self):
        release = self.entry.parent / "candidate's release"
        release.mkdir()
        panel = release / 'ibus_layout_panel.py'
        panel.touch()
        with patch.object(launcher, '__file__', str(release / 'run_local_chat.py')):
            command = launcher.ibus_start_command()
            self.assertEqual(shlex.split(command[3].removeprefix('--panel=')), ['/usr/bin/python3', str(panel)])
            panel.unlink()
            self.assertIsNone(launcher.ibus_start_command())
            panel.symlink_to(self.entry)
            self.assertIsNone(launcher.ibus_start_command())

    def test_waits_for_xim_registration_when_xprop_is_available(self):
        probe = ('/usr/bin/xprop', '-root', 'XIM_SERVERS')
        self.command.side_effect = [
            subprocess.CompletedProcess([], status, stdout)
            for status, stdout in [(1, b''), (0, b''), (0, b''), (0, b'XIM_SERVERS: not found.'),
                                   (0, b''), (0, b'XIM_SERVERS(ATOM) = @server=ibus'), (0, b'anthy')]
        ]
        with patch.object(launcher.os, 'access', return_value=True), patch.object(launcher.time, 'sleep'):
            launcher.recover_ibus()
        self.assertEqual(self.commands(), [launcher.IBUS_PROBE, self.daemon,
                                           launcher.IBUS_PROBE, probe, launcher.IBUS_PROBE, probe, self.engine])

    def test_missing_or_slow_ibus_client_does_not_try_to_launch(self):
        for error in (FileNotFoundError(), subprocess.TimeoutExpired(launcher.IBUS_PROBE, 1)):
            with self.subTest(error=error):
                self.command.reset_mock(side_effect=True)
                self.command.side_effect = error
                launcher.recover_ibus()
                self.assertEqual(self.commands(), [launcher.IBUS_PROBE])

    def test_skips_absent_disabled_or_symlink_entry(self):
        self.entry.unlink()
        for variant in ('absent', 'disabled', 'symlink'):
            with self.subTest(variant=variant):
                if variant == 'disabled':
                    self.entry.write_text(self.entry_text + 'Hidden=true\n')
                elif variant == 'symlink':
                    target = self.entry.with_name('other.desktop')
                    self.entry.rename(target)
                    target.write_text(self.entry_text)
                    self.entry.symlink_to(target)
                self.command.reset_mock(side_effect=True)
                self.statuses(1)
                launcher.recover_ibus()
                self.assertEqual(self.commands(), [launcher.IBUS_PROBE])

    def test_slow_start_has_one_attempt_with_an_overall_deadline(self):
        self.statuses(1, 0, 1)
        with patch.object(launcher.os, 'access', return_value=False), \
                patch.object(launcher.time, 'monotonic', side_effect=[0, .1, .2, 4.8, 4.9, 4.95, 5]), \
                patch.object(launcher.time, 'sleep') as sleep:
            launcher.recover_ibus()
        self.assertEqual(self.commands(), [launcher.IBUS_PROBE, self.daemon,
                                           launcher.IBUS_PROBE])
        self.assertAlmostEqual(self.command.call_args.kwargs['timeout'], .1)
        self.assertAlmostEqual(sleep.call_args.args[0], .05)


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
