#!/usr/bin/env python3
"""Run real Chromium against the assembled app with synthetic local providers."""

import argparse
from datetime import datetime
import json
from pathlib import Path
import subprocess
import sys
from threading import Thread
from unittest.mock import patch

from flask import request
from werkzeug.serving import WSGIRequestHandler, make_server


SOFTWARE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(SOFTWARE), str(SOFTWARE / 'tests')]

from web_integration_fixture import Fixture, LOCAL_REPLY  # noqa: E402
from pocket_pi.web import state as web_state  # noqa: E402


class QuietHandler(WSGIRequestHandler):
    def log_request(self, *args, **kwargs):
        pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True, help='Directory for screenshots and JSON')
    parser.add_argument('--originals-root', type=Path, help='Local verified original exports')
    parser.add_argument('--candidate-url', help='Loopback URL of an existing candidate with verified originals')
    parser.add_argument('--candidate-tools', action='store_true', help='Open Study and keypad on the unified desk')
    parser.add_argument('--channel', default='chrome', help='Playwright channel, or chromium for its bundled build')
    args = parser.parse_args()
    if args.candidate_tools and not args.candidate_url:
        parser.error('--candidate-tools requires --candidate-url')
    if args.candidate_url and args.originals_root:
        parser.error('--originals-root is applied only to the disposable app')
    args.output.mkdir(parents=True, exist_ok=True)
    options = {'channel': args.channel, 'output': str(args.output.resolve())}
    if args.candidate_url:
        run_browser({**options, 'origin': args.candidate_url.rstrip('/'), 'withOriginals': True,
                     'layoutOnly': True, 'candidateTools': args.candidate_tools})
        print(f'Browser acceptance report: {args.output / "browser-result.json"}')
        return
    original_root = str(args.originals_root.resolve(strict=True)) if args.originals_root else None
    with Fixture(DEVICE_MODE='fake', ORIGINALS_ROOT=original_root) as fixture:
        fixture.delay_question = '합성 브라우저 접기 검사입니다. 산책하자.'
        clock_hour = None

        @fixture.app.post('/__m6/clock')
        def set_clock_hour():
            nonlocal clock_hour
            hour = request.json.get('hour')
            if type(hour) is not int or not 0 <= hour < 24:
                return {'error': 'invalid synthetic hour'}, 400
            clock_hour = hour
            return {'hour': clock_hour}

        def fixture_time():
            now = datetime.now()
            return now if clock_hour is None else now.replace(hour=clock_hour)

        server = make_server('127.0.0.1', 0, fixture.app, threaded=True, request_handler=QuietHandler)
        thread = Thread(target=server.serve_forever, name='m6-browser-server', daemon=True)
        thread.start()
        report = args.output / 'browser-result.json'
        try:
            with patch.object(web_state, 'datetime') as local_clock:
                local_clock.now.side_effect = fixture_time
                run_browser({**options, 'origin': f'http://127.0.0.1:{server.server_port}',
                             'withOriginals': bool(original_root), 'delayedPrompt': fixture.delay_question,
                             'localReply': LOCAL_REPLY})
        finally:
            server.shutdown()
            thread.join(5)
            server.server_close()
            data = json.loads(report.read_text(encoding='utf-8')) if report.exists() else {}
            transport = [{key: call[key] for key in ('destination', 'method', 'path', 'study_key')}
                         for call in fixture.external.calls]
            provider_checks_passed = (len(transport) == 2 and all(call['study_key'] for call in transport)
                                      and not fixture.blocked_connections and len(fixture.local_calls) == 1
                                      and len(fixture.ocr_calls) == 1)
            data.update(studyTransportCalls=transport, localProviderCalls=len(fixture.local_calls),
                        blockedPythonNetwork=fixture.blocked_connections, cameraEvents=fixture.camera.events,
                        ocrCalls=len(fixture.ocr_calls), providerChecksPassed=provider_checks_passed,
                        passed=bool(data.get('passed')) and provider_checks_passed)
            report.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        if not provider_checks_passed:
            raise AssertionError('Unexpected Study, local provider, OCR, or network counts')
        print(f'Browser acceptance report: {report}')


def run_browser(options):
    script = SOFTWARE / 'tests' / 'web_integration_browser.cjs'
    report = Path(options['output']) / 'browser-result.json'
    report.write_text(json.dumps({'passed': False, 'failure': 'Browser run did not finish'}) + '\n',
                      encoding='utf-8')
    subprocess.run(['node', str(script), json.dumps(options)], check=True, timeout=360)


if __name__ == '__main__':
    main()
