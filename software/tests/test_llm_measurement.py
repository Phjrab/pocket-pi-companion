"""Check product benchmark selection and the real loopback deadline."""
from contextlib import redirect_stdout
import importlib.util
import io
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

spec = importlib.util.spec_from_file_location('llm_measurement', Path(__file__).resolve().parents[1]/'scripts/measure_local_llm.py')
measurement = importlib.util.module_from_spec(spec)
spec.loader.exec_module(measurement)


class BenchmarkRosterTests(unittest.TestCase):
    def test_override_supplies_prompts_without_extending_the_roster(self):
        names = ('chiikawa', 'hachiware', 'usagi')
        expected = {name: f'Fixture for {name}' for name in names}
        source = {name: {'system_prompt': prompt} for name, prompt in expected.items()}
        source['retired_fixture'] = {'system_prompt': 'Should never be sent'}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'personas.json'
            path.write_text(json.dumps(source), encoding='utf-8')
            self.assertEqual(list(measurement.benchmark_prompts(path).items()), list(expected.items()))
            del source['usagi']
            path.write_text(json.dumps(source), encoding='utf-8')
            with self.assertRaises(KeyError):
                measurement.benchmark_prompts(path)


def stream_lines(text, reason):
    events = [
        {'choices': [{'delta': {'content': text}, 'finish_reason': None}]},
        {'choices': [{'delta': {}, 'finish_reason': reason}]},
        {'choices': [], 'usage': {'completion_tokens': 96}, 'timings': {'predicted_per_second': 5.2}},
    ]
    return [f'data: {json.dumps(event)}\n'.encode() for event in events] + [b'data: [DONE]\n']


class StreamCompletionTests(unittest.TestCase):
    def test_done_is_transport_completion_even_without_a_finished_answer(self):
        for reason, text, expected in (
            ('stop', '정상 답변', 'complete'),
            ('length', '잘린 답변', 'truncated'),
            (None, '종료 이유 없음', 'incomplete'),
            ('content_filter', '완료 확인 불가', 'incomplete'),
            ('stop', '   ', 'incomplete'),
        ):
            with self.subTest(reason=reason, text=text), patch.object(measurement.http.client, 'HTTPConnection') as http:
                response = Mock(status=200)
                response.readline.side_effect = stream_lines(text, reason)
                http.return_value.getresponse.return_value = response
                record = measurement.stream_request(1234, {})
                self.assertTrue(record['stream_completed'])
                self.assertEqual(record['answer_status'], expected)
                self.assertEqual(record['finish_reason'], reason)
                self.assertEqual(record['reply'], text)
                self.assertIsNotNone(record['first_text_seconds'])
                self.assertGreaterEqual(record['elapsed_seconds'], record['first_text_seconds'])
                self.assertEqual(record['usage'], {'completion_tokens': 96})
                self.assertEqual(record['timings'], {'predicted_per_second': 5.2})

    def test_mixed_run_retains_all_three_records_and_reports_incomplete(self):
        recordings = iter([('잘린 답변', 'length'), ('정상 답변', 'stop'), ('야하! (뜻)', 'stop')])

        def connection(*args, **kwargs):
            client, response = Mock(), Mock(status=200)
            response.read.return_value = b'ok'
            client.getresponse.return_value = response

            def request(method, path, *args):
                if method == 'POST':
                    response.readline.side_effect = stream_lines(*next(recordings))

            client.request.side_effect = request
            return client

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            server, model = root / 'server', root / 'model'
            server.touch()
            model.write_bytes(b'fixture')
            personas = measurement.SOFTWARE / 'pocket_pi/config/personas.json'
            output = root / 'results'
            argv = ['measure_local_llm.py', '--server', str(server), '--model', str(model),
                    '--personas', str(personas), '--output', str(output), '--port', '0']
            process = Mock(pid=1234)
            process.poll.return_value = None

            def stop(*args, **kwargs):
                process.poll.return_value = 0

            process.wait.side_effect = stop
            stdout = io.StringIO()
            with patch.object(sys, 'argv', argv), patch.object(measurement, 'machine_sample', return_value={'temperature_c': 40}), \
                    patch.object(measurement.subprocess, 'Popen', return_value=process), \
                    patch.object(measurement.http.client, 'HTTPConnection', side_effect=connection), redirect_stdout(stdout):
                exit_code = measurement.main()
            self.assertNotEqual(exit_code, 0)
            report = json.loads((output / 'result.json').read_text(encoding='utf-8'))
            console = json.loads(stdout.getvalue())
            for data in (report, console):
                self.assertEqual(data['measurement_status'], 'completed')
                self.assertEqual(data['status'], 'incomplete')
                self.assertEqual(data['answer_counts'], {'complete': 2, 'truncated': 1, 'incomplete': 0})
            self.assertEqual([r['character'] for r in report['requests']], ['chiikawa', 'hachiware', 'usagi'])
            self.assertEqual([r['answer_status'] for r in report['requests']], ['truncated', 'complete', 'complete'])
            self.assertTrue(all(r['stream_completed'] and r['timings'] for r in report['requests']))


class DeadlineTests(unittest.TestCase):
    def test_partial_line_trickle_is_bounded(self):
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                self.rfile.read(int(self.headers['Content-Length']))
                self.send_response(200)
                self.send_header('Content-Type', 'text/event-stream')
                self.end_headers()
                try:
                    for _ in range(100):
                        self.wfile.write(b'x')
                        self.wfile.flush()
                        time.sleep(.02)
                except OSError:
                    pass

        server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        worker = threading.Thread(target=lambda: server.serve_forever(poll_interval=.02), daemon=True)
        worker.start()
        try:
            start = time.monotonic()
            with self.assertRaises((TimeoutError, RuntimeError, OSError)):
                measurement.stream_request(server.server_port, {}, deadline_seconds=.15)
            self.assertLess(time.monotonic()-start, .8)
        finally:
            server.shutdown()
            server.server_close()
            worker.join(timeout=1)
