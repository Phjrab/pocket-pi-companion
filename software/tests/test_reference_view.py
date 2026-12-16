import http.client
import http.server
import json
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from pocket_pi.reference_view import ReferenceView, STAGE_PATH
from pocket_pi.three_d import handler_for
from pocket_pi.themes import theme_routes


class ReferenceViewTests(unittest.TestCase):
    def test_routes_reuse_a5_asset_loader_and_local_bridge(self):
        for character in ('chiikawa', 'hachiware', 'usagi'):
            with self.subTest(character=character):
                view = ReferenceView(None, '/private/stage-original', lambda *_: None, character=character)
                route_map = {view.entry_route: ('text/html', b'<body></body>'),
                             STAGE_PATH + 'stage.js': ('text/javascript', b'wrapper'),
                             'unused.zip': ('application/zip', b'private'),
                             view.export_page: ('text/html', b'creator export')}
                loader = Mock(return_value=route_map)
                with patch.dict('sys.modules', {'pocket_pi.original_ascii': SimpleNamespace(reference_routes=loader)}):
                    routes = view._load_routes()
                loader.assert_called_once_with('/private/stage-original', character=character)
                bridge = STAGE_PATH + 'pocket-pi-bridge.js'
                runtime = STAGE_PATH + 'pocket-pi-reference-runtime.js'
                self.assertEqual(set(routes), {view.entry_route, STAGE_PATH + 'stage.js', view.export_page, bridge, runtime,
                                               *theme_routes(STAGE_PATH)})
                self.assertIn(f'data-pocket-pi-character="{character}"'.encode(), routes[view.entry_route][1])
                self.assertEqual(routes[view.export_page][1], b'creator export')
                self.assertIn(b'createReferenceBridge', routes[bridge][1])
                other = 'usagi' if character != 'usagi' else 'chiikawa'
                with self.assertRaisesRegex(ValueError, 'replace the current browser view'):
                    view._visual_snapshot({'character':other})
                self.assertEqual(view._visual_snapshot({'character':character})['character'], character)
                self.assertIsNone(view._resolve_route('GET', f'reference/{other}/index.html', 'export'))
        for character in ('speaki', 'kurimanju'):
            with self.assertRaisesRegex(ValueError, 'Unsupported original ASCII character'):
                ReferenceView(None, None, lambda *_: None, character=character)

    def test_local_token_state_status_and_stale_input(self):
        calls = []
        view = ReferenceView(SimpleNamespace(winfo_id=lambda: 10, focus_displayof=lambda: None, focus_set=Mock()), None,
                             lambda *args: calls.append((threading.get_ident(), args)))
        view._started = True
        view._deadline = time.monotonic() + 5
        view._window = 20
        view._x = Mock()
        snapshot = {'character': 'chiikawa', 'presentation': 'companion', 'mood': 'speak',
                    'active': True, 'animation': True, 'message': 'private', 'action': 'hop', 'action_id': 2}
        server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), handler_for(view, {view.export_page: ('text/html', b'reviewed original')}, 'fixture'))
        loop = threading.Thread(target=server.serve_forever, daemon=True)
        loop.start()
        origin = f'http://127.0.0.1:{server.server_port}'

        def request(method, path, data=None, origin_override=origin):
            conn = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=3)
            try:
                conn.request(method, path, body=json.dumps(data) if data is not None else None,
                             headers={'Origin': origin_override})
                response = conn.getresponse()
                return response.status, response.read(), response.getheader('Content-Security-Policy')
            finally:
                conn.close()

        try:
            view.poll(snapshot, 320, 240)
            self.assertEqual(request('GET', '/unrelated/state')[0], 404)
            self.assertEqual(request('GET', '/fixture/reference-manifest.json')[0], 404)
            self.assertEqual(request('GET', '/fixture/state')[0], 404)
            self.assertEqual(request('GET', '/fixture/' + view.export_page)[0], 404)
            self.assertEqual(request('GET', '/fixture/' + view.export_page + '?export=1')[0], 404)
            status, body, csp = request('GET', '/fixture/' + view.export_page + '?export')
            self.assertEqual((status, body), (200, b'reviewed original'))
            self.assertIn("frame-ancestors 'self'", csp)
            self.assertNotIn('connect-src', csp)
            status, wire, _ = request('GET', '/fixture/' + STAGE_PATH + 'state')
            self.assertEqual(status, 200)
            wire = json.loads(wire)
            self.assertEqual(wire['mood'], 'talk')
            self.assertEqual(wire['actionId'], 2)
            self.assertNotIn('message', wire)
            token = wire['inputEpoch']
            generation = wire['generation']
            payload = {'type': 'pointer_down', 'generation':generation, 'epoch': token, 'x': 319, 'y': 239}
            self.assertEqual(request('POST', '/fixture/' + STAGE_PATH + 'event', payload, 'https://example.invalid')[0], 403)
            self.assertEqual(request('POST', '/fixture/' + STAGE_PATH + 'event', {**payload, 'x': 320})[0], 400)
            self.assertEqual(request('POST', '/fixture/' + STAGE_PATH + 'status',
                                     {'status':'ready','generation':'old'})[0], 409)
            self.assertFalse(view._web_ready)
            self.assertEqual(request('POST', '/fixture/' + STAGE_PATH + 'status',
                                     {'status':'error','generation':'old'})[0], 409)
            self.assertIsNone(view.error)
            self.assertEqual(request('POST', '/fixture/' + STAGE_PATH + 'status',
                                     {'status':'ready','generation':generation})[0], 200)
            self.assertEqual(request('POST', '/fixture/' + STAGE_PATH + 'event',
                                     {**payload,'generation':'old'})[0], 409)
            self.assertEqual(request('POST', '/fixture/' + STAGE_PATH + 'event', payload)[0], 200)
            self.assertFalse(calls)
            view.poll(snapshot, 320, 240)
            self.assertEqual(calls, [(threading.get_ident(), ('pointer_down', (319, 239)))])
            data = {'character':'chiikawa','presentation':'companion','mood':'talk','frames':20,
                    'animationTime':1,'animation':True,'visible':True,'renderSize':[1080,1920],
                    'frameTiming':{'count':19,'p50Ms':20,'p95Ms':32,'maxMs':50}}
            self.assertEqual(request('POST', '/fixture/' + STAGE_PATH + 'status', {'status':'ready','generation':generation,'diagnostics':data})[0], 200)
            self.assertEqual(view.diagnostics, data)
            public = view.diagnostics
            public['frameTiming']['count'] = 0
            self.assertEqual(view.diagnostics, data)
            self.assertEqual(request('POST', '/fixture/' + STAGE_PATH + 'event', {'type':'cancel','generation':generation,'epoch':token})[0], 200)
            view.poll({**snapshot, 'active':False}, 320, 240)
            view._x.hide.assert_called_once()
            view.parent.focus_set.assert_called_once()
            self.assertIsNone(view.diagnostics)
            self.assertEqual(request('POST', '/fixture/' + STAGE_PATH + 'event', payload)[0], 409)
            view.poll({**snapshot, 'presentation':'demo'}, 320, 240)
            self.assertEqual(request('POST', '/fixture/' + STAGE_PATH + 'event', payload)[0], 409)
            self.assertEqual(len(calls), 1)
            self.assertEqual(request('POST', '/fixture/' + STAGE_PATH + 'status', {'status':'ready','generation':generation,'diagnostics':data})[0], 200)
            self.assertIsNone(view.diagnostics)
        finally:
            view.close()
            server.shutdown(); server.server_close(); loop.join()

    def test_same_view_launches_once_and_close_cannot_reopen(self):
        view = ReferenceView(None, None, lambda *_: None)
        with patch('pocket_pi.three_d.threading.Thread') as launch:
            view.start()
            view.start()
            launch.assert_called_once()
            view.close()
            launch.reset_mock()
            view.start()
            launch.assert_not_called()

    def test_shutdown_waits_for_both_owned_workers(self):
        view = ReferenceView(None, None, lambda *_: None)
        view._started = True
        view.close()
        self.assertTrue(view._cleanup_done.wait(2))
        self.assertFalse(view.shutdown_complete)
        view._launch_done.set()
        self.assertTrue(view.shutdown_complete)

    def test_initial_embed_is_hidden_until_ready(self):
        view = ReferenceView(SimpleNamespace(winfo_id=lambda: 10, focus_displayof=lambda: None, focus_set=Mock()), None, lambda *_: None)
        view._started = True
        view._deadline = time.monotonic() + 5
        view._process = SimpleNamespace(pid=15, poll=lambda: None)
        x = view._x = Mock()
        x.find.return_value = 20
        snap = {'character':'chiikawa','active':True,'animation':True}
        view.poll(snap, 800, 500)
        x.embed.assert_called_once_with(20, 10)
        x.hide.assert_called_once_with(20)
        x.show.assert_not_called()
        view._web_ready = True
        view.poll(snap, 800, 500)
        x.show.assert_called_once_with(20, 800, 500)
        self.assertTrue(view.ready)
        view._process = None
        view.close()
