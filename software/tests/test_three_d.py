import http.client
import http.server
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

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

    def test_startup_timeout(self):
        view=ThreeDView(None,None,lambda *args:None)
        view._started=True;view._deadline=time.monotonic()-1
        view.poll({},100,100)
        self.assertFalse(view.ready);self.assertIn('timed out',view.error)
        self.assertTrue(view._cancel.is_set())

    def test_unsupported_platform_fails_safely(self):
        view=ThreeDView(None,None,lambda *args:None)
        with patch('pocket_pi.three_d.sys.platform','darwin'):
            view._launch()
        self.assertIn('requires Linux',view.error)


if __name__=='__main__':unittest.main()
