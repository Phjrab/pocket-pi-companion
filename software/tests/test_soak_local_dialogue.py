"""Measurement contract tests without Tk, a loaded model or GPIO."""
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from weakref import ref

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from soak_local_dialogue import (Frames, ProfileEnded, Trial, backend, observe_canvas_images,
                                 proc_snapshot, process_usage, source_revision, terminal_visible,
                                 verify_restart)


class SoakMeasurementsTests(unittest.TestCase):
    def test_owned_backend_cleanup_and_environment_isolation(self):
        args = SimpleNamespace(mock=False, server=Path('/test/llama'), model=Path('/test/model'))
        env = {'PATH': '/bin', 'OPENAI_API_KEY': 'synthetic-key', 'HF_TOKEN': 'synthetic-token'}
        with patch('soak_local_dialogue.os.environ', env), \
                patch('soak_local_dialogue.require_free_port'), \
                patch('soak_local_dialogue.subprocess.Popen') as spawn, \
                patch('soak_local_dialogue.ready') as ready, patch('soak_local_dialogue.stop') as stop:
            with self.assertRaisesRegex(RuntimeError, 'exercise failed'):
                with backend(args, {}) as (endpoint, process):
                    self.assertEqual(endpoint, 'http://127.0.0.1:18080/v1/chat/completions')
                    self.assertIs(process, spawn.return_value)
                    raise RuntimeError('exercise failed')
            self.assertEqual(spawn.call_args.kwargs['env'], {
                'PATH': '/bin', 'HF_HUB_OFFLINE': '1', 'HF_HUB_DISABLE_TELEMETRY': '1',
            })
            ready.assert_called_once_with(spawn.return_value)
            stop.assert_called_once_with(spawn.return_value)

    def test_archive_revision_and_explicit_override(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'SOURCE_COMMIT'
            sha = '123456789abcdef0' * 2 + '12345678'
            self.assertIsNone(source_revision(path))
            self.assertEqual(source_revision(path, sha.upper()), sha)
            path.write_text(sha + '\n')
            self.assertEqual(source_revision(path), sha)
            with self.assertRaisesRegex(ValueError, 'differs'):
                source_revision(path, '0' * 40)
            path.write_text('bad marker')
            with self.assertRaisesRegex(ValueError, '40-digit'):
                source_revision(path)

    def test_frame_phases_reject_old_and_duplicate_browser_reports(self):
        frames = Frames(started=10)
        for stamp in (10, 10.04, 10.10):
            frames.tk_frame(stamp)
        view = SimpleNamespace(ready=True)
        for stamp, count in ((9, 20), (10.2, 30), (10.2, 30), (11.2, 50)):
            view._diagnostics_at = stamp
            view.diagnostics = {'visible': True, 'frames': count}
            frames.browser(view, stamp)
        report = frames.report()
        self.assertEqual(report['tk_image_install_interval']['count'], 2)
        self.assertAlmostEqual(report['tk_image_install_interval']['max_ms'], 60)
        self.assertEqual(len(report['web_report_windows']), 1)
        self.assertAlmostEqual(report['web_mean_ms_per_render'], 50)
        self.assertIsNone(report['web_individual_render_intervals'])

    def test_proc_scope_and_missing_values(self):
        with tempfile.TemporaryDirectory() as temp:
            proc = Path(temp)
            self.assertEqual(proc_snapshot(proc), (None, {}))
            (proc / 'stat').write_text('cpu 10 2 7 20 5 1 1 4 99 99\n')
            entry = proc / '200'
            entry.mkdir()
            fields = ['0'] * 22
            fields[0] = 'S'
            for index, value in {1: 100, 11: 30, 12: 20, 19: 400, 21: 2}.items():
                fields[index] = str(value)
            (entry / 'stat').write_text('200 (process ) display) ' + ' '.join(fields))
            cpu, current = proc_snapshot(proc)
            self.assertEqual(cpu, (50, 25))
            self.assertEqual(current, {200: (100, 400, 50, 2)})
            current[201] = (200, 500, 5, 2)
            self.assertIsNone(process_usage(current, {}, 199, 1))
            before = {200: (100, 400, 40, 2), 201: (200, 499, 700, 2)}
            parent = process_usage(current, before, 200, 1)
            tree = process_usage(current, before, 200, 1, children=True)
            self.assertGreater(tree['rss_kib'], parent['rss_kib'])
            self.assertEqual(tree['cpu_percent'], parent['cpu_percent'])
            self.assertEqual(tree['cpu_processes_compared'], 1)

    def test_next_request_waits_for_rendered_error_and_enabled_button(self):
        app = SimpleNamespace(settings=SimpleNamespace(values={'visual_mode': '2d'}),
                              state=SimpleNamespace(character='usagi'), generation=0, thread=None,
                              chat_status='idle', chat_error='', chat_reply='', chat_prompt='',
                              memories={'usagi': Mock()})
        trial = object.__new__(Trial)
        trial.view = SimpleNamespace(app=app)
        trial.config = {'text_chat': {'timeout': 1}}
        trial.log = Mock()
        dialog = Mock(closed=False)
        widget = {'state': 'normal', 'text': '대화를 입력해 주세요.', 'notice': '대화'}
        dialog.send_button.cget.side_effect = lambda _: widget['state']
        dialog.output.get.side_effect = lambda *args: widget['text']
        dialog.notice.cget.side_effect = lambda _: widget['notice']
        dialog.input.insert.side_effect = lambda _at, prompt: setattr(app, 'chat_prompt', prompt)

        def invoke():
            self.assertEqual(widget['state'], 'normal')
            app.generation += 1
            app.chat_status = 'thinking'
            app.chat_error = ''
            widget.update(state='disabled', notice='응답을 기다리는 중')

        def pump(_seconds, ready):
            self.assertEqual(app.chat_status, 'thinking')
            self.assertFalse(ready())
            if app.generation == 1:
                app.chat_status, app.chat_error = 'error', 'Usagi format error'
                rendered = widget['text']
            else:
                app.chat_status, app.chat_reply = 'ready', '야하!'
                rendered = app.chat_prompt + '\n' + app.chat_reply
            self.assertFalse(ready(), 'a terminal worker state is not widget feedback')
            widget['state'] = 'normal'
            self.assertFalse(ready(), 'an enabled button alone does not reflect this request')
            widget.update(text=rendered, notice=app.chat_error or '대화')
            return ready()

        dialog.send_button.invoke.side_effect = invoke
        trial.pump = pump
        self.assertFalse(trial.send(dialog, '첫 요청'))
        first = trial.log.call_args.kwargs
        self.assertEqual(first['status'], 'error')
        self.assertEqual(first['error'], 'Usagi format error')
        self.assertIsNotNone(first['terminal_widget_s'])
        self.assertTrue(trial.send(dialog, '다음 요청'))
        self.assertEqual(dialog.send_button.invoke.call_count, 2)
        self.assertEqual(trial.log.call_args.kwargs['status'], 'ready')

    def test_cancelled_widget_requires_own_terminal_text(self):
        app = SimpleNamespace(chat_status='cancelled')
        dialog = Mock(closed=False)
        dialog.send_button.cget.return_value = 'normal'
        dialog.notice.cget.return_value = '응답을 기다리는 중'
        self.assertFalse(terminal_visible(app, dialog, '요청을 취소했습니다.'))
        dialog.notice.cget.return_value = '요청을 취소했습니다.'
        self.assertTrue(terminal_visible(app, dialog, '이전 대화'))
        dialog.send_button.cget.return_value = 'disabled'
        self.assertFalse(terminal_visible(app, dialog, '요청을 취소했습니다.'))

    def test_sustained_profile_rotates_all_three_characters_through_every_mode(self):
        trial = object.__new__(Trial)
        trial.characters = ('chiikawa', 'hachiware', 'usagi')
        trial.args = SimpleNamespace(profile='30m', modes=('2d', 'ascii', '3d'))
        trial.cycles = 0
        trial.open = Mock()
        trial.restart = Mock(side_effect=AssertionError("timed profiles must not restart Tk"))
        trial.log = Mock()
        observed = []

        def exercise(mode, character):
            if len(observed) == 9:
                raise ProfileEnded
            observed.append((mode, character))

        trial.exercise = exercise
        self.assertTrue(trial.run())
        self.assertEqual(trial.cycles, 3)
        trial.open.assert_called_once_with()
        trial.restart.assert_not_called()
        for mode in trial.args.modes:
            self.assertEqual({character for current, character in observed if current == mode}, set(trial.characters))

    def test_image_observer_keeps_neither_widget_nor_trial_alive(self):
        class Canvas:
            def itemconfigure(self, tag, **kwargs):
                return tag

        trial = object.__new__(Trial)
        trial.frames = Mock()
        canvas = Canvas()
        observe_canvas_images(canvas, 2, trial)
        installed = canvas.itemconfigure
        self.assertEqual(installed(2, image=object()), 2)
        installed(3, image=object())
        installed(2, state='hidden')
        trial.frames.tk_frame.assert_called_once()
        owner, widget = ref(trial), ref(canvas)
        del trial, canvas
        self.assertIsNone(owner())
        self.assertIsNone(widget())

    def test_restart_verifier_requires_new_pid_restored_state_and_empty_memory(self):
        state = {'pid': os.getpid() + 1, 'mode': 'ascii', 'character': 'usagi', 'memories_empty': True}
        settings = Path('/synthetic/settings.json')
        with patch('soak_local_dialogue.subprocess.run') as launch:
            launch.return_value = SimpleNamespace(returncode=0, stdout=json.dumps(state))
            self.assertTrue(verify_restart(settings, 'ascii', 'usagi', True)['passed'])
            self.assertEqual(launch.call_args.args[0][-2:], ['--_restart-probe', str(settings)])
            self.assertFalse(verify_restart(settings, '3d', 'usagi', True)['passed'])
            self.assertFalse(verify_restart(settings, 'ascii', 'usagi', False)['passed'])
            for change in ({'pid': os.getpid()}, {'memories_empty': False}):
                launch.return_value.stdout = json.dumps(state | change)
                self.assertFalse(verify_restart(settings, 'ascii', 'usagi', True)['passed'])
