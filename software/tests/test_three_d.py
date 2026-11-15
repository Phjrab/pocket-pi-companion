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

from pocket_pi.three_d import ThreeDView, assets, handler_for, CHARACTERS, VENDOR


class ThreeDTests(unittest.TestCase):
    def make_root(self, path):
        (path/'viewer/vendor').mkdir(parents=True)
        for name in CHARACTERS: (path/(name+'.glb')).write_bytes(b'model')
        for name in VENDOR: (path/'viewer/vendor'/name).write_bytes(b'vendor')

    def test_assets_allowlist_and_escape(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);self.make_root(root);(root/'secret').write_text('secret')
            routes=assets(root)
            self.assertEqual(len(routes),10)
            self.assertNotIn('secret',routes)
            (root/'usagi.glb').unlink();(root/'usagi.glb').symlink_to(Path(__file__).resolve())
            with self.assertRaises(ValueError): assets(root)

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
