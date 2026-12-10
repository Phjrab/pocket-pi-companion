import gc
import http.client
import http.server
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch, Mock
from weakref import ref

from pocket_pi.themes import theme_routes
from pocket_pi.three_d import ThreeDView, assets, handler_for, CHARACTERS, VENDOR, X11, visual_snapshot


class ThreeDTests(unittest.TestCase):
    def make_root(self, path):
        (path/'viewer/vendor').mkdir(parents=True)
        for name in CHARACTERS: (path/(name+'.glb')).write_bytes(b'model')
        for name in VENDOR: (path/'viewer/vendor'/name).write_bytes(b'vendor')

    def test_visual_snapshot_distinguishes_explicit_actions_from_emotion(self):
        for character in CHARACTERS:
            base = dict(character=character, mood='idle', animation=True, active=True)
            for mood, expected in (('idle', 'Idle'), ('touch', 'Idle'), ('pet', 'Idle'),
                                   ('listen', 'Listen'), ('think', 'Idle'), ('speak', 'Talk'),
                                   ('talk', 'Talk'), ('sleep', 'Sleep'), ('error', 'Idle')):
                for emotion in ('happy', 'surprised', 'wave', 'hop'):
                    with self.subTest(character=character, mood=mood, emotion=emotion):
                        result = visual_snapshot(dict(base, mood=mood, emotion=emotion,
                                                     message='private'))
                        self.assertEqual(result['requestedClip'], expected)
                        self.assertIsNone(result['actionId'])
                        self.assertNotIn('emotion', result)
                        self.assertNotIn('message', result)
            for action, expected in (('wave', 'Wave'), ('hop', 'Hop')):
                request = dict(base, action=action, action_id=12.5)
                result = visual_snapshot(request)
                self.assertEqual((result['requestedClip'], result['actionId']), (expected, 12.5))
                for overrides, fallback in (({'action': None}, 'Idle'),
                                            ({'mood': 'think'}, 'Idle'),
                                            ({'mood': 'error'}, 'Idle'),
                                            ({'mood': 'listen'}, 'Listen'),
                                            ({'mood': 'speak'}, 'Talk'),
                                            ({'sleeping': True}, 'Sleep'),
                                            ({'animation': False}, 'Idle'),
                                            ({'action_id': float('nan')}, 'Idle'),
                                            ({'action_id': float('inf')}, 'Idle'),
                                            ({'action_id': True}, 'Idle')):
                    result = visual_snapshot({**request, **overrides})
                    self.assertEqual((result['requestedClip'], result['actionId']), (fallback, None))

    def test_assets_allowlist_and_escape(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);self.make_root(root);(root/'secret').write_text('secret')
            routes=assets(root)
            self.assertEqual(CHARACTERS, ('chiikawa', 'hachiware', 'usagi'))
            self.assertEqual(len(routes),8+len(theme_routes()))
            self.assertNotIn('secret',routes)
            for retired in ('speaki', 'kurimanju'):
                (root / f'{retired}.glb').write_bytes(b'retired model')
                self.assertNotIn(f'models/{retired}.glb', assets(root))
                self.assertEqual(visual_snapshot({'character': retired})['character'], 'chiikawa')
            (root/'usagi.glb').unlink();(root/'usagi.glb').symlink_to(Path(__file__).resolve())
            with self.assertRaises(ValueError): assets(root)

    def test_released_server_drops_route_assets_without_waiting_for_gc(self):
        class RouteMap(dict):
            pass

        def closed_host_refs():
            view = ThreeDView(None, None, lambda *_: None)
            routes = RouteMap({'': ('text/html', b'reviewed asset')})
            factory = handler_for(view, routes, 'fixture-token')
            with http.server.ThreadingHTTPServer(('127.0.0.1', 0), factory, bind_and_activate=False):
                return ref(view), ref(routes), ref(factory)

        gc.collect()
        view, routes, factory = closed_host_refs()
        self.assertIsNone(routes(), 'retired HTTP host still owns its asset table')
        self.assertIsNone(view(), 'retired HTTP host still owns the browser view')
        self.assertIsNone(factory())

    def test_http_request_in_flight_across_view_close(self):
        class RouteMap(dict):
            pass

        entered, resume = threading.Event(), threading.Event()
        workers = set()
        workers_lock = threading.Lock()

        class View(ThreeDView):
            def _resolve_route(self, method, route, query):
                with workers_lock:
                    workers.add(threading.current_thread())
                    if len(workers) == 3:
                        entered.set()
                resume.wait(5)
                return super()._resolve_route(method, route, query)

        view = View(None, None, lambda *_: None)
        routes = RouteMap({'asset': ('text/plain', b'reviewed asset')})
        route_ref = ref(routes)
        server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), handler_for(view, routes, 'fixture'))
        del routes
        view._server = server
        serve = threading.Thread(target=server.serve_forever, kwargs={'poll_interval': .01})
        serve.start()
        port = server.server_port

        def request(method, route, data=None):
            connection = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
            try:
                connection.request(method, '/fixture/' + route, body=data,
                                   headers={'Origin': f'http://127.0.0.1:{port}'})
                response = connection.getresponse()
                return response.status, response.read()
            finally:
                connection.close()

        def run_request(route, result):
            method, body = requests[route]
            result[route] = request(method, route, body)

        requests = {'asset': ('GET', None), 'status': ('POST', '{"status":"ready"}'),
                    'event': ('POST', '{"type":"menu"}')}
        result = {}
        clients = [threading.Thread(target=run_request, args=(route, result)) for route in requests]
        for client in clients:
            client.start()
        try:
            self.assertTrue(entered.wait(3))
            view.close()
            self.assertTrue(view._cleanup_done.wait(3))
            self.assertIsNone(view._server)
            with self.assertRaises(ConnectionRefusedError):
                request('GET', 'asset')
            serve.join(3)
            del server, serve
            self.assertIsNotNone(route_ref(), 'accepted request still needs the route bytes')
        finally:
            view.close()
            resume.set()
            for client in clients:
                client.join(5)
        self.assertEqual(result['asset'], (200, b'reviewed asset'))
        self.assertEqual(result['status'][0], 410)
        self.assertEqual(result['event'][0], 409)
        self.assertFalse(view._web_ready)
        self.assertTrue(view._events.empty())
        for worker in workers:
            worker.join(3)
            self.assertFalse(worker.is_alive())
        self.assertIsNone(route_ref())

    def test_http_boundary_and_main_thread_callback(self):
        events=[]; view=ThreeDView(None,None,lambda *args:events.append((threading.get_ident(),args)))
        server=http.server.ThreadingHTTPServer(('127.0.0.1',0),handler_for(view,{'':('text/html',b'ok')},'secret-token'))
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            host=f'127.0.0.1:{server.server_port}';origin='http://'+host
            def request(method,path,body=None,headers=None):
                conn=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=3)
                try:
                    conn.request(method,path,body=body,headers=headers or {})
                    response=conn.getresponse();return response.status,response.read()
                finally:conn.close()
            self.assertEqual(request('GET','/secret-token/')[0],200)
            self.assertEqual(request('GET','/secret-token/../../secret')[0],404)
            self.assertEqual(request('GET','/wrong/state')[0],404)
            self.assertEqual(request('GET','/secret-token/state',headers={'Host':'evil.example'})[0],404)
            payload=json.dumps({'type':'pointer_down','x':200,'y':50})
            self.assertEqual(request('POST','/secret-token/event',payload,{'Origin':'https://evil.example'})[0],403)
            self.assertEqual(request('POST','/secret-token/event',payload,{'Origin':origin})[0],200)
            self.assertEqual(request('POST','/secret-token/event',json.dumps({'type':'pointer_down','x':320,'y':0}),{'Origin':origin})[0],400)
            self.assertEqual(events,[])
            class FakeX:
                def show(self,*a):pass
                def hide(self,*a):pass
                def verify_parent(self,*a):pass
            view.parent=SimpleNamespace(winfo_id=lambda:77)
            view._started=True;view._deadline=time.monotonic()+10;view._window=42;view._web_ready=True;view._x=FakeX()
            view.poll({'character':'usagi','active':True,'message':'secret'},320,240)
            self.assertEqual(events,[(threading.get_ident(),('pointer_down',(200,50)))])
            self.assertNotIn('message',view._snapshot)
            view.poll({'active':False},320,240);self.assertFalse(view._visible)
        finally:
            server.shutdown();server.server_close();thread.join()

    def test_diagnostics_validation_and_copy(self):
        view=ThreeDView(None,None,lambda *args:None)
        view._snapshot={'character':'usagi','active':True,'cleaning':False}
        server=http.server.ThreadingHTTPServer(('127.0.0.1',0),handler_for(view,{},'test-token'))
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        origin=f'http://127.0.0.1:{server.server_port}'
        valid={'character':'usagi','clip':'Idle','fps':29.5,'frames':200,
               'animationTime':1.25,'animation':True,'visible':True,'renderSize':[800,600]}
        def send(data):
            conn=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=3)
            try:
                conn.request('POST','/test-token/status',json.dumps(data),{'Origin':origin})
                response=conn.getresponse();response.read();return response.status
            finally:conn.close()
        try:
            self.assertIsNone(view.diagnostics)
            self.assertEqual(send({'status':'ready','diagnostics':valid}),200)
            copy=view.diagnostics;self.assertEqual(copy,valid)
            copy['fps']=0;copy['renderSize'][0]=1
            self.assertEqual(view.diagnostics,valid)
            view._diagnostics_at -= 4
            self.assertIsNone(view.diagnostics)
            self.assertEqual(send({'status':'ready','diagnostics':valid}),200)
            for key,bad in [('character','unknown'),('clip','unknown'),('fps',float('nan')),
                            ('fps',float('inf')),('fps',121),('frames',-1),('frames',True),
                            ('animationTime',-1),('animation',1),('visible','yes'),
                            ('renderSize',[1,0]),('renderSize',[1,2,3]),('renderSize',[True,2])]:
                item=dict(valid);item[key]=bad
                self.assertEqual(send({'status':'ready','diagnostics':item}),400,(key,bad))
                self.assertEqual(view.diagnostics,valid)
            self.assertEqual(send({'status':'ready','diagnostics':{**valid,'url':'secret'}}),400)
            self.assertEqual(send({'status':'ready','diagnostics':{k:v for k,v in valid.items() if k!='fps'}}),400)
            self.assertEqual(send({'status':'error','diagnostics':valid}),400)
            timing = {'count': 20, 'p50Ms': 34, 'p95Ms': 56, 'maxMs': 60}
            with_timing = {**valid, 'frameTiming': timing}
            self.assertEqual(send({'status':'ready','diagnostics':with_timing}),200)
            public = view.diagnostics
            self.assertEqual(public, with_timing)
            public['frameTiming']['maxMs'] = 0
            self.assertEqual(view.diagnostics, with_timing)
            for bad in ({**timing, 'count': 121}, {**timing, 'count': True},
                        {**timing, 'p50Ms': float('nan')}, {**timing, 'maxMs': float('inf')},
                        {**timing, 'p95Ms': 20}, {**timing, 'url':'secret'}):
                self.assertEqual(send({'status':'ready','diagnostics':{**valid, 'frameTiming':bad}}),400)
                self.assertEqual(view.diagnostics, with_timing)
            self.assertEqual(send({'status':'ready','diagnostics':{**valid, 'frameTiming':None}}),200)
            self.assertIsNone(view.diagnostics['frameTiming'])
            self.assertEqual(send({'status':'ready','diagnostics':valid}),200)
            wrong={**valid,'character':'chiikawa'}
            self.assertEqual(send({'status':'ready','diagnostics':wrong}),200)
            self.assertEqual(view.diagnostics,valid)
            view._started=True;view._deadline=time.monotonic()+10
            view.poll({'character':'usagi','active':False},320,240)
            self.assertIsNone(view.diagnostics)
            self.assertEqual(send({'status':'ready','diagnostics':valid}),200)
            self.assertIsNone(view.diagnostics)
            view._cancel.set()
            self.assertEqual(send({'status':'ready','diagnostics':valid}),410)
            self.assertIsNone(view.diagnostics)
        finally:
            server.shutdown();server.server_close();thread.join()

    def test_x11_selects_normal_app_not_same_pid_ipc(self):
        x=X11.__new__(X11); x.root=542; x.d=None
        x.x=SimpleNamespace(XInternAtom=lambda *args:99)
        x._tree=lambda w:(542, [10485761,8388611] if w==542 else [])
        props={b'_NET_WM_PID':[39989],b'_NET_WM_WINDOW_TYPE':[99],b'WM_CLASS':b'instance\0Chromium\0'}
        x._property=lambda w,name: props.get(name) if w!=542 else None
        attrs={w:SimpleNamespace(map_state=2,window_class=1,override_redirect=0,width=1050,height=738) for w in (10485761,8388611)}
        x._attributes=lambda w:attrs[w]
        attrs[10485761].width=attrs[10485761].height=1
        self.assertEqual(x._find(39989),8388611)
        attrs[10485761].width=908;attrs[10485761].height=580;attrs[10485761].map_state=0
        self.assertEqual(x._find(39989),8388611)
        attrs[10485761].map_state=2
        x._property=lambda w,name: None if w==542 else (b'Chrome_MessageWindow\0' if w==10485761 and name==b'WM_CLASS' else props.get(name))
        self.assertEqual(x._find(39989),8388611)
        x._property=lambda w,name: props.get(name) if w!=542 else None
        with self.assertRaisesRegex(RuntimeError,'Multiple'): x._find(39989)
        attrs[8388611].map_state=0;attrs[10485761].map_state=0
        self.assertIsNone(x._find(39989))

    def test_refocus_after_resize_requires_unclaimed_pointer_root(self):
        x = X11.__new__(X11)
        x.d, x.root, x.x = 10, 20, Mock()
        x._property = Mock(return_value=None)
        x._tree = Mock(return_value=(200, []))
        def focused(window):
            def get_focus(display, focus, revert):
                focus._obj.value = window
            x.x.XGetInputFocus.side_effect = get_focus
        focused(1)
        self.assertTrue(x._unclaimed_focus(100))
        x._property.return_value = [200]
        self.assertTrue(x._unclaimed_focus(100))
        x._property.return_value = [300]
        self.assertFalse(x._unclaimed_focus(100))
        x._property.return_value = None
        focused(300)
        self.assertFalse(x._unclaimed_focus(100))

    def test_parent_change_during_map_closes_for_fallback(self):
        view=ThreeDView(SimpleNamespace(winfo_id=lambda:4194316),None,lambda *args:None)
        x=Mock(); x.verify_parent.side_effect=[None,RuntimeError('map reparented to root')]
        view._x=x;view._window=8388611;view._web_ready=True;view._started=True
        view._deadline=time.monotonic()+10
        view.poll({'active':True},908,580)
        self.assertFalse(view.ready);self.assertTrue(view._cancel.is_set())
        self.assertIn('display failed',view.error);x.show.assert_called_once();x.close.assert_called_once()

    def test_parent_verification_rejects_root(self):
        x=X11.__new__(X11)
        x._tree=lambda w:(542,[])
        with self.assertRaisesRegex(RuntimeError,'not a child'):x._verify_parent(8388611,4194316)
        x._tree=lambda w:(4194316,[])
        x._verify_parent(8388611,4194316)

    def test_lost_parent_after_ready_closes_for_fallback(self):
        view=ThreeDView(SimpleNamespace(winfo_id=lambda:4194316),None,lambda *args:None)
        x=Mock(); x.verify_parent.side_effect=RuntimeError('parent changed')
        view._x=x;view._window=8388611;view._web_ready=True;view.ready=True;view._started=True
        view.poll({'active':True},908,580)
        self.assertFalse(view.ready);self.assertTrue(view._cancel.is_set())
        self.assertIn('embedding lost',view.error);x.close.assert_called_once();x.show.assert_not_called()

    def test_startup_timeout(self):
        view=ThreeDView(None,None,lambda *args:None)
        view._started=True;view._deadline=time.monotonic()-1
        view.poll({},100,100)
        self.assertFalse(view.ready);self.assertIn('timed out',view.error)
        self.assertTrue(view._cancel.is_set())

    def test_close_signals_process_before_return(self):
        view=ThreeDView(None,None,lambda *args:None)
        view._process=SimpleNamespace(pid=12345, wait=Mock())
        with patch('pocket_pi.three_d.os.killpg') as kill:
            view.close()
            kill.assert_called_once_with(12345, __import__('signal').SIGTERM)
        self.assertTrue(view._cancel.is_set())

    def test_close_during_process_creation_signals_new_process(self):
        view=ThreeDView(None,None,lambda *args:None)
        entered=threading.Event(); resume=threading.Event(); closed=threading.Event()
        child=SimpleNamespace(pid=12346, wait=Mock())
        server=SimpleNamespace(server_port=12345, daemon_threads=True,
                               serve_forever=Mock(), shutdown=Mock(), server_close=Mock())
        profile=SimpleNamespace(name='/tmp/fake-profile', cleanup=Mock())
        def popen(*args, **kwargs):
            entered.set()
            self.assertTrue(resume.wait(3))
            return child
        with patch('pocket_pi.three_d.sys.platform','linux'), \
             patch.dict('pocket_pi.three_d.os.environ',{'DISPLAY':':test'}), \
             patch('pocket_pi.three_d.shutil.which',return_value='/fake/chromium'), \
             patch('pocket_pi.three_d.assets',return_value={}), \
             patch('pocket_pi.three_d.http.server.ThreadingHTTPServer',return_value=server), \
             patch('pocket_pi.three_d.tempfile.TemporaryDirectory',return_value=profile), \
             patch('pocket_pi.three_d.subprocess.Popen',side_effect=popen), \
             patch('pocket_pi.three_d.os.killpg') as kill:
            launch=threading.Thread(target=view._launch);launch.start()
            self.assertTrue(entered.wait(3))
            closing=threading.Thread(target=lambda:(view.close(),closed.set()));closing.start()
            self.assertTrue(view._cancel.wait(3));self.assertFalse(closed.is_set())
            resume.set();launch.join(3);closing.join(3)
            self.assertTrue(closed.is_set());kill.assert_called_once_with(12346,__import__('signal').SIGTERM)

    def test_close_before_process_creation_prevents_spawn(self):
        view=ThreeDView(None,None,lambda *args:None)
        entered=threading.Event();resume=threading.Event()
        def load_assets(_):
            entered.set();self.assertTrue(resume.wait(3));return {}
        server=SimpleNamespace(server_port=12345, daemon_threads=True, server_close=Mock())
        profile=SimpleNamespace(name='/tmp/fake-profile', cleanup=Mock())
        with patch('pocket_pi.three_d.sys.platform','linux'), \
             patch.dict('pocket_pi.three_d.os.environ',{'DISPLAY':':test'}), \
             patch('pocket_pi.three_d.shutil.which',return_value='/fake/chromium'), \
             patch('pocket_pi.three_d.assets',side_effect=load_assets), \
             patch('pocket_pi.three_d.http.server.ThreadingHTTPServer',return_value=server), \
             patch('pocket_pi.three_d.tempfile.TemporaryDirectory',return_value=profile), \
             patch('pocket_pi.three_d.subprocess.Popen') as popen:
            launch=threading.Thread(target=view._launch);launch.start()
            self.assertTrue(entered.wait(3));view.close();resume.set();launch.join(3)
            self.assertFalse(launch.is_alive());popen.assert_not_called()
            server.server_close.assert_called_once();profile.cleanup.assert_called_once()

    def test_unsupported_platform_fails_safely(self):
        view=ThreeDView(None,None,lambda *args:None)
        with patch('pocket_pi.three_d.sys.platform','darwin'):
            view._launch()
        self.assertIn('requires Linux',view.error)


if __name__=='__main__':unittest.main()
