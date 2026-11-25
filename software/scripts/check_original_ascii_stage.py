#!/usr/bin/env python3
"""Compare the original Chiikawa export and the presentation adapter in one Chromium tab."""
import argparse
import base64
from contextlib import closing, contextmanager
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
from statistics import median
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import urlsplit
from urllib.request import urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pocket_pi.original_ascii import HTML_SHA256, ZIP_SHA256, reference_routes

SOURCE = 'reference/chiikawa/index.html'
STAGE = 'reference-stage/index.html'
FRAMES = {
    'initial': 0, 'forming': 30, 'front': 72, 'blink': 93, 'side': 160,
    'back': 174, 'hop': 235, 'landing': 245, 'arms': 351, 'expression': 380,
}

COMPARE = r"""
async (label, frame) => {
  const api = window.pocketReferenceStage;
  const stage = document.getElementById('reference-art');
  const frameElement = document.getElementById('qa-original');
  const original = frameElement.contentWindow;
  const source = frameElement.contentDocument.getElementById('stage');
  const sourceContext = source.getContext('2d');
  const expected = document.createElement('canvas');
  expected.width = 1080; expected.height = 1152;
  const ctx = expected.getContext('2d', {alpha:false});

  // Independent observation point: the FIRST text paint on the final
  // creator canvas starts its HUD. The adapter disables that HUD in a
  // separate iframe, while this independent original keeps its functions.
  const rawBegan = performance.now();
  original.frame(frame);
  const originalMs = performance.now() - rawBegan;
  const text = sourceContext.fillText;
  let hudStarted = false;
  sourceContext.fillText = function (...args) {
    if (!hudStarted) {
      hudStarted = true;
      ctx.drawImage(source, 0, 80, 1080, 1152, 0, 0, 1080, 1152);
    }
    return text.apply(this, args);
  };
  try { original.frame(frame); } finally { delete sourceContext.fillText; }
  if (!hudStarted) throw Error('Original HUD boundary not observed');
  const metrics = api.renderFrame(frame);
  const copied = stage.getContext('2d').getImageData(0, 0, 1080, 1152).data;
  const baseline = ctx.getImageData(0, 0, 1080, 1152).data;
  const posted = sourceContext.getImageData(0, 112, 1080, 1120).data;
  let mismatch = 0, unoccludedMismatch = 0;
  for (let i = 0; i < baseline.length; i += 4) {
    if (baseline[i] !== copied[i] || baseline[i+1] !== copied[i+1] ||
        baseline[i+2] !== copied[i+2] || baseline[i+3] !== copied[i+3]) mismatch++;
  }
  const offset = 32 * 1080 * 4;
  for (let i = 0; i < posted.length; i += 4) {
    if (posted[i] !== copied[i+offset] || posted[i+1] !== copied[i+offset+1] ||
        posted[i+2] !== copied[i+offset+2]) unoccludedMismatch++;
  }
  return { label, frame, mismatch, unoccludedMismatch, metrics, originalMs,
           originalBindings: Object.fromEntries(['paintHud', 'paintPanel'].map(name => [
             name, Object.getOwnPropertyDescriptor(original, name).writable
           ])),
           expected: expected.toDataURL('image/png'), actual: stage.toDataURL('image/png') };
}
"""


@contextmanager
def server_for(routes):
    token = secrets.token_hex(16)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_GET(self):
            request = urlsplit(self.path)
            prefix = '/' + token + '/'
            if self.headers.get('Host') != f'127.0.0.1:{self.server.server_port}' or not request.path.startswith(prefix):
                return self.send_error(404)
            route = request.path[len(prefix):]
            if route not in routes or request.query not in (('', 'export') if route == SOURCE else ('',)):
                return self.send_error(404)
            mime, data = routes[route]
            self.send_response(200)
            self.send_header('Content-Type', mime)
            self.send_header('Content-Length', str(len(data)))
            self.send_header('X-Content-Type-Options', 'nosniff')
            csp = ("default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'unsafe-inline'; "
                   "frame-src 'self'; frame-ancestors 'self'; base-uri 'none'")
            self.send_header('Content-Security-Policy', csp)
            self.end_headers()
            self.wfile.write(data)

    with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            yield f'http://127.0.0.1:{server.server_port}/{token}/'
        finally:
            server.shutdown()
            thread.join()


@contextmanager
def browser(chromium, root, url, stderr, viewport):
    import websocket  # QA dependency only.

    process = subprocess.Popen([
        str(chromium), '--headless', '--disable-background-networking', '--no-first-run',
        '--no-default-browser-check', '--remote-debugging-port=0', f'--user-data-dir={root}',
        f'--window-size={viewport[0]},{viewport[1]}', url,
    ], stdout=subprocess.DEVNULL, stderr=stderr)
    try:
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise RuntimeError('QA Chromium exited during startup')
            try:
                port = (root / 'DevToolsActivePort').read_text().splitlines()[0]
                with urlopen(f'http://127.0.0.1:{int(port)}/json/list', timeout=1) as response:
                    tab = next(t for t in json.load(response) if t['url'] == url)
                break
            except (OSError, IndexError, ValueError, StopIteration):
                time.sleep(.1)
        else:
            raise TimeoutError('No owned Chromium QA tab')
        with closing(websocket.create_connection(tab['webSocketDebuggerUrl'], suppress_origin=True, timeout=35)) as socket:
            request = 0

            def evaluate(expression):
                nonlocal request
                request += 1
                socket.send(json.dumps({'id': request, 'method': 'Runtime.evaluate',
                                        'params': {'expression': expression, 'awaitPromise': True,
                                                   'returnByValue': True}}))
                while True:
                    message = json.loads(socket.recv())
                    if message.get('id') == request:
                        break
                value = message.get('result', {})
                if 'error' in message or 'exceptionDetails' in value:
                    raise RuntimeError(json.dumps(value.get('exceptionDetails', message.get('error'))))
                return value['result']['value']

            yield evaluate
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)


def wait_for_stage(js):
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        try:
            ready = js('window.pocketReferenceStage ? window.pocketReferenceStage.ready : null')
        except RuntimeError as error:
            if 'Execution context was destroyed' not in str(error):
                raise
        else:
            if ready is not None:
                return ready
        time.sleep(.05)
    raise TimeoutError('Stage script did not publish its startup state')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('root', 'chromium', 'output'):
        parser.add_argument('--'+name, type=Path, required=True)
    parser.add_argument('--size', type=int, nargs=2, default=[960, 720])
    args = parser.parse_args(argv)
    routes = reference_routes(args.root)
    args.output.mkdir(mode=0o700, parents=True, exist_ok=False)
    result = {'zip_sha256': ZIP_SHA256, 'source_html_sha256': HTML_SHA256, 'frames': []}
    with server_for(routes) as base, tempfile.TemporaryDirectory(prefix='original-ascii-chrome-') as profile, \
            (args.output / 'chromium.log').open('w') as log, \
            browser(args.chromium.resolve(strict=True), Path(profile), base + STAGE, log, args.size) as js:
        result['startup'] = wait_for_stage(js)
        result['browser'] = js('''({
            userAgent: navigator.userAgent, dpr: devicePixelRatio,
            viewport: [innerWidth, innerHeight],
            bounds: document.querySelector("canvas").getBoundingClientRect().toJSON(),
            fonts: document.fonts.status, fit: getComputedStyle(document.querySelector("canvas")).objectFit
        })''')
        js('''new Promise((resolve, reject) => {
            const frame = document.createElement("iframe"); frame.id = "qa-original";
            const timer = setTimeout(() => reject(Error("Independent original load timeout")), 15000);
            frame.onload = async () => {
                clearTimeout(timer);
                await frame.contentDocument.fonts.ready;
                if (typeof frame.contentWindow.frame !== "function") reject(Error("Original export API missing"));
                else resolve(true);
            };
            frame.src = "../reference/chiikawa/index.html?export";
            document.body.appendChild(frame);
        })''')
        for label, index in FRAMES.items():
            row = js(f'({COMPARE})({json.dumps(label)},{index})')
            for name in ('actual', 'expected'):
                key = row.pop(name)
                data = base64.b64decode(key.split(',', 1)[1], validate=True)
                file = f'{label}-{name}.png'
                (args.output / file).write_bytes(data)
                row[name] = {'file': file, 'sha256': hashlib.sha256(data).hexdigest()}
            result['frames'].append(row)
        result['playback'] = js('''new Promise(resolve => {
            const api = window.pocketReferenceStage;
            api.renderFrame(0);
            const before = api.diagnostics();
            const started = performance.now();
            api.setPlaying(true);
            setTimeout(() => {
                api.setPlaying(false);
                const after = api.diagnostics();
                const elapsedMs = performance.now() - started;
                const frames = after.frames - before.frames;
                resolve({elapsedMs, frames, fps: frames * 1000 / elapsedMs,
                         skipped: after.skippedFrames - before.skippedFrames, last: after});
            }, 2500);
        })''')
    frames = result['frames']
    result['unmodified_source_median_ms'] = median(row['originalMs'] for row in frames)
    result['adapter_render_median_ms'] = median(row['metrics']['sourceMs'] for row in frames)
    result['adapter_copy_median_ms'] = median(row['metrics']['copyMs'] for row in frames)
    result['passed'] = (all(row['mismatch'] == row['unoccludedMismatch'] == 0 for row in frames)
                        and result['playback']['frames'] > 1 and result['playback']['last']['error'] is None)
    (args.output / 'result.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps({'passed': result['passed'], 'comparisons': len(frames),
                      'playback_fps': result['playback']['fps'], 'result': str(args.output / 'result.json')}))
    return int(not result['passed'])


if __name__ == '__main__':
    raise SystemExit(main())
