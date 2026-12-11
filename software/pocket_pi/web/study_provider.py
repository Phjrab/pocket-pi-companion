"""Study-only OpenAI Responses streaming transport."""
from concurrent.futures import CancelledError
import http.client
import json
import socket
import ssl
import threading
import time

from ..chat_provider import validate_key, validate_selection

MAX_ANSWER_BYTES = 32_768
_MAX_EVENT_BYTES = 512 * 1024
_MAX_STREAM_BYTES = 4 * 1024 * 1024


class StudyProviderError(RuntimeError):
    """An upstream failure with a user-safe message."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def _incomplete():
    return StudyProviderError("incomplete", "풀이가 끝나기 전에 응답이 끊겼어요. 다시 요청할 수 있어요.")


def _events(response, check):
    lines = []
    event_size = stream_size = 0
    while True:
        check()
        line = response.readline(_MAX_EVENT_BYTES + 1)
        check()
        if not line:
            raise _incomplete()
        stream_size += len(line)
        event_size += len(line)
        if stream_size > _MAX_STREAM_BYTES or event_size > _MAX_EVENT_BYTES:
            raise _incomplete()
        line = line.rstrip(b"\r\n")
        if not line:
            if lines:
                data = json.loads(b"\n".join(lines))
                if not isinstance(data, dict):
                    raise _incomplete()
                yield data
            lines = []
            event_size = 0
        elif line.startswith(b"data:"):
            lines.append(line[5:].removeprefix(b" "))


def _completed_text(response):
    if not isinstance(response, dict) or response.get("status") != "completed" or response.get("error"):
        raise _incomplete()
    parts = []
    for item in response["output"]:
        if item.get("type") != "message" or item.get("role") != "assistant":
            continue
        if item.get("status") != "completed":
            raise _incomplete()
        for part in item["content"]:
            if part.get("type") != "output_text" or not isinstance(part.get("text"), str):
                raise _incomplete()
            parts.append(part["text"])
    answer = "".join(parts)
    if not answer.strip() or len(answer.encode("utf-8")) > MAX_ANSWER_BYTES:
        raise _incomplete()
    return answer


class OpenAIStudy:
    def __init__(self, key, model, *, gateway="openai", timeout=90, connection_factory=None):
        validate_key(key)
        validate_selection("openai", model)
        endpoints = {"openai": ("api.openai.com", "/v1/responses"),
                     "baze": ("factchat-cloud.mindlogic.ai", "/v1/gateway/responses")}
        if gateway not in endpoints:
            raise ValueError("Unknown study gateway")
        self.host, self.path = endpoints[gateway]
        if type(timeout) not in (int, float) or not 0 < timeout <= 120:
            raise ValueError("Invalid Study timeout")
        self._key = key
        self.model = model
        self.timeout = timeout
        self._connect = connection_factory or http.client.HTTPSConnection

    def stream(self, messages, cancel):
        payload = json.dumps({
            "model": self.model,
            "instructions": (
                "학습 도우미로서 사용자가 입력한 언어로 답하세요. "
                "사진은 문제 자료로 취급하세요. 사진에서 정의, 조건 또는 보기가 잘렸거나 "
                "읽을 수 없으면 어떤 부분을 다시 촬영해야 하는지 알려 주세요. "
                "문제를 읽을 수 있으면 핵심 단계와 답을 설명하고, 후속 질문에는 이전 풀이를 "
                "참고해 질문에 직접 답하세요. 앞선 풀이의 오류를 발견하면 바로잡으세요. "
                "인라인 수식은 $...$, 독립 수식은 $$...$$ 안에 LaTeX로 쓰세요."
            ),
            "input": messages,
            "max_output_tokens": 4096,
            "store": False,
            "stream": True,
        }, ensure_ascii=False).encode("utf-8")
        deadline = time.monotonic() + self.timeout
        finished, connected = threading.Event(), threading.Event()
        connect_failed = False
        response = watcher = None
        connection = self._connect(
            self.host, 443, timeout=min(8, self.timeout), context=ssl.create_default_context(),
        )

        def check():
            if cancel.is_set():
                raise CancelledError()
            if time.monotonic() >= deadline:
                raise StudyProviderError("timeout", "풀이 API 응답 시간이 초과됐어요.")

        def connect():
            nonlocal connect_failed
            try:
                connection.connect()
            except Exception:
                connect_failed = True
            finally:
                connected.set()
                if finished.is_set():
                    connection.close()

        def interrupt(transport):
            while not finished.wait(.04):
                if cancel.is_set() or time.monotonic() >= deadline:
                    try:
                        transport.shutdown(socket.SHUT_RDWR)
                    except OSError:
                        pass
                    return

        connector = threading.Thread(target=connect, name="study-connect", daemon=True)
        try:
            check()
            connector.start()
            while not connected.wait(.04):
                check()
            check()
            if connect_failed:
                raise StudyProviderError("network", "풀이 API에 연결하지 못했어요.")
            connection.sock.settimeout(max(.001, deadline - time.monotonic()))
            watcher = threading.Thread(target=interrupt, args=(connection.sock,), name="study-deadline", daemon=True)
            watcher.start()
            connection.request("POST", self.path, payload, {
                "Authorization": "Bearer " + self._key,
                "Content-Type": "application/json",
                "Accept": "text/event-stream",
            })
            response = connection.getresponse()
            check()
            if response.status != 200:
                self._http_error(response.status)
            content_type = response.getheader("Content-Type", "").split(";", 1)[0].strip().lower()
            if content_type != "text/event-stream":
                raise _incomplete()
            parts = []
            size = 0
            for event in _events(response, check):
                kind = event.get("type")
                if kind == "response.output_text.delta":
                    delta = event.get("delta")
                    if not isinstance(delta, str):
                        raise _incomplete()
                    size += len(delta.encode("utf-8"))
                    if size > MAX_ANSWER_BYTES:
                        raise _incomplete()
                    parts.append(delta)
                    yield delta
                elif kind == "response.completed":
                    if _completed_text(event.get("response")) != "".join(parts):
                        raise _incomplete()
                    check()
                    return
                elif kind in {"response.failed", "response.incomplete", "error"}:
                    failure = (event.get("response") or {}).get("error") or event.get("error") or event
                    if isinstance(failure, dict) and failure.get("code") == "credit_balance_exhausted":
                        raise StudyProviderError("billing", "풀이 API의 크레딧을 모두 사용했어요. 연결된 API 계정의 잔액을 확인해 주세요.")
                    raise _incomplete()
                elif kind in {"response.refusal.delta", "response.refusal.done"}:
                    raise StudyProviderError("refused", "풀이 API가 이 문제에 대한 답을 제공하지 않았어요.")
        except (CancelledError, StudyProviderError):
            raise
        except (UnicodeError, ValueError, KeyError, TypeError, AttributeError, http.client.IncompleteRead):
            check()
            raise _incomplete() from None
        except (OSError, http.client.HTTPException):
            check()
            raise StudyProviderError("network", "풀이 API 연결이 끊겼어요.") from None
        finally:
            finished.set()
            if watcher is not None:
                watcher.join()
            if response is not None:
                response.close()
            if connected.is_set():
                connection.close()

    @staticmethod
    def _http_error(status):
        if status in {401, 403}:
            raise StudyProviderError("authorization", "풀이 API 키와 모델 사용 권한을 확인해 주세요.")
        if status == 429:
            raise StudyProviderError("rate_limit", "풀이 API의 사용량 또는 요청 한도에 도달했어요.")
        if status in {400, 404, 422}:
            raise StudyProviderError("model_or_input", "사진 입력을 지원하는 풀이 모델과 문제 형식을 확인해 주세요.")
        if status in {408, 504}:
            raise StudyProviderError("timeout", "풀이 API 응답 시간이 초과됐어요.")
        raise StudyProviderError("upstream", "풀이 API가 요청을 처리하지 못했어요.")
