"""Synthetic request fixtures for assembled-app tests and the browser runner."""

from contextlib import ExitStack
import base64
from io import BytesIO
import json
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
from threading import Event
from time import sleep
from unittest.mock import patch

from PIL import Image, ImageDraw

from pocket_pi.chat_provider import ChatProviderStore
from pocket_pi import dialogue
from pocket_pi.web.application import create_app


STUDY_KEY = 'm6-synthetic-study-key-no-network'
STUDY_MODEL = 'm6-test-vision-model'
STUDY_ANSWER = '합성 풀이입니다. 정답은 $4$입니다.'
LOCAL_REPLY = '함께 산책하면 좋겠어!'
LOCAL_QUESTION = '오늘 삼각형의 각을 더하는 원리를 설명해 줘.'
SYNTHETIC_TRANSCRIPT = '민들레를 보러 같이 나갈까?'
COMPANION_MARKER = '합성 비둘기 63'
_GETADDRINFO = socket.getaddrinfo


def image_bytes(format):
    image = Image.new('RGB', (64, 48), 'ivory')
    draw = ImageDraw.Draw(image)
    for y in range(8, 42, 6):
        draw.rectangle((8, y, 53 - y % 5, y + 1), fill=(10, 20, 50))
    with BytesIO() as output:
        image.save(output, format=format)
        return output.getvalue()


def image_data_url():
    return 'data:image/png;base64,' + base64.b64encode(image_bytes('PNG')).decode('ascii')


class FakeCamera:
    def __init__(self):
        self.owner = None
        self.events = []

    def start(self, owner):
        if self.owner not in (None, owner):
            return False
        self.owner = owner
        self.events.append('start')
        return True

    def frame(self, owner):
        if owner != self.owner:
            return None, 'expired'
        self.events.append('frame')
        return image_bytes('JPEG'), 'ready'

    def stop(self, owner):
        if self.owner == owner:
            self.events.append('stop')
            self.owner = None

    def invalidate(self, sid, generation):
        if self.owner and self.owner[:2] == (sid, generation):
            self.stop(self.owner)

    def close(self):
        if self.owner is not None:
            self.stop(self.owner)


class FakeVoice:
    def __init__(self):
        self.steps = []
        self.paths = []

    def capture(self, target, token, on_started):
        token.check()
        on_started()
        self.steps.append('capture')
        self.paths.append(target)
        target.write_bytes(b'synthetic capture')

    def transcribe(self, source, token):
        token.check()
        if not source.is_file():
            raise AssertionError('Capture did not reach ASR')
        self.steps.append('transcribe')
        return SYNTHETIC_TRANSCRIPT

    def synthesize(self, text, target, token):
        token.check()
        self.steps.append('synthesize')
        self.paths.append(target)
        target.write_bytes(text.encode())

    def play(self, source, token, on_started):
        token.check()
        on_started()
        if not source.is_file():
            raise AssertionError('Synthesis did not reach playback')
        self.steps.append('play')


class Gate:
    """Pause an upstream request until the test completes an overlapping action."""

    def __init__(self):
        self.entered = Event()
        self.release = Event()

    def wait(self):
        self.entered.set()
        if not self.release.wait(8):
            raise TimeoutError('Synthetic provider gate was not released')


class FakeStudyHTTP:
    """OpenAI-shaped transport, retaining only synthetic bodies in memory for assertions."""

    def __init__(self):
        self.calls = []
        self.gate = None
        self.cut_stream = False
        self.status = 200

    def connection(self, host, port, **_):
        transport = self

        class Connection:
            def __init__(self):
                self.sock = self

            def connect(self):
                pass

            def settimeout(self, _):
                pass

            def shutdown(self, _):
                pass

            def close(self):
                pass

            def request(self, method, path, body, headers):
                transport.calls.append({'destination': (host, port), 'method': method, 'path': path,
                                        'body': json.loads(body),
                                        'study_key': headers.get('Authorization') == 'Bearer ' + STUDY_KEY})

            def getresponse(self):
                if transport.gate:
                    transport.gate.wait()
                events = [{'type': 'response.output_text.delta', 'delta': STUDY_ANSWER}]
                if not transport.cut_stream:
                    events.append({'type': 'response.completed', 'response': {
                        'status': 'completed', 'output': [{
                            'type': 'message', 'role': 'assistant', 'status': 'completed',
                            'content': [{'type': 'output_text', 'text': STUDY_ANSWER}],
                        }],
                    }})
                response = BytesIO(''.join(f'data: {json.dumps(event)}\n\n' for event in events).encode())
                response.status = transport.status
                response.getheader = lambda name, default=None: (
                    'text/event-stream' if name.lower() == 'content-type' else default)
                return response

        return Connection()


class Fixture:
    def __init__(self, **overrides):
        self.overrides = overrides
        self.stack = ExitStack()
        self.external = FakeStudyHTTP()
        self.camera = FakeCamera()
        self.voice = FakeVoice()
        self.ocr_calls = []
        self.local_calls = []
        self.blocked_connections = []
        self.local_gate = None
        self.local_failure = None
        self.local_answer = LOCAL_REPLY
        self.delay_question = None

    def __enter__(self):
        try:
            return self._open()
        except BaseException:
            self.stack.close()
            raise

    def _open(self):
        folder = Path(self.stack.enter_context(TemporaryDirectory(prefix='pocket-pi-m6-')))
        profile = folder / 'synthetic-profile.json'
        profile.write_text(json.dumps({'text_chat': {'enabled': True, 'provider': 'openai',
                            'endpoint': 'http://127.0.0.1:18080/v1/chat/completions',
                            'timeout': 5, 'max_tokens': 64}}), encoding='utf-8')
        self.stack.enter_context(patch.object(ChatProviderStore, 'selection', return_value=('openai', 'legacy-model')))
        self.stack.enter_context(patch.object(ChatProviderStore, 'key', return_value='m6-synthetic-companion-old-key'))
        self.stack.enter_context(patch('http.client.HTTPSConnection', side_effect=self.external.connection))
        self.stack.enter_context(patch.object(dialogue.LocalLLM, 'reply', autospec=True, side_effect=self._reply))
        def reject_connect(_socket, address):
            self.blocked_connections.append(address[:2])
            raise OSError('Network blocked by synthetic integration test')

        self.stack.enter_context(patch.object(socket.socket, 'connect', reject_connect))
        self.stack.enter_context(patch.object(socket.socket, 'connect_ex', reject_connect))
        self.stack.enter_context(patch.object(socket, 'getaddrinfo', side_effect=self._reject_address))
        config = {'TESTING': True, 'POCKET_PROFILE': str(profile), 'POCKET_SETTINGS': None,
                  'ORIGINALS_ROOT': None, 'CAMERA_DEVICE': None, 'DEVICE_MODE': 'none',
                  'DESK_MATE_EXHIBIT_ROOT': None,
                  'STUDY_API_KEY': STUDY_KEY, 'STUDY_MODEL': STUDY_MODEL,
                  'STUDY_CAMERA': self.camera, 'STUDY_OCR': self._ocr,
                  'COMPANION_VOICE_BACKEND': self.voice}
        self.app = create_app({**config, **self.overrides})
        self.stack.callback(self.app.extensions['desk'].close)
        return self

    def __exit__(self, *args):
        return self.stack.__exit__(*args)

    def _reply(self, model, text, token):
        self.local_calls.append((model.host, model.port, model.path, bool(model.grammar)))
        if self.local_gate:
            self.local_gate.wait()
        if text == self.delay_question:
            sleep(0.9)
            token.check()
        if self.local_failure:
            raise self.local_failure
        return self.local_answer

    def _ocr(self, *_):
        self.ocr_calls.append(True)
        return '합성 OCR 2+2'

    def _reject_address(self, host, port, *args, **kwargs):
        if (host, port) == ('127.0.0.1', 0):  # Werkzeug's numeric bind, with a kernel-assigned port.
            return _GETADDRINFO(host, port, *args, **kwargs)
        self.blocked_connections.append((host, port))
        raise OSError('Network blocked by synthetic integration test')
