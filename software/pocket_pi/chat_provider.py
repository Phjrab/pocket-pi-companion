"""Explicit OpenAI Responses requests and private, separate credential storage.

No request occurs on construction, load or save. No SDK, proxies or redirects.
"""
from concurrent.futures import CancelledError
import http.client
import json
import os
from pathlib import Path
import re
import socket
import ssl
import stat
import tempfile
import threading
import time

from .memory import validated_history

DEFAULT_OPENAI_MODEL = 'gpt-6.1-terra'


class ProviderError(RuntimeError):
    """Sanitized error safe for the UI; never includes credentials/body."""


def validate_selection(provider, model):
    if provider not in ('local', 'openai'):
        raise ValueError('제공자는 local 또는 openai여야 합니다.')
    if not isinstance(model, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._:-]{0,99}', model):
        raise ValueError('올바른 모델 이름을 입력해 주세요.')
    if provider == 'local' and model != 'local':
        raise ValueError('로컬 모델 이름은 local입니다.')


def validate_key(key):
    if (not isinstance(key, str) or not 16 <= len(key) <= 512
            or any(ord(char) < 33 or ord(char) > 126 for char in key)):
        raise ValueError('API 키 형식을 확인해 주세요.')


class ChatProviderStore:
    def __init__(self, directory=None):
        # Independent of --settings and project cwd; tests may inject a temp dir.
        self.directory = Path(directory) if directory is not None else Path.home()/'.config/pocket-pi/chat-private'

    def _check_directory(self, create=False):
        if create:
            self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not self.directory.exists() and not self.directory.is_symlink():
            return False
        info = self.directory.lstat()
        if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid()
                or stat.S_IMODE(info.st_mode) != 0o700):
            raise ProviderError('대화 설정 폴더 권한을 확인해 주세요 (0700).')
        return True

    def _read(self, name, default):
        try:
            if not self._check_directory():
                return default
            path = self.directory/name
            try:
                fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
            except FileNotFoundError:
                return default
            with os.fdopen(fd, 'r', encoding='utf-8') as source:
                info = os.fstat(source.fileno())
                if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                        or stat.S_IMODE(info.st_mode) != 0o600 or info.st_size > 4096):
                    raise ProviderError('대화 설정 파일 권한·형식을 확인해 주세요 (0600).')
                return json.load(source)
        except ProviderError:
            raise
        except Exception:
            raise ProviderError('비공개 대화 설정을 읽지 못했습니다.') from None

    def _write(self, name, value):
        temporary = None
        try:
            self._check_directory(create=True)
            fd, temporary = tempfile.mkstemp(prefix='.chat-', dir=self.directory)
            with os.fdopen(fd, 'w', encoding='utf-8') as destination:
                os.fchmod(destination.fileno(), 0o600)
                json.dump(value, destination)
                destination.flush(); os.fsync(destination.fileno())
            os.replace(temporary, self.directory/name)
        except ProviderError:
            raise
        except Exception:
            raise ProviderError('비공개 대화 설정을 저장하지 못했습니다.') from None
        finally:
            if temporary is not None and os.path.exists(temporary):
                os.unlink(temporary)

    def selection(self):
        value = self._read('provider.json', {'provider': 'local', 'model': 'local'})
        try:
            validate_selection(value['provider'], value['model'])
            return value['provider'], value['model']
        except Exception:
            raise ProviderError('저장된 대화 제공자 설정이 올바르지 않습니다.') from None

    def key(self):
        value = self._read('openai-key.json', None)
        if value is not None:
            try:
                validate_key(value)
            except ValueError:
                raise ProviderError('저장된 API 키 형식을 확인해 주세요.') from None
        return value

    def save(self, provider, model, api_key=None, remove_key=False):
        validate_selection(provider, model)
        if type(remove_key) is not bool or (remove_key and api_key is not None):
            raise ValueError('키 등록과 삭제는 함께 할 수 없습니다.')
        if api_key is not None:
            validate_key(api_key)
        if remove_key:
            try:
                if self._check_directory():
                    (self.directory/'openai-key.json').unlink(missing_ok=True)
            except Exception:
                raise ProviderError('API 키를 삭제하지 못했습니다.') from None
        elif api_key is not None:
            self._write('openai-key.json', api_key)
        self._write('provider.json', {'provider': provider, 'model': model})


class OpenAIResponses:
    def __init__(self, api_key, model=DEFAULT_OPENAI_MODEL, system_prompt='', history=(),
                 timeout=20, max_tokens=512, connection_factory=None):
        validate_key(api_key); validate_selection('openai', model)
        if type(timeout) not in (int, float) or not 0 < timeout <= 30:
            raise ValueError('Invalid OpenAI timeout')
        if type(max_tokens) is not int or not 16 <= max_tokens <= 512:
            raise ValueError('Invalid OpenAI output limit')
        self.history = validated_history(history)
        self.system_prompt = system_prompt
        self._key, self.model = api_key, model
        self.timeout, self.max_tokens = timeout, max_tokens
        self._factory = connection_factory

    def reply(self, text, token):
        token.check()
        if (not isinstance(text, str) or not text.strip() or len(text.encode('utf-8')) > 4096
                or not isinstance(self.system_prompt, str)
                or len(self.system_prompt.encode('utf-8')) > 16384):
            raise ProviderError('OpenAI 입력 길이를 확인해 주세요.')
        request = {'model': self.model, 'instructions': self.system_prompt,
                              'input': [*({'role': role, 'content': content} for role, content in self.history),
                                        {'role': 'user', 'content': text}],
                              'max_output_tokens': self.max_tokens, 'store': False,
                              'stream': False}
        if self.model == 'gpt-6.1-terra':
            request['reasoning'] = {'effort': 'none'}
        payload = json.dumps(request).encode('utf-8')
        deadline = time.monotonic() + self.timeout
        factory = self._factory or http.client.HTTPSConnection
        connection = factory('api.openai.com', 443, timeout=min(2, self.timeout),
                             context=ssl.create_default_context())
        finished, connected, abandoned = threading.Event(), threading.Event(), threading.Event()
        connect_error = []
        response = None
        transport = None

        def check():
            token.check()
            if time.monotonic() >= deadline:
                raise ProviderError('OpenAI 요청 시간이 초과되었습니다.')

        def connect():
            try:
                connection.connect()
            except Exception:
                connect_error.append(True)
            finally:
                if abandoned.is_set():
                    connection.close()
                connected.set()

        def watch():
            while not finished.wait(.02):
                if token.is_cancelled() or time.monotonic() >= deadline:
                    try:
                        transport.shutdown(socket.SHUT_RDWR)
                    except OSError:
                        pass
                    return

        connector = threading.Thread(target=connect, name='openai-connect', daemon=True)
        watcher = None
        try:
            connector.start()
            while not connected.wait(.02):
                check()
            check()
            if connect_error:
                raise ProviderError('OpenAI 서버 연결에 실패했습니다.')
            transport = connection.sock
            transport.settimeout(max(.001, deadline-time.monotonic()))
            watcher = threading.Thread(target=watch, name='openai-deadline', daemon=True)
            watcher.start()
            connection.request('POST', '/v1/responses', payload,
                               {'Authorization': 'Bearer '+self._key, 'Content-Type': 'application/json'})
            response = connection.getresponse(); check()
            if response.status != 200:
                # Never read or expose an error body or follow a redirect.
                if response.status == 401:
                    raise ProviderError('OpenAI 인증 실패: API 키를 확인해 주세요.')
                if response.status == 429:
                    raise ProviderError('OpenAI 사용 한도 또는 요청 제한을 확인해 주세요.')
                raise ProviderError('OpenAI 요청이 거부되었습니다.')
            body = response.read(65537); check()
            if len(body) > 65536:
                raise ProviderError('OpenAI 응답 크기 제한을 초과했습니다.')
            data = json.loads(body)
            if data.get('status') != 'completed' or data.get('error'):
                raise ProviderError('OpenAI 응답이 완료되지 않았습니다.')
            parts = []
            for item in data.get('output', []):
                if item.get('type') != 'message' or item.get('role') != 'assistant':
                    continue
                if item.get('status', 'completed') != 'completed':
                    raise ProviderError('OpenAI 응답이 완료되지 않았습니다.')
                for part in item.get('content', []):
                    if part.get('type') != 'output_text':
                        raise ProviderError('OpenAI가 완성된 텍스트를 반환하지 않았습니다.')
                    parts.append(part['text'])
            answer = ''.join(parts)
            if not answer.strip() or len(answer.encode('utf-8')) > 16384:
                raise ProviderError('OpenAI가 유효한 텍스트 응답을 반환하지 않았습니다.')
            check()
            return answer.strip()
        except (CancelledError, ProviderError):
            raise
        except Exception:
            check()
            raise ProviderError('OpenAI 연결 또는 응답 처리에 실패했습니다.') from None
        finally:
            abandoned.set(); finished.set()
            if watcher is not None:
                watcher.join()
            if response is not None:
                response.close()
            connection.close()
            # A slow OS DNS resolver may finish later; the abandoned connector
            # closes its connection and never sends an authenticated request.
            connector.join(timeout=.1)
