"""No external requests: fake HTTPS connections and temporary private stores."""
import json
import os
from pathlib import Path
import ssl
import tempfile
import threading
import time
import unittest
from concurrent.futures import CancelledError
from unittest.mock import Mock, patch

from pocket_pi.app import App
from pocket_pi.chat_provider import ChatProviderStore, OpenAIResponses, ProviderError, DEFAULT_OPENAI_MODEL
from pocket_pi.render import Renderer
from pocket_pi.settings import Settings
from pocket_pi.state import CHARACTERS
from pocket_pi.voice import CancelToken

KEY='sk-fixture-never-a-real-key'
MODEL='gpt-4.1-mini'
SUCCESS={'status':'completed','output':[{'type':'message','role':'assistant',
          'content':[{'type':'output_text','text':'반가워요!'}]}]}


class ProviderTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.store=ChatProviderStore(self.root/'private')

    def client(self, status=200, body=None):
        response=Mock(status=status);response.read.return_value=json.dumps(SUCCESS if body is None else body).encode()
        connection=Mock();connection.getresponse.return_value=response
        factory=Mock(return_value=connection)
        return OpenAIResponses(KEY,MODEL,connection_factory=factory),factory,connection,response

    def test_private_atomic_key_and_nonsensitive_selection(self):
        self.assertEqual(self.store.selection(),('local','local'));self.assertIsNone(self.store.key())
        self.store.save('openai',MODEL,KEY)
        self.assertEqual(self.store.directory.stat().st_mode & 0o777,0o700)
        for path in self.store.directory.iterdir():self.assertEqual(path.stat().st_mode & 0o777,0o600)
        self.assertNotIn(KEY,(self.store.directory/'provider.json').read_text())
        self.assertEqual(ChatProviderStore(self.store.directory).key(),KEY)
        with patch('pocket_pi.chat_provider.os.replace',side_effect=OSError(KEY)):
            with self.assertRaises(ProviderError) as error:self.store.save('openai',MODEL,'sk-fixture-replacement-key')
        self.assertNotIn(KEY,str(error.exception));self.assertEqual(self.store.key(),KEY)
        self.assertFalse(list(self.store.directory.glob('.chat-*')))
        self.store.save('local','local',remove_key=True);self.assertIsNone(self.store.key())
        self.assertFalse((self.store.directory/'openai-key.json').exists())

    def test_unsafe_permissions_and_symlink_rejected(self):
        self.store.save('openai',MODEL,KEY)
        key=self.store.directory/'openai-key.json';key.chmod(0o644)
        with self.assertRaises(ProviderError):self.store.key()
        key.unlink();target=self.root/'target';target.write_text(json.dumps(KEY));target.chmod(0o600);key.symlink_to(target)
        with self.assertRaises(ProviderError):self.store.key()

    def test_fixed_tls_endpoint_auth_payload_and_parse(self):
        client,factory,connection,response=self.client()
        client.history=(('user','이전 질문'),('assistant','이전 답'))
        self.assertEqual(client.reply('안녕',CancelToken()),'반가워요!')
        args,kwargs=factory.call_args
        self.assertEqual(args,('api.openai.com',443))
        self.assertEqual(kwargs['context'].verify_mode,ssl.CERT_REQUIRED)
        self.assertTrue(kwargs['context'].check_hostname)
        method,path,payload,headers=connection.request.call_args.args
        self.assertEqual((method,path),('POST','/v1/responses'))
        self.assertEqual(headers['Authorization'],'Bearer '+KEY)
        data=json.loads(payload);self.assertFalse(data['store']);self.assertFalse(data['stream'])
        self.assertNotIn('grammar',data)
        self.assertEqual(data['max_output_tokens'],512)
        self.assertEqual(data['input'][0],{'role':'user','content':'이전 질문'})
        self.assertEqual(data['input'][-1],{'role':'user','content':'안녕'})
        self.assertNotIn(KEY,payload.decode());response.close.assert_called_once()
        self.assertNotIn('reasoning',data)

    def test_terra_default_disables_reasoning_only_for_exact_model(self):
        self.assertEqual(DEFAULT_OPENAI_MODEL,'gpt-6.1-terra')
        for model in (DEFAULT_OPENAI_MODEL,'gpt-4.1-mini','gpt-6.1-terra-other'):
            client,_,connection,_=self.client()
            client.model=model
            client.reply('안녕',CancelToken())
            payload=json.loads(connection.request.call_args.args[2])
            self.assertEqual(payload['model'],model)
            if model=='gpt-6.1-terra':self.assertEqual(payload['reasoning'],{'effort':'none'})
            else:self.assertNotIn('reasoning',payload)

    def test_errors_and_redirects_do_not_expose_body(self):
        for status in (302,401,429,500):
            client,_,connection,response=self.client(status,{'error':KEY})
            with self.subTest(status=status),self.assertRaises(ProviderError) as error:client.reply('안녕',CancelToken())
            self.assertNotIn(KEY,str(error.exception));response.read.assert_not_called()
            connection.request.assert_called_once()
        for body in ({'status':'incomplete'}, {'status':'completed','output':[]}, {'status':'completed','output':KEY}):
            client,_,_,_=self.client(body=body)
            with self.assertRaises(ProviderError) as error:client.reply('안녕',CancelToken())
            self.assertNotIn(KEY,str(error.exception))

    def test_cancel_and_deadline_interrupt_blocked_read(self):
        for cancelled in (True,False):
            client,_,connection,response=self.client()
            client.timeout=.12 if not cancelled else 2
            entered=threading.Event();release=threading.Event();token=CancelToken()
            def blocked():
                entered.set();release.wait(2);raise OSError(KEY)
            connection.getresponse.side_effect=blocked
            connection.sock.shutdown.side_effect=lambda *_:release.set()
            def cancel():
                entered.wait(1)
                if cancelled:token.cancel()
            timer=threading.Thread(target=cancel);timer.start()
            start=time.monotonic()
            try:
                with self.assertRaises(CancelledError if cancelled else ProviderError):client.reply('안녕',token)
                self.assertLess(time.monotonic()-start,1)
            finally:release.set();timer.join(1)
        self.assertFalse(any(t.name=='openai-deadline' for t in threading.enumerate()))

    def test_precancelled_makes_no_connection(self):
        client,factory,_,_=self.client();token=CancelToken();token.cancel()
        with self.assertRaises(CancelledError):client.reply('안녕',token)
        factory.assert_not_called()

    def test_slow_connect_timeout_never_sends_key(self):
        client,_,connection,_=self.client();client.timeout=.08
        entered=threading.Event();release=threading.Event()
        def connect():entered.set();release.wait(2)
        connection.connect.side_effect=connect
        try:
            with self.assertRaises(ProviderError):client.reply('안녕',CancelToken())
            self.assertTrue(entered.is_set());connection.request.assert_not_called()
        finally:
            release.set()
            deadline=time.monotonic()+1
            while any(t.name=='openai-connect' for t in threading.enumerate()) and time.monotonic()<deadline:
                time.sleep(.01)
        connection.request.assert_not_called()
        self.assertFalse(any(t.name=='openai-connect' for t in threading.enumerate()))

    def test_response_bytes_bounded(self):
        client,_,_,response=self.client();response.read.return_value=b'x'*65537
        with self.assertRaises(ProviderError):client.reply('안녕',CancelToken())
        response.read.assert_called_once_with(65537)

    def test_incomplete_message_and_mixed_refusal_cannot_publish_partial_text(self):
        partial = {'type': 'output_text', 'text': '아직 완성되지 않은 본문'}
        for status, content in (('incomplete', [partial]),
                                ('completed', [partial, {'type': 'refusal', 'refusal': 'fixture'}])):
            message = {'type': 'message', 'role': 'assistant', 'status': status, 'content': content}
            client, _, _, _ = self.client(body={'status': 'completed', 'output': [message]})
            with self.subTest(status=status), self.assertRaises(ProviderError):
                client.reply('계속 이야기하자', CancelToken())

    def app(self):
        app=App(Settings(self.root/'settings.json'),{},
                {c:{'system_prompt':c} for c in CHARACTERS},Renderer(),chat_store=self.store)
        self.addCleanup(app.close);return app

    def test_app_opt_in_missing_key_persistence_and_removal(self):
        app=self.app();self.assertEqual(app.chat_provider,'local');self.assertFalse(app.text_chat_enabled)
        with patch('pocket_pi.dialogue.OpenAIResponses') as cloud:
            self.assertTrue(app.configure_chat('openai',MODEL))
            self.assertTrue(app.text_chat_enabled);self.assertFalse(app.api_key_registered)
            self.assertFalse(app.submit_text('안녕'));cloud.assert_not_called()
            app.memories[app.state.character].remember('local private','reply')
            self.assertTrue(app.configure_chat('local','local'))
            self.assertFalse(app.memories[app.state.character].snapshot())
            self.assertTrue(app.configure_chat('openai',MODEL,api_key=KEY));cloud.assert_not_called()
            self.assertTrue(app.api_key_registered)
            restarted=self.app();self.assertEqual(restarted.chat_provider,'openai')
            cloud.return_value.reply.return_value='야하!'
            self.assertTrue(app.submit_text('오늘 신나'));app.thread.join(2);app.tick()
            self.assertEqual(app.chat_status,'ready')
            self.assertEqual(cloud.call_args.kwargs['history'],())
            self.assertTrue(app.configure_chat('local','local',remove_key=True))
            self.assertFalse(app.api_key_registered)
            self.assertFalse((self.root/'settings.json').exists())

    def test_app_provider_switch_cancels_and_sanitizes_unexpected_errors(self):
        app=self.app();app.configure_chat('openai',MODEL,KEY)
        entered=threading.Event();release=threading.Event()
        def reply(*_):entered.set();release.wait(2);return 'late'
        with patch('pocket_pi.dialogue.OpenAIResponses') as cloud:
            cloud.return_value.reply.side_effect=reply
            try:
                app.submit_text('test');self.assertTrue(entered.wait(1))
                self.assertTrue(app.configure_chat('local','local'));self.assertTrue(app.token.is_cancelled())
            finally:release.set();app.thread.join(2);app.tick()
            self.assertFalse(app.memories[app.state.character].snapshot());self.assertEqual(app.chat_reply,'')
            app.configure_chat('openai',MODEL)
            cloud.return_value.reply.side_effect=RuntimeError(KEY)
            app.submit_text('test');app.thread.join(2);app.tick()
            self.assertEqual(app.chat_status,'error');self.assertNotIn(KEY,app.chat_error)
