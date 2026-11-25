"""Check product benchmark selection and the real loopback deadline."""
import importlib.util
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest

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
