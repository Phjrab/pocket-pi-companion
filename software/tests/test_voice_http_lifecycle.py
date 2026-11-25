"""Real loopback HTTP fixtures, not actual models or Raspberry Pi timings."""
from concurrent.futures import CancelledError
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import http.client
import threading
import time
import unittest
from unittest.mock import Mock

from pocket_pi.voice import CancelToken, LocalLLM, VoiceError, VoicePipeline, VoiceWorker


@contextmanager
def server_fixture(mode):
    entered, stop = threading.Event(), threading.Event()
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass
        def do_POST(self):
            self.rfile.read(int(self.headers['Content-Length']))
            entered.set()
            try:
                if mode == 'headers':
                    stop.wait(3)
                    return
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                body = json.dumps({'choices': [{'finish_reason': 'stop', 'message': {'content': '안녕!'}}]}).encode()
                if mode == 'chunked':
                    self.send_header('Transfer-Encoding', 'chunked')
                elif mode != 'close':
                    self.send_header('Content-Length', str(len(body)))
                self.send_header('Connection', 'close')
                self.end_headers()
                if mode == 'chunked':
                    self.wfile.write(b'10\r\n{'); self.wfile.flush()
                    stop.wait(3)
                elif mode in ('body', 'close'):
                    self.wfile.write(body[:1]); self.wfile.flush()
                    stop.wait(3)
                elif mode == 'trickle':
                    for byte in body:
                        if stop.wait(.03):
                            break
                        self.wfile.write(bytes([byte])); self.wfile.flush()
                else:
                    self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=lambda: server.serve_forever(poll_interval=.01))
    thread.start()
    try:
        yield f'http://127.0.0.1:{server.server_port}/v1/chat/completions', entered
    finally:
        stop.set()
        server.shutdown(); server.server_close(); thread.join(2)


class HTTPVoiceLifecycleTests(unittest.TestCase):
    def test_cancel_interrupts_headers_and_all_body_framings(self):
        for mode in ('headers', 'body', 'close', 'chunked'):
            with self.subTest(mode=mode), server_fixture(mode) as (endpoint, entered):
                connections = []
                class TrackingConnection(http.client.HTTPConnection):
                    def getresponse(self):
                        response = super().getresponse()
                        self.saved_response = response
                        return response
                def factory(*args, **kwargs):
                    connection = TrackingConnection(*args, **kwargs)
                    connections.append(connection)
                    return connection
                token = CancelToken()
                def cancel_after_request():
                    if entered.wait(2):
                        time.sleep(.08)
                        token.cancel()
                timer = threading.Thread(target=cancel_after_request)
                timer.start()
                start = time.monotonic()
                try:
                    with self.assertRaises(CancelledError):
                        LocalLLM(endpoint, timeout=90, connection_factory=factory).reply('안녕', token)
                    self.assertLess(time.monotonic() - start, 1)
                finally:
                    token.cancel(); timer.join(2)
                self.assertIsNone(connections[0].sock)
                if mode != 'headers':
                    self.assertTrue(hasattr(connections[0], 'saved_response'))
                    self.assertTrue(connections[0].saved_response.isclosed())
                self.assertFalse(any(t.name == 'local-llm-deadline' for t in threading.enumerate()))

    def test_wall_clock_deadline_stops_trickle_and_header_stall(self):
        for mode in ('headers', 'trickle'):
            with self.subTest(mode=mode), server_fixture(mode) as (endpoint, _):
                start = time.monotonic()
                with self.assertRaisesRegex(VoiceError, 'deadline'):
                    LocalLLM(endpoint, timeout=.18).reply('안녕', CancelToken())
                self.assertLess(time.monotonic() - start, 1)

    def test_cancelled_token_makes_no_connection(self):
        factory = Mock()
        token = CancelToken(); token.cancel()
        with self.assertRaises(CancelledError):
            LocalLLM(connection_factory=factory).reply('hello', token)
        factory.assert_not_called()

    def test_connection_failure_is_sanitized_and_closed(self):
        connection = Mock()
        connection.connect.side_effect = ConnectionRefusedError('sensitive backend details')
        with self.assertRaisesRegex(VoiceError, '^Local LLM connection failed$'):
            LocalLLM(connection_factory=Mock(return_value=connection)).reply('hello', CancelToken())
        connection.close.assert_called_once()
        connection.request.assert_not_called()

    def test_worker_close_interrupts_http_without_starting_tts(self):
        with server_fixture('headers') as (endpoint, entered):
            asr, tts = Mock(), Mock()
            asr.transcribe.return_value = 'hello'
            worker = VoiceWorker(VoicePipeline(asr, LocalLLM(endpoint, timeout=5), tts))
            result = worker.submit('unused.wav', 'unused-reply.wav')
            try:
                self.assertTrue(entered.wait(2))
                worker.close(timeout=1)
                with self.assertRaises(CancelledError):
                    result.result()
                tts.synthesize.assert_not_called()
            finally:
                worker.close(timeout=2)

    def test_normal_request_after_timeout_and_no_thread_leak(self):
        with server_fixture('headers') as (endpoint, _):
            with self.assertRaises(VoiceError):
                LocalLLM(endpoint, timeout=.08).reply('hello', CancelToken())
        with server_fixture('normal') as (endpoint, _):
            llm = LocalLLM(endpoint)
            for _ in range(3):
                self.assertEqual(llm.reply('hello', CancelToken()), '안녕!')
        self.assertFalse(any(t.name == 'local-llm-deadline' for t in threading.enumerate()))
