"""Local server boundary checks; no Pi, browser, app or vendor code execution."""
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path

from serve_benchmark import CHARACTERS, VENDOR, handler_for, make_payloads


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / 'viewer/vendor').mkdir(parents=True)
        for name in CHARACTERS:
            (self.root / f'{name}.glb').write_bytes(b'private fixture')
        for name in VENDOR:
            (self.root / 'viewer/vendor' / name).write_text('// fixture')
        (self.root / 'secret.key').write_text('must never be served')

    def test_exact_routes_and_snapshot(self):
        payloads = make_payloads(self.root)
        self.assertEqual(len(payloads), 9)
        self.assertNotIn('/secret.key', payloads)
        (self.root / 'chiikawa.glb').write_bytes(b'changed after startup')
        self.assertEqual(payloads['/models/chiikawa.glb'][1], b'private fixture')

    def test_symlink_escape_rejected(self):
        (self.root / 'chiikawa.glb').unlink()
        (self.root / 'chiikawa.glb').symlink_to(Path(__file__).resolve())
        with self.assertRaises(ValueError):
            make_payloads(self.root)

    def test_http_boundary(self):
        server = ThreadingHTTPServer(('127.0.0.1', 0), handler_for(make_payloads(self.root)))
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            def request(path, headers=None):
                conn = HTTPConnection('127.0.0.1', server.server_port, timeout=3)
                try:
                    conn.request('GET', path, headers=headers or {})
                    response = conn.getresponse()
                    return response.status, response.read()
                finally:
                    conn.close()
            for path in ('/', '/benchmark.js', '/manifest.json', '/models/hachiware.glb', '/vendor/GLTFLoader.js'):
                self.assertEqual(request(path)[0], 200, path)
            for path in ('/secret.key', '/../secret.key', '/%2e%2e/secret.key', '/viewer/', '/models/hachiware.glb?x=1', '/models/speaki.glb', '/models/kurimanju.glb'):
                self.assertEqual(request(path)[0], 404, path)
            self.assertEqual(request('/', {'Host': 'evil.example'})[0], 403)
            self.assertEqual(request('/', {'Origin': 'https://evil.example'})[0], 403)
        finally:
            server.shutdown(); server.server_close(); worker.join(3)


if __name__ == '__main__':
    unittest.main()
