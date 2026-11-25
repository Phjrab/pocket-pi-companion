"""Measurement contract tests without Tk, a loaded model or GPIO."""
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from soak_local_dialogue import Frames, proc_snapshot, process_usage, source_revision


class SoakMeasurementsTests(unittest.TestCase):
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
