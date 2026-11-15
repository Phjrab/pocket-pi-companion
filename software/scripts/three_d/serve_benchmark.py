#!/usr/bin/env python3
"""Serve an independent local benchmark with an explicit, private GLB/vendor root.

No app, dialogue, GPIO or external network integration. Assets are never copied.
"""
import argparse
import hashlib
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

CHARACTERS = ('chiikawa', 'usagi', 'speaki', 'hachiware', 'kurimanju')
VENDOR = ('three.module.js', 'GLTFLoader.js', 'BufferGeometryUtils.js')


def make_payloads(root):
    root = root.resolve(strict=True)
    here = Path(__file__).resolve().parent
    payloads = {}
    hashes = {}
    def add(url, path, content_type, boundary):
        resolved = path.resolve(strict=True)
        if not resolved.is_relative_to(boundary) or not resolved.is_file():
            raise ValueError(f'asset escapes allowed directory: {url}')
        if resolved.stat().st_size > 64 * 1024 * 1024:
            raise ValueError(f'asset exceeds 64 MiB: {url}')
        data = resolved.read_bytes()
        payloads[url] = (content_type, data)
        return hashlib.sha256(data).hexdigest()
    add('/', here / 'benchmark.html', 'text/html; charset=utf-8', here)
    add('/benchmark.js', here / 'benchmark.js', 'text/javascript; charset=utf-8', here)
    for name in CHARACTERS:
        hashes[name] = add(f'/models/{name}.glb', root / f'{name}.glb', 'model/gltf-binary', root)
    for name in VENDOR:
        add(f'/vendor/{name}', root / 'viewer' / 'vendor' / name, 'text/javascript; charset=utf-8', root)
    payloads['/manifest.json'] = ('application/json', json.dumps({
        'schemaVersion': 1, 'label': 'Independent local benchmark; not an integrated app mode',
        'assetSha256': hashes,
        'viewerSha256': hashlib.sha256(payloads['/benchmark.js'][1]).hexdigest(),
        'vendorSha256': {name: hashlib.sha256(payloads[f'/vendor/{name}'][1]).hexdigest() for name in VENDOR},
    }).encode())
    return payloads


def handler_for(payloads):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            allowed_hosts = {f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}'}
            if self.headers.get('Host') not in allowed_hosts:
                self.send_error(403)
                return
            if self.headers.get('Origin') not in (None, *(f'http://{h}' for h in allowed_hosts)):
                self.send_error(403)
                return
            # Exact URL allowlist: never translates a request into a filesystem path.
            url = urlsplit(self.path)
            entry = payloads.get(url.path) if not url.query and not url.fragment else None
            if entry is None:
                self.send_error(404)
                return
            kind, data = entry
            self.send_response(200)
            self.send_header('Content-Type', kind)
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Cross-Origin-Resource-Policy', 'same-origin')
            self.send_header('Content-Security-Policy',
                             "default-src 'none'; script-src 'self' 'unsafe-inline'; "
                             "style-src 'unsafe-inline'; connect-src 'self'; "
                             "img-src 'self' data: blob:; base-uri 'none'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(data)
    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--asset-root', required=True, type=Path,
                        help='Reviewed extracted root containing five GLBs and viewer/vendor')
    parser.add_argument('--port', type=int, default=8765)
    args = parser.parse_args()
    try:
        payloads = make_payloads(args.asset_root)
        server = ThreadingHTTPServer(('127.0.0.1', args.port), handler_for(payloads))
    except (OSError, ValueError) as exc:
        parser.exit(1, f'Cannot start benchmark: {exc}\n')
    print(f'Independent benchmark: http://127.0.0.1:{server.server_port}/', flush=True)
    print('Exact allowlist only; Ctrl+C stops. No dialogue API.', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
